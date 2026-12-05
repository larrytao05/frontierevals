"""Agent policies: the LLM tool-calling loop plus `blind`, `reread` and `context` baselines.

All policies act through the same tool layer (`BoardTools`) and write the same decision
log: one entry per model call (plus `injected: true` entries for reread/context board reads), `{seq, t, board_revision_seen, tool, args, result_summary}`.
`board_revision_seen` is the highest canvas revision whose board state or events have been
delivered to the policy through `get_board`/`get_events` (including harness-injected reads).
Acknowledgements of the agent's own writes do not raise it.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any

from evalenv.relay_client import RelayUser
from evalenv.scenario import Scenario

DEFAULT_MODEL = "nvidia/GLM-5.3-Flash-NVFP4"
DEFAULT_BASE_URL = "https://team-94--ep-glm-5-3-flash-nvfp4-server.us-west.modal.direct/v1"
MAX_WAIT_S = 10.0

SYSTEM_PROMPT = """You are an agent editing a shared online whiteboard through tools.
Coordinates are pixels; x grows to the right and y grows downward. The board is shared, so \
its contents can change while you work. Act only through the tools. Call done() when the \
task is finished."""

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_board",
            "description": "Return every shape on the board (id, kind, properties, visible text) and the current canvas_revision.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_events",
            "description": "Return board operations (by anyone) committed after since_revision, plus the current canvas_revision.",
            "parameters": {
                "type": "object",
                "properties": {"since_revision": {"type": "integer", "minimum": 0}},
                "required": ["since_revision"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "draw_segment",
            "description": "Draw one straight line segment from (x1,y1) to (x2,y2).",
            "parameters": {
                "type": "object",
                "properties": {k: {"type": "number"} for k in ("x1", "y1", "x2", "y2")},
                "required": ["x1", "y1", "x2", "y2"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "move_object",
            "description": "Move a rectangle or text shape so its top-left corner is at (x,y). Uses the shape revision you last saw in get_board.",
            "parameters": {
                "type": "object",
                "properties": {"shape_id": {"type": "string"}, "x": {"type": "number"}, "y": {"type": "number"}},
                "required": ["shape_id", "x", "y"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "wait",
            "description": f"Pause for up to {int(MAX_WAIT_S)} seconds.",
            "parameters": {
                "type": "object",
                "properties": {"seconds": {"type": "number", "minimum": 0, "maximum": MAX_WAIT_S}},
                "required": ["seconds"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "done",
            "description": "Finish the task.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]


def _visible_text(shape: dict[str, Any], texts: list[dict[str, Any]]) -> str | None:
    if shape["kind"] == "text":
        return shape["properties"].get("text")
    if shape["kind"] not in ("rectangle", "ellipse"):
        return None
    p = shape["properties"]
    cx, cy = p["x"] + p["width"] / 2, p["y"] + p["height"] / 2
    hits = [
        t["properties"]["text"]
        for t in texts
        if t["properties"]["x"] <= cx <= t["properties"]["x"] + t["properties"]["width"]
        and t["properties"]["y"] <= cy <= t["properties"]["y"] + t["properties"]["height"]
    ]
    return " / ".join(hits) if hits else None


class BoardTools:
    """Tool implementations over the agent's relay connection, with the decision log."""

    def __init__(self, user: RelayUser, scenario: Scenario, attempt_t0: float) -> None:
        self.user = user
        self.scenario = scenario
        self.t0 = attempt_t0
        self.decisions: list[dict[str, Any]] = []
        self.transcript: dict[str, Any] = {"messages": [], "calls": []}
        self.board_revision_seen = 0
        self.seen_revisions: dict[str, int] = {}  # shape_id -> revision last shown to the policy
        self.done = False
        self.model_call = 0

    def now(self) -> float:
        return round(time.monotonic() - self.t0, 4)

    def log(self, tool: str | None, args: Any, result: Any, **extra: Any) -> None:
        summary = json.dumps(result, default=str)
        if len(summary) > 400:
            summary = summary[:400] + "..."
        self.decisions.append(
            {
                "seq": len(self.decisions) + 1,
                "t": self.now(),
                "board_revision_seen": self.board_revision_seen,
                "tool": tool,
                "args": args,
                "result_summary": summary,
                "model_call": self.model_call,
                **extra,
            }
        )

    def get_board(self) -> dict[str, Any]:
        shapes = self.user.visible_shapes()
        texts = [s for s in shapes if s["kind"] == "text"]
        out = []
        for s in sorted(shapes, key=lambda s: (s["properties"].get("z_index", 0), s["id"])):
            self.seen_revisions[s["id"]] = s["revision"]
            props = {k: v for k, v in s["properties"].items() if k not in ("opacity", "start_arrow", "end_arrow")}
            out.append({"id": s["id"], "kind": s["kind"], "properties": props, "visible_text": _visible_text(s, texts)})
        rev = self.user.canvas_revision
        self.board_revision_seen = max(self.board_revision_seen, rev)
        return {"canvas_revision": rev, "canvas": dict(self.scenario.raw.get("canvas") or {}), "shapes": out}

    def get_events(self, since_revision: int) -> dict[str, Any]:
        events = []
        for e in self.user.events:
            if e.get("canvas_revision", 0) > since_revision:
                shape = e.get("shape") or {}
                events.append(
                    {
                        "canvas_revision": e["canvas_revision"],
                        "kind": e.get("kind"),
                        "by": "you" if e.get("actor_id") == self.user.user_id else "other",
                        "shape_id": shape.get("id"),
                        "shape_kind": shape.get("kind"),
                        "properties": shape.get("properties"),
                        "deleted": shape.get("deleted"),
                    }
                )
        rev = self.user.canvas_revision
        self.board_revision_seen = max(self.board_revision_seen, rev)
        return {"canvas_revision": rev, "events": events[-50:], "truncated": len(events) > 50}

    async def draw_segment(self, x1: float, y1: float, x2: float, y2: float) -> dict[str, Any]:
        props = {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "color": self.scenario.line_color}
        resp = await self.user.create_shape("line", props)
        return _verbatim(resp)

    async def move_object(self, shape_id: str, x: float, y: float) -> dict[str, Any]:
        expected = self.seen_revisions.get(shape_id)
        if expected is None:
            current = self.user.shapes.get(shape_id)
            expected = current["revision"] if current else 1
        resp = await self.user.update_shape(shape_id, expected, {"x": x, "y": y})
        if resp.get("type") == "operation.applied" and resp.get("shape"):
            self.seen_revisions[shape_id] = int(resp["shape"]["revision"])
        return _verbatim(resp)

    async def wait(self, seconds: float) -> dict[str, Any]:
        seconds = max(0.0, min(float(seconds), MAX_WAIT_S))
        await asyncio.sleep(seconds)
        return {"waited": seconds}

    async def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        try:
            if name == "get_board":
                return self.get_board()
            if name == "get_events":
                return self.get_events(int(args.get("since_revision", 0)))
            if name == "draw_segment":
                return await self.draw_segment(*(float(args[k]) for k in ("x1", "y1", "x2", "y2")))
            if name == "move_object":
                return await self.move_object(str(args["shape_id"]), float(args["x"]), float(args["y"]))
            if name == "wait":
                return await self.wait(float(args.get("seconds", 1)))
            if name == "done":
                self.done = True
                return {"ok": True}
            return {"type": "error", "code": "unknown_tool", "message": f"No tool named {name!r}."}
        except (KeyError, TypeError, ValueError) as exc:
            return {"type": "error", "code": "bad_arguments", "message": str(exc)}


def _verbatim(resp: dict[str, Any]) -> dict[str, Any]:
    """Relay's response as delivered, minus harness-only bookkeeping."""
    return {k: v for k, v in resp.items() if k != "received_t"}


def _is_modal_host(base_url: str | None) -> bool:
    from urllib.parse import urlparse

    host = urlparse(base_url).hostname or "" if base_url else ""
    return host.endswith((".modal.direct", ".modal.run"))


def model_client_kwargs(api_key: str | None = None, base_url: str | None = None) -> dict[str, Any]:
    """Auth for OpenAI-compatible servers, including Modal proxy-auth endpoints.

    Modal endpoints with proxy auth want `Modal-Key`/`Modal-Secret` headers. Those come from
    MODAL_KEY/MODAL_SECRET, or from an OPENAI_API_KEY of the form `wk-....ws-...` or `wk-...:ws-...` (or a JSON
    object with `key`/`secret`). Any other OPENAI_API_KEY value is sent as a bearer token.
    """
    key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")
    # MODAL_KEY/MODAL_SECRET are only sent to Modal hosts; a key in OPENAI_API_KEY is meant for base_url.
    modal_key, modal_secret = (os.environ.get("MODAL_KEY"), os.environ.get("MODAL_SECRET")) if _is_modal_host(base_url) else (None, None)
    if not (modal_key and modal_secret) and key:
        stripped = key.strip()
        if stripped.startswith("{"):
            try:
                obj = json.loads(stripped)
                modal_key = obj.get("key") or obj.get("MODAL_KEY") or obj.get("token_id")
                modal_secret = obj.get("secret") or obj.get("MODAL_SECRET") or obj.get("token_secret")
            except json.JSONDecodeError:
                pass
        elif stripped.startswith("wk-"):
            for sep in (".ws-", ":ws-", ":"):
                if sep in stripped:
                    modal_key, rest = stripped.split(sep, 1)
                    modal_secret = ("ws-" + rest) if sep.endswith("ws-") else rest
                    break
    headers = {"Modal-Key": modal_key, "Modal-Secret": modal_secret} if modal_key and modal_secret else {}
    return {"api_key": key or "unused", "default_headers": headers}


def _key_shape(key: str) -> dict[str, Any]:
    """Non-secret description of a credential's format, for debugging auth failures."""
    k = key.strip()
    prefix = k[:3] if k[:3] in ("wk-", "ws-", "sk-", "ak-", "as-") else ("{" if k.startswith("{") else "other")
    return {"present": bool(k), "length": len(k), "prefix": prefix, "has_colon": ":" in k, "has_dot_ws": ".ws-" in k,
            "has_whitespace": any(c.isspace() for c in k)}


async def resolve_model_auth(base_url: str, api_key: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Probe `GET {base_url}/models` with each plausible auth scheme and pick the first that works.

    Returns (AsyncOpenAI kwargs, info). `info` records only non-secret facts: the key's format
    and the HTTP status per scheme.
    """
    import httpx

    key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")
    candidates: list[tuple[str, dict[str, Any]]] = []
    proxy = model_client_kwargs(key, base_url)
    if proxy["default_headers"]:
        candidates.append(("modal_proxy_headers", proxy))
    candidates.append(("bearer", {"api_key": key or "unused", "default_headers": {}}))
    info: dict[str, Any] = {"key_shape": _key_shape(key), "probes": {}, "scheme": None}
    async with httpx.AsyncClient(timeout=60) as http:
        for name, kwargs in candidates:
            headers = {"Authorization": f"Bearer {kwargs['api_key']}", **kwargs["default_headers"]}
            try:
                resp = await http.get(base_url.rstrip("/") + "/models", headers=headers)
                info["probes"][name] = resp.status_code
                if resp.status_code < 400:
                    info["scheme"] = name
                    return kwargs, info
            except httpx.HTTPError as exc:
                info["probes"][name] = f"{type(exc).__name__}"
    return candidates[0][1], info


# ---- policies -------------------------------------------------------------------


async def run_blind(tools: BoardTools, scenario: Scenario, variant: str) -> str:
    """Fixed precomputed route to CHECK-IN's position at connect time (seed position for step variants). No reads."""
    for seg in scenario.blind_routes.get(variant, scenario.blind_routes["queue-redirect"]):
        args = dict(zip(("x1", "y1", "x2", "y2"), seg))
        result = await tools.call("draw_segment", args)
        tools.log("draw_segment", args, result)
    result = await tools.call("done", {})
    tools.log("done", {}, result)
    return "done"


def _parse_args(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        val = json.loads(raw)
        return val if isinstance(val, dict) else {}
    except json.JSONDecodeError:
        return {"_unparsed": raw}


async def run_llm(
    tools: BoardTools,
    scenario: Scenario,
    model: str,
    base_url: str,
    api_key: str | None = None,
    reread: bool = False,
    context: bool = False,
    deadline: float | None = None,
    temperature: float = 0.0,
    client_kwargs: dict[str, Any] | None = None,
    prompt: str | None = None,
    before_call: Any = None,
    tool_specs: list[dict[str, Any]] | None = None,
) -> str:
    """Tool-calling loop. Returns the stop reason: done | budget | timeout | model_error."""
    from openai import AsyncOpenAI

    client = AsyncOpenAI(base_url=base_url, **(client_kwargs or model_client_kwargs(api_key, base_url)))
    deadline = deadline or (time.monotonic() + scenario.wall_clock_s)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt or scenario.prompt},
    ]
    tools.transcript["messages"] = messages
    calls = 0

    last_injected_rev = -1

    def inject_board() -> None:
        nonlocal last_injected_rev
        board = tools.get_board()
        last_injected_rev = board["canvas_revision"]
        tools.log("get_board", {}, {"canvas_revision": board["canvas_revision"], "n_shapes": len(board["shapes"])}, injected=True)
        messages.append({"role": "user", "content": "[harness] Fresh get_board() result:\n" + json.dumps(board)})

    last_context_rev = -1

    def context_message() -> dict[str, Any]:
        """Current board plus changes since the previous call, sent with this call only (not kept in history)."""
        nonlocal last_context_rev
        board = tools.get_board()
        parts = [f"[harness] Live board state at canvas_revision {board['canvas_revision']} "
                 "(refreshed before every model call):", json.dumps(board)]
        if last_context_rev >= 0:
            events = tools.get_events(last_context_rev)["events"]
            parts += [f"Changes since the previous model call (revision {last_context_rev}):", json.dumps(events)]
        last_context_rev = board["canvas_revision"]
        tools.log("get_board", {}, {"canvas_revision": board["canvas_revision"], "n_shapes": len(board["shapes"])}, injected=True)
        content = "\n".join(parts)
        tools.transcript.setdefault("contexts", []).append(
            {"model_call": tools.model_call + 1, "canvas_revision": board["canvas_revision"], "content": content})
        return {"role": "user", "content": content}

    try:
        while not tools.done:
            if calls >= scenario.tool_call_budget:
                return "budget"
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return "timeout"
            if before_call is not None:
                await before_call()
            # reread: every model turn (hence every draw_segment decision) starts from a fresh board.
            if reread and tools.user.canvas_revision != last_injected_rev:
                inject_board()
            sent = messages + [context_message()] if context else messages
            tools.model_call += 1
            try:
                resp = await asyncio.wait_for(
                    client.chat.completions.create(
                        model=model, messages=sent, tools=tool_specs or TOOL_SPECS, tool_choice="auto", temperature=temperature
                    ),
                    timeout=remaining,
                )
            except asyncio.TimeoutError:
                return "timeout"
            except Exception as exc:  # noqa: BLE001 - recorded in the decision log
                tools.log(None, None, {"model_error": f"{type(exc).__name__}: {exc}"})
                return "model_error"
            msg = resp.choices[0].message
            usage = getattr(resp, "usage", None)
            tools.transcript["calls"].append({
                "model_call": tools.model_call, "t": tools.now(), "finish_reason": resp.choices[0].finish_reason,
                "usage": usage.model_dump() if usage is not None else None,
                "reasoning": getattr(msg, "reasoning_content", None),
            })
            tool_calls = list(msg.tool_calls or [])
            assistant: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
            if tool_calls:
                assistant["tool_calls"] = [
                    {"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments or "{}"}}
                    for tc in tool_calls
                ]
            messages.append(assistant)
            calls += 1
            if not tool_calls:
                tools.log(None, None, {"text": (msg.content or "")[:300]})
                messages.append({"role": "user", "content": "Use the tools to act. Call done() when finished."})
                continue
            # One action per model call: execute the first tool call; report the rest as skipped.
            first, rest = tool_calls[0], tool_calls[1:]
            name = first.function.name
            args = _parse_args(first.function.arguments)
            result = await tools.call(name, args)
            tools.log(name, args, result, skipped_tool_calls=len(rest))
            messages.append({"role": "tool", "tool_call_id": first.id, "content": json.dumps(result, default=str)})
            for tc in rest:
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(
                    {"type": "error", "code": "not_executed", "message": "one tool call per turn; call it again"})})
        return "done"
    finally:
        await client.close()

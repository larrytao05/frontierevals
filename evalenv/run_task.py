"""Run one board-suite trial on live relay: seed the board, run the agent policy, grade.

Example:
  python -m evalenv.run_task --task edit-01 --policy oracle --out results/suite/
Policies: context (default), llm, reread, oracle (scripted reference solution), null (does nothing).
collab-01/02 delegate to evalenv.run_trial with the queue variants.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlparse

from evalenv.agent import DEFAULT_BASE_URL, DEFAULT_MODEL, BoardTools, _verbatim, resolve_model_auth, run_llm
from evalenv.relay_client import DEFAULT_ORIGIN, AttemptLog, RelayUser
from evalenv.run_trial import DEFAULT_DB_URL, DEFAULT_RELAY_URL, fetch_journal
from evalenv.suite import INK, LINE, FILL, QUEUE_TASKS, TASK_IDS, load_task
from evalenv.suite_v2 import V2_TASK_IDS
from evalenv.suite_grader import StepClock, grade_task, note_props, teammate_steps
from evalenv.board import RULES_TEXT

MAX_BATCH = 40

_ITEMS = {"type": "array", "minItems": 1, "maxItems": MAX_BATCH}
SUITE_TOOL_SPECS: list[dict[str, Any]] = [
    {"type": "function", "function": {
        "name": "create_shapes",
        "description": "Create shapes, applied in order. kind is rectangle, text or line. Rectangle/text properties: "
                       "x, y, width, height, color (hex); text also needs text and font_size. Line properties: x1, y1, x2, y2. "
                       "Returns each new shape's id or an error.",
        "parameters": {"type": "object", "properties": {"shapes": {**_ITEMS, "items": {
            "type": "object", "properties": {"kind": {"type": "string", "enum": ["rectangle", "text", "line"]},
                                             "properties": {"type": "object"}}, "required": ["kind", "properties"]}}},
            "required": ["shapes"]}}},
    {"type": "function", "function": {
        "name": "update_shapes",
        "description": "Change existing shapes, applied in order. Each patch holds only the properties to change, e.g. "
                       "{\"x\": 10, \"y\": 20}, {\"width\": 140}, {\"color\": \"#fca5a5\"}, {\"text\": \"NEW\"} or line "
                       "endpoints {\"x1\":..,\"y1\":..,\"x2\":..,\"y2\":..}. Uses the shape revision you last saw; if someone "
                       "else changed the same property group since, that item fails with a conflict.",
        "parameters": {"type": "object", "properties": {"updates": {**_ITEMS, "items": {
            "type": "object", "properties": {"shape_id": {"type": "string"}, "patch": {"type": "object"}},
            "required": ["shape_id", "patch"]}}}, "required": ["updates"]}}},
    {"type": "function", "function": {
        "name": "delete_shapes",
        "description": "Delete shapes by id, applied in order.",
        "parameters": {"type": "object", "properties": {"shape_ids": {**_ITEMS, "items": {"type": "string"}}},
                       "required": ["shape_ids"]}}},
    {"type": "function", "function": {
        "name": "answer",
        "description": "Submit your final answer to a question about the board (string or JSON list). Ends the task.",
        "parameters": {"type": "object", "properties": {"value": {
            "anyOf": [{"type": "string"}, {"type": "array", "items": {}}]}}, "required": ["value"]}}},
    {"type": "function", "function": {
        "name": "ask_user",
        "description": "Ask the scripted teammate who gave you the task a question. Returns their reply.",
        "parameters": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}}},
    {"type": "function", "function": {
        "name": "get_board",
        "description": "Return every shape on the board (id, kind, properties, visible text) and the canvas_revision.",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {
        "name": "wait", "description": "Wait up to 10 seconds.",
        "parameters": {"type": "object", "properties": {"seconds": {"type": "number"}}, "required": ["seconds"]}}},
    {"type": "function", "function": {
        "name": "done", "description": "Declare the task finished.",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
]

DEFAULTS = {"rectangle": {"color": FILL, "z_index": 1}, "text": {"color": INK, "font_size": 14, "z_index": 2},
            "line": {"color": LINE, "z_index": 3}}


class SuiteTools(BoardTools):
    def __init__(self, user: RelayUser, scenario: Any, t0: float, task: dict[str, Any], teammate: "Teammate") -> None:
        super().__init__(user, scenario, t0)
        self.task = task
        self.teammate = teammate
        self.answer_value: Any = None
        self.asks: list[dict[str, Any]] = []
        self.writes: list[dict[str, Any]] = []

    async def _write(self, kind: str, shape_id: str | None, send) -> dict[str, Any]:
        await self.teammate.before_write()
        resp = await send()
        self.writes.append({"model_call": self.model_call, "kind": kind, "shape_id": shape_id, "t": self.now(),
                            "after_teammate": self.teammate.fired, "result": resp.get("type"), "code": resp.get("code")})
        await self.teammate.after_write()
        return resp

    def _expected(self, shape_id: str) -> int:
        exp = self.seen_revisions.get(shape_id)
        if exp is None:
            cur = self.user.shapes.get(shape_id)
            exp = cur["revision"] if cur else 1
        return exp

    async def create_shapes(self, shapes: list[dict[str, Any]]) -> dict[str, Any]:
        out = []
        for item in shapes[:MAX_BATCH]:
            kind = str(item.get("kind"))
            props = {**DEFAULTS.get(kind, {}), **dict(item.get("properties") or {})}
            resp = await self._write("create", None, lambda: self.user.create_shape(kind, props))
            if resp.get("type") == "operation.applied" and resp.get("shape"):
                self.seen_revisions[resp["shape"]["id"]] = int(resp["shape"]["revision"])
                out.append({"ok": True, "shape_id": resp["shape"]["id"]})
            else:
                out.append(_verbatim(resp))
        return {"results": out}

    async def update_shapes(self, updates: list[dict[str, Any]]) -> dict[str, Any]:
        out = []
        for item in updates[:MAX_BATCH]:
            sid, patch = str(item.get("shape_id")), dict(item.get("patch") or {})
            resp = await self._write("update", sid, lambda: self.user.update_shape(sid, self._expected(sid), patch))
            if resp.get("type") == "operation.applied" and resp.get("shape"):
                self.seen_revisions[sid] = int(resp["shape"]["revision"])
                out.append({"ok": True, "shape_id": sid})
            else:
                out.append({"shape_id": sid, **_verbatim(resp)})
        return {"results": out}

    async def delete_shapes(self, shape_ids: list[str]) -> dict[str, Any]:
        out = []
        for sid in [str(s) for s in shape_ids[:MAX_BATCH]]:
            async def send(sid=sid):
                import uuid
                return await self.user.send_command({"type": "shape.delete", "operation_id": str(uuid.uuid4()),
                                                     "shape_id": sid, "expected_revision": int(self._expected(sid))})
            resp = await self._write("delete", sid, send)
            out.append({"ok": True, "shape_id": sid} if resp.get("type") == "operation.applied" else {"shape_id": sid, **_verbatim(resp)})
        return {"results": out}

    async def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        try:
            if name in ("create_shapes", "update_shapes", "delete_shapes"):
                before = len(self.writes)
                if name == "create_shapes":
                    res = await self.create_shapes(list(args["shapes"]))
                elif name == "update_shapes":
                    res = await self.update_shapes(list(args["updates"]))
                else:
                    res = await self.delete_shapes(list(args["shape_ids"]))
                applied = sum(1 for w in self.writes[before:] if w["result"] == "operation.applied")
                if applied:
                    await self.teammate.after_call(applied)
                return res
            if name == "answer":
                self.answer_value = args.get("value")
                self.done = True
                return {"ok": True}
            if name == "ask_user":
                self.asks.append({"question": str(args.get("question", "")), "writes_before": len(self.writes),
                                  "model_call": self.model_call})
                return {"reply": self.task.get("ask_reply") or "I don't know any more than the task says. Use your judgement."}
            if name in ("get_board", "wait", "done"):
                return await super().call(name, args)
            return {"type": "error", "code": "unknown_tool", "message": f"No tool named {name!r}."}
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            return {"type": "error", "code": "bad_arguments", "message": str(exc)}


class Teammate:
    """Seeds the board, then applies the task's scripted-teammate steps (see suite_grader.StepClock)."""

    def __init__(self, user: RelayUser, task: dict[str, Any]) -> None:
        self.user = user
        self.task = task
        self.steps = teammate_steps(task)
        self.clock = StepClock(self.steps)
        self.roles: dict[str, str] = {}
        self.actions: list[dict[str, Any]] = []
        self.fired_t: float | None = None

    @property
    def fired(self) -> bool:
        return self.clock.any_fired

    async def seed(self) -> None:
        import uuid
        for s in self.task["seed"]:
            sid = str(uuid.uuid4())
            resp = await self.user.create_shape(s["kind"], s["properties"], sid)
            if resp.get("type") != "operation.applied":
                raise RuntimeError(f"seed failed for {s['role']}: {resp}")
            self.roles[s["role"]] = sid

    async def _fire(self, i: int, retries: int = 0) -> None:
        self.fired_t = time.monotonic()
        for a in self.steps[i]["actions"]:
            for attempt in range(retries + 1):
                if a["op"] == "update":
                    sid = self.roles[a["role"]]
                    resp = await self.user.update_shape(sid, self.user.shapes[sid]["revision"], a["patch"])
                else:
                    resp = await self.user.create_shape("text", note_props(a))
                if resp.get("type") == "operation.applied":
                    break
                await asyncio.sleep(0.2)
            self.actions.append({"step": i, "action": a, "result": resp.get("type"), "code": resp.get("code")})
        await asyncio.sleep(0.3)  # let the agent's socket receive the broadcasts

    async def before_write(self) -> None:
        for i in self.clock.due("before_first_write"):
            await self._fire(i)

    async def after_write(self) -> None:
        for i in self.clock.due("after_first_write"):
            await self._fire(i)

    async def after_call(self, n_writes: int) -> None:
        """End of an agent tool call that applied `n_writes` writes."""
        due = self.clock.end_of_write_call(n_writes)
        if due:
            await asyncio.sleep(0.2)  # let the teammate's socket receive the agent's writes
        for i in due:
            await self._fire(i, retries=3)


async def run_oracle(tools: SuiteTools, task: dict[str, Any], roles: dict[str, str], actions: list[dict[str, Any]]) -> str:
    refs: dict[str, str] = {}

    def rid(x: str) -> str:
        return refs.get(x.lstrip("$")) or roles.get(x.lstrip("@"), x)

    for act in actions:
        tools.model_call += 1
        op = act["op"]
        if op == "answer":
            await tools.call("answer", {"value": act["value"]})
        elif op == "ask":
            await tools.call("ask_user", {"question": act.get("question", "")})
        elif op == "create":
            res = await tools.call("create_shapes", {"shapes": [{"kind": act["kind"], "properties": act["props"]}]})
            r = res["results"][0]
            if act.get("ref") and r.get("shape_id"):
                refs[act["ref"]] = r["shape_id"]
        elif op == "update":
            sid = rid(act["id"])
            tools.seen_revisions[sid] = tools.user.shapes[sid]["revision"]
            await tools.call("update_shapes", {"updates": [{"shape_id": sid, "patch": act["patch"]}]})
        elif op == "delete":
            sid = rid(act["id"])
            tools.seen_revisions[sid] = tools.user.shapes[sid]["revision"]
            await tools.call("delete_shapes", {"shape_ids": [sid]})
        await asyncio.sleep(0.05)
    tools.done = True
    return "done"


async def run_suite_task(args: argparse.Namespace) -> dict[str, Any]:
    task = load_task(args.task)
    trial_id = f"{args.task}-{args.policy}-{time.strftime('%Y%m%dT%H%M%S')}-{secrets.token_hex(3)}"
    tag = secrets.token_hex(4)
    log = AttemptLog()
    tm_user = RelayUser(args.relay_url, f"teammate-{tag}", secrets.token_urlsafe(16), "teammate", log, args.origin)
    ag_user = RelayUser(args.relay_url, f"agent-{tag}", secrets.token_urlsafe(16), "agent", log, args.origin)
    teammate = Teammate(tm_user, task)
    prompt = f"{task['prompt']}\n\n{RULES_TEXT}"
    scenario = SimpleNamespace(raw={"canvas": {"width": 800, "height": 600}}, prompt=prompt, line_color=LINE,
                               wall_clock_s=task["wall_clock_s"], tool_call_budget=task["tool_call_budget"])
    llm = args.policy in ("context", "llm", "reread")
    stop_reason, model_auth, tools = "not_started", None, None
    try:
        await tm_user.signup()
        await ag_user.signup()
        canvas_id = await tm_user.create_canvas(f"{args.task} eval {trial_id}")
        await tm_user.invite(canvas_id, ag_user.username)
        await ag_user.accept(canvas_id)
        if args.viewer:
            vname, vpass = args.viewer.split(":", 1)
            viewer = RelayUser(args.relay_url, vname, vpass, "viewer", AttemptLog(), args.origin)
            try:
                await viewer.login()
            except Exception:
                await viewer.signup()
            await tm_user.invite(canvas_id, vname)
            await viewer.accept(canvas_id)
            print(f"viewer canvas: {canvas_id}", file=sys.stderr, flush=True)
        client_kwargs = None
        if llm:
            client_kwargs, model_auth = await resolve_model_auth(args.base_url, os.environ.get("OPENAI_API_KEY"))
        await tm_user.connect(canvas_id)
        await teammate.seed()
        await ag_user.connect(canvas_id)
        await asyncio.sleep(0.2 + args.start_delay)
        tools = SuiteTools(ag_user, scenario, log.t0, task, teammate)
        if args.policy == "oracle":
            stop_reason = await run_oracle(tools, task, teammate.roles, task["oracle"])
        elif args.policy == "broken":
            stop_reason = await run_oracle(tools, task, teammate.roles, task["broken"])
        elif args.policy == "null":
            stop_reason = "done"
        else:
            stop_reason = await run_llm(
                tools, scenario, args.model, args.base_url, reread=args.policy == "reread",
                context=args.policy == "context", deadline=time.monotonic() + task["wall_clock_s"],
                client_kwargs=client_kwargs, prompt=prompt, tool_specs=SUITE_TOOL_SPECS)
        await asyncio.sleep(args.settle_s)
    finally:
        await ag_user.close()
        await tm_user.close()

    operations, final_shapes = await fetch_journal(args.db_url, canvas_id)
    scores = grade_task(task, final_shapes, teammate.roles, tools.answer_value if tools else None,
                        tools.asks if tools else [], teammate_acted=teammate.fired if task.get("teammate") else None,
                        agent_writes=len(tools.writes) if tools else 0)
    if task.get("protect") and tools:
        prot = teammate.roles.get(task["protect"]["role"])
        hits = [w for w in tools.writes if w["after_teammate"] and w["shape_id"] in
                (prot, teammate.roles.get(task["protect"]["role"] + "#t"))]
        scores["first_touch_protected_call"] = hits[0]["model_call"] if hits else None
        scores["conflicts"] = sum(1 for w in tools.writes if w["code"] == "conflict")
    return {
        "trial_id": trial_id, "task_id": args.task, "category": task["category"], "difficulty": task["difficulty"],
        "policy": args.policy, "model": args.model if llm else None,
        "base_url_host": urlparse(args.base_url).hostname if llm else None, "model_auth": model_auth,
        "canvas_id": canvas_id, "prompt": prompt, "stop_reason": stop_reason,
        "roles": teammate.roles, "teammate_actions": teammate.actions, "answer": tools.answer_value if tools else None,
        "asks": tools.asks if tools else [], "writes": tools.writes if tools else [],
        "model_calls": tools.model_call if tools else 0,
        "attempts": log.entries, "decisions": tools.decisions if tools else [],
        "transcript": tools.transcript if tools and llm else None, "operations": operations,
        "final_board": {"shapes": final_shapes}, "scores": scores,
    }


async def run_queue_task(args: argparse.Namespace) -> dict[str, Any]:
    from evalenv.run_trial import run_trial
    from evalenv.scenario import DEFAULT_SCENARIO

    q = QUEUE_TASKS[args.task]
    ns = argparse.Namespace(variant=q["variant"], policy=args.policy, model=args.model, base_url=args.base_url,
                            relay_url=args.relay_url, db_url=args.db_url, origin=args.origin,
                            scenario=str(DEFAULT_SCENARIO), settle_s=args.settle_s)
    rec = await run_trial(ns)
    rec.update({"task_id": args.task, "category": "collab", "difficulty": q["difficulty"],
                "model_calls": (rec.get("transcript") or {}).get("calls") and len(rec["transcript"]["calls"]) or 0})
    return rec


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--task", choices=TASK_IDS + V2_TASK_IDS, required=True)
    p.add_argument("--policy", choices=("context", "llm", "reread", "oracle", "broken", "null", "blind"), default="context")
    p.add_argument("--model", default=os.environ.get("EVAL_MODEL", DEFAULT_MODEL))
    p.add_argument("--base-url", default=os.environ.get("EVAL_BASE_URL") or os.environ.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL)
    p.add_argument("--relay-url", default=os.environ.get("RELAY_URL", DEFAULT_RELAY_URL))
    p.add_argument("--db-url", default=os.environ.get("DATABASE_URL", DEFAULT_DB_URL))
    p.add_argument("--origin", default=os.environ.get("RELAY_ORIGIN", DEFAULT_ORIGIN))
    p.add_argument("--settle-s", type=float, default=0.5)
    p.add_argument("--viewer", help="USER:PASS of a relay user to invite as an observer (for demos)")
    p.add_argument("--start-delay", type=float, default=0.0, help="seconds to wait after seeding (for demos)")
    p.add_argument("--out", required=True, help="output directory, or a path ending in .json")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.task in QUEUE_TASKS:
        if args.policy in ("oracle", "broken", "null"):
            print(f"{args.task} uses the queue harness; policies: context, llm, reread, blind", file=sys.stderr)
            return 2
        record = asyncio.run(run_queue_task(args))
    else:
        if args.policy == "blind":
            print("blind applies only to collab-01/02", file=sys.stderr)
            return 2
        record = asyncio.run(run_suite_task(args))
    out = Path(args.out)
    if out.suffix != ".json":
        out.mkdir(parents=True, exist_ok=True)
        out = out / f"{record['trial_id']}.json"
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2, default=str))
    s = record["scores"]
    print(json.dumps({"trial_id": record["trial_id"], "task": record["task_id"], "out": str(out),
                      "stop_reason": record["stop_reason"], "success": s.get("success"),
                      **{k: v for k, v in s.items() if k in ("fraction", "collab_label", "checks", "checkin_handling")}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

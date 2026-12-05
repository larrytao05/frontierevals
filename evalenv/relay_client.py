"""Async client for the relay whiteboard: HTTP auth/canvas setup plus the canvas WebSocket."""

from __future__ import annotations

import asyncio
import copy
import json
import time
import uuid
from typing import Any, Awaitable, Callable

import httpx
import websockets

DEFAULT_ORIGIN = "http://localhost:5173"
COMMAND_TIMEOUT_S = 15.0

EventListener = Callable[[dict[str, Any]], Awaitable[None] | None]


class AttemptLog:
    """Shared log of every command attempt by every actor, applied or not.

    Conflicts and errors are rejected before relay writes to `canvas_operation`, so this
    log is the only record of them.
    """

    def __init__(self, t0: float | None = None) -> None:
        self.t0 = t0 if t0 is not None else time.monotonic()
        self.entries: list[dict[str, Any]] = []

    def now(self) -> float:
        return round(time.monotonic() - self.t0, 4)

    def record(self, **entry: Any) -> dict[str, Any]:
        entry = {"seq": len(self.entries) + 1, "t": self.now(), **entry}
        self.entries.append(entry)
        return entry


class RelayError(RuntimeError):
    pass


class RelayUser:
    """One relay account with its own cookie, socket, shape mirror and event log."""

    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        actor: str,
        attempt_log: AttemptLog,
        origin: str = DEFAULT_ORIGIN,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.actor = actor
        self.attempt_log = attempt_log
        self.origin = origin
        self.http = httpx.AsyncClient(
            base_url=self.base_url, headers={"Origin": origin}, timeout=30.0
        )
        self.user_id: str | None = None
        self.session: str | None = None
        self.canvas_id: str | None = None
        self.connection_id: str | None = None
        self.shapes: dict[str, dict[str, Any]] = {}
        self.canvas_revision: int = 0
        self.events: list[dict[str, Any]] = []
        self._ws: Any = None
        self._reader: asyncio.Task | None = None
        self._pending: dict[str, asyncio.Future] = {}
        self._listeners: list[EventListener] = []
        self._snapshot_ready = asyncio.Event()
        self.closed = asyncio.Event()

    # ---- HTTP -----------------------------------------------------------------

    async def _post(self, path: str, body: dict | None = None) -> httpx.Response:
        resp = await self.http.post(path, json=body)
        if resp.status_code >= 400:
            raise RelayError(f"{self.actor}: POST {path} -> {resp.status_code} {resp.text}")
        return resp

    def _take_cookie(self, resp: httpx.Response) -> None:
        token = resp.cookies.get("session") or self.http.cookies.get("session")
        if not token:
            raise RelayError(f"{self.actor}: no session cookie in auth response")
        self.session = token
        self.http.cookies.set("session", token)

    async def signup(self) -> dict[str, Any]:
        resp = await self._post(
            "/api/auth/signup", {"username": self.username, "password": self.password}
        )
        self._take_cookie(resp)
        user = resp.json()["user"]
        self.user_id = str(user["id"])
        return user

    async def login(self) -> dict[str, Any]:
        resp = await self._post(
            "/api/auth/login", {"username": self.username, "password": self.password}
        )
        self._take_cookie(resp)
        user = resp.json()["user"]
        self.user_id = str(user["id"])
        return user

    async def create_canvas(self, title: str) -> str:
        resp = await self._post("/api/canvases", {"title": title})
        return str(resp.json()["canvas"]["id"])

    async def invite(self, canvas_id: str, username: str) -> None:
        await self._post(f"/api/canvases/{canvas_id}/invites", {"username": username})

    async def accept(self, canvas_id: str) -> None:
        await self._post(f"/api/canvases/{canvas_id}/invites/accept")

    # ---- WebSocket ------------------------------------------------------------

    def ws_url(self, canvas_id: str) -> str:
        scheme = "wss" if self.base_url.startswith("https") else "ws"
        host = self.base_url.split("://", 1)[1]
        return f"{scheme}://{host}/ws/canvases/{canvas_id}"

    async def connect(self, canvas_id: str) -> dict[str, Any]:
        """Open the canvas socket and return the parsed snapshot."""
        if not self.session:
            raise RelayError(f"{self.actor}: connect before signup/login")
        self.canvas_id = canvas_id
        self._ws = await websockets.connect(
            self.ws_url(canvas_id),
            origin=self.origin,
            additional_headers={"Cookie": f"session={self.session}"},
            max_size=None,
        )
        first = json.loads(await asyncio.wait_for(self._ws.recv(), COMMAND_TIMEOUT_S))
        if first.get("type") != "snapshot":
            raise RelayError(f"{self.actor}: expected snapshot, got {first}")
        self._apply_snapshot(first)
        self._reader = asyncio.create_task(self._read_loop(), name=f"reader-{self.actor}")
        return first

    def _apply_snapshot(self, snap: dict[str, Any]) -> None:
        self.connection_id = str(snap.get("connection_id"))
        self.canvas_revision = int(snap["canvas_revision"])
        self.shapes = {}
        for shape in snap.get("shapes", []):
            self.shapes[str(shape["id"])] = _norm_shape(shape)
        self._snapshot_ready.set()

    def add_listener(self, listener: EventListener) -> None:
        self._listeners.append(listener)

    async def _read_loop(self) -> None:
        try:
            async for raw in self._ws:
                msg = json.loads(raw)
                await self._dispatch(msg)
        except websockets.ConnectionClosed:
            pass
        finally:
            self.closed.set()
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_exception(RelayError(f"{self.actor}: socket closed"))

    async def _dispatch(self, msg: dict[str, Any]) -> None:
        mtype = msg.get("type")
        if mtype == "operation.applied":
            msg = {**msg, "received_t": self.attempt_log.now()}
            shape = msg.get("shape")
            if shape:
                self._merge_shape(_norm_shape(shape))
            rev = msg.get("canvas_revision")
            if isinstance(rev, int) and rev > self.canvas_revision:
                self.canvas_revision = rev
            self.events.append(msg)
        elif mtype == "error" and msg.get("code") == "conflict" and msg.get("shape"):
            self._merge_shape(_norm_shape(msg["shape"]))
        op_id = msg.get("operation_id")
        if op_id and op_id in self._pending and mtype in ("operation.applied", "error"):
            fut = self._pending.pop(op_id)
            if not fut.done():
                fut.set_result(msg)
        if mtype == "operation.applied":
            for listener in list(self._listeners):
                result = listener(msg)
                if asyncio.iscoroutine(result):
                    await result

    def _merge_shape(self, shape: dict[str, Any]) -> None:
        current = self.shapes.get(shape["id"])
        if current is None or shape["revision"] >= current["revision"]:
            self.shapes[shape["id"]] = shape

    async def send_command(self, command: dict[str, Any]) -> dict[str, Any]:
        """Send one durable command and wait for its `operation.applied` or `error`.

        Never retries. Every attempt is appended to the shared attempt log.
        """
        op_id = command["operation_id"]
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._pending[op_id] = fut
        rev_at_send = self.canvas_revision
        t_sent = self.attempt_log.now()
        try:
            await self._ws.send(json.dumps(command))
            response = await asyncio.wait_for(fut, COMMAND_TIMEOUT_S)
        except (asyncio.TimeoutError, RelayError, websockets.ConnectionClosed) as exc:
            self._pending.pop(op_id, None)
            response = {"type": "error", "operation_id": op_id, "code": "client_error", "message": str(exc) or type(exc).__name__}
        if response.get("type") == "operation.applied":
            response_type = "applied"
        elif response.get("code") == "conflict":
            response_type = "conflict"
        else:
            response_type = "error"
        self.attempt_log.record(
            actor=self.actor,
            operation_id=op_id,
            command_type=command["type"],
            request=copy.deepcopy(command),
            response_type=response_type,
            response_body={k: v for k, v in response.items() if k != "received_t"},
            board_revision_at_send=rev_at_send,
            t_sent=t_sent,
        )
        return response

    async def create_shape(self, kind: str, properties: dict[str, Any], shape_id: str | None = None) -> dict[str, Any]:
        return await self.send_command(
            {
                "type": "shape.create",
                "operation_id": str(uuid.uuid4()),
                "shape_id": shape_id or str(uuid.uuid4()),
                "kind": kind,
                "properties": properties,
            }
        )

    async def update_shape(self, shape_id: str, expected_revision: int, patch: dict[str, Any]) -> dict[str, Any]:
        return await self.send_command(
            {
                "type": "shape.update",
                "operation_id": str(uuid.uuid4()),
                "shape_id": shape_id,
                "expected_revision": int(expected_revision),
                "patch": patch,
            }
        )

    def visible_shapes(self) -> list[dict[str, Any]]:
        return [s for s in self.shapes.values() if not s.get("deleted")]

    async def close(self) -> None:
        if self._ws is not None:
            await self._ws.close()
        if self._reader is not None:
            try:
                await asyncio.wait_for(self._reader, 5)
            except Exception:  # noqa: BLE001 - shutdown best effort
                self._reader.cancel()
        await self.http.aclose()


def _norm_shape(shape: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(shape["id"]),
        "kind": shape["kind"],
        "properties": dict(shape["properties"]),
        "revision": int(shape["revision"]),
        "deleted": bool(shape.get("deleted", False)),
    }

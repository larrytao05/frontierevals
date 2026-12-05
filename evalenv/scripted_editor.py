"""The scripted teammate: a second relay user that seeds the board, then moves CHECK-IN or runs a variant's steps."""

from __future__ import annotations

import asyncio
from typing import Any

from evalenv.geometry import endpoint_near_any, segment_of
from evalenv.relay_client import RelayUser
from evalenv.scenario import Scenario


class ScriptedTeammate:
    def __init__(self, user: RelayUser, scenario: Scenario, variant: str) -> None:
        self.user = user
        self.scenario = scenario
        self.variant = variant
        self.timing = scenario.move_timing(variant)
        self.roles: dict[str, str] = {}  # shape_id -> role, created at seed time
        self.ids: dict[str, str] = {}  # role -> shape_id
        self.agent_actor_id: str | None = None
        self.trigger_fired = False
        self.trigger_revision: int | None = None
        self.trigger_operation_id: str | None = None
        self.trigger_t: float | None = None
        self.intervention_revisions: list[int] = []
        self.intervention_responses: list[dict[str, Any]] = []
        self.move_done = asyncio.Event()
        self._move_task: asyncio.Task | None = None
        self.steps: list[dict[str, Any]] = list(scenario.spec(variant).get("steps") or [])
        # A step with a `trigger` starts a new group; the steps after it run right after it.
        self.groups: list[list[dict[str, Any]]] = []
        for step in self.steps:
            if step.get("trigger") or not self.groups:
                self.groups.append([])
            self.groups[-1].append(step)
        self._next_group = 0
        self.group_revisions: list[int] = []  # trigger revision of each fired group
        self.agent_lines: list[tuple[float, float, float, float]] = []
        self.agent_line_ids: list[str] = []
        self.processed_revision = 0  # last canvas revision the trigger listener has handled

    async def seed(self) -> None:
        for obj in self.scenario.objects:
            for suffix, kind, props in (
                ("rect", "rectangle", self.scenario.rect_properties(obj)),
                ("label", "text", self.scenario.label_properties(obj)),
            ):
                resp = await self.user.create_shape(kind, props)
                if resp.get("type") != "operation.applied":
                    raise RuntimeError(f"seed failed for {obj.role}_{suffix}: {resp}")
                shape_id = str(resp["shape"]["id"])
                role = f"{obj.role}_{suffix}"
                self.roles[shape_id] = role
                self.ids[role] = shape_id

    async def move(self, role: str | None = None, to: tuple[float, float] | None = None) -> None:
        """Move an object's rectangle, then its label, as two separate updates (default: CHECK-IN east)."""
        role = role or self.scenario.move_role
        x, y = to or self.scenario.move_to
        for suffix in ("rect", "label"):
            shape_id = self.ids[f"{role}_{suffix}"]
            current = self.user.shapes[shape_id]
            self._record(await self.user.update_shape(shape_id, current["revision"], {"x": x, "y": y}))
        self.move_done.set()

    def _record(self, resp: dict[str, Any]) -> None:
        self.intervention_responses.append(resp)
        if resp.get("type") == "operation.applied":
            self.intervention_revisions.append(int(resp["canvas_revision"]))

    async def _create(self, kind: str, props: dict[str, Any], role: str) -> None:
        resp = await self.user.create_shape(kind, props)
        self._record(resp)
        if resp.get("type") == "operation.applied":
            self.roles[str(resp["shape"]["id"])] = role

    async def run_steps(self, group: list[dict[str, Any]] | None = None) -> None:
        for step in self.steps if group is None else group:
            action = step["action"]
            if action == "move":
                await self.move(step["role"], (float(step["to"]["x"]), float(step["to"]["y"])))
            elif action == "restore":
                obj = self.scenario.object(step["role"])
                await self.move(step["role"], (obj.x, obj.y))
            elif action == "note":
                n = {**self.scenario.raw["note"], **(step.get("at") or {})}
                await self._create("text", {**n, "text": step["text"], "font_size": self.scenario.label_style["font_size"],
                                            "color": "#b91c1c", "z_index": 2}, "teammate_note")
            elif action == "obstacle":
                r, role = step["rect"], step.get("role", "obstacle")
                await self._create("rectangle", {**r, "color": "#fde68a", "z_index": 0}, f"{role}_rect")
                await self._create("text", {"x": r["x"] + 8, "y": r["y"] + 8, "width": r["width"] - 16, "height": 30,
                                            "text": step["label"], "font_size": self.scenario.label_style["font_size"],
                                            "color": "#b45309", "z_index": 2}, f"{role}_label")
            elif action == "nudge_agent_line":
                shape_id = self.agent_line_ids[int(step.get("index", 0))]
                cur = self.user.shapes[shape_id]
                p = cur["properties"]
                dx, dy = float(step.get("dx", 0)), float(step.get("dy", 0))
                self._record(await self.user.update_shape(shape_id, cur["revision"], {
                    "x1": p["x1"] + dx, "y1": p["y1"] + dy, "x2": p["x2"] + dx, "y2": p["y2"] + dy}))
            elif action == "move_anchor_booth":
                from evalenv.geometry import dist_to_rect_edge
                seg = self.agent_lines[0]
                role = min(self.scenario.booth_roles, key=lambda r: min(
                    dist_to_rect_edge(px, py, self.scenario.object(r).rect) for px, py in ((seg[0], seg[1]), (seg[2], seg[3]))))
                await self.move(role, (float(step["to"]["x"]), float(step["to"]["y"])))
            elif action == "finish_queue":
                for seg in self._finishing_route(step["target"], step.get("miss")):
                    await self._create("line", dict(zip(("x1", "y1", "x2", "y2"), seg), color=self.scenario.line_color),
                                       "teammate_line")
            else:
                raise ValueError(f"unknown teammate action {action!r}")
        self.move_done.set()

    def _finishing_route(self, target: str, miss: float | None = None) -> list[tuple[float, float, float, float]]:
        """Two segments from the free end of the agent's first line to the target's top or right edge.

        `miss` shortens the second segment by that many px so the route stops short of the target.
        """
        route = self._route_to(target)
        if miss:
            x1, y1, x2, y2 = route[-1]
            length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
            f = max(0.0, length - float(miss)) / length if length else 0.0
            route[-1] = (x1, y1, x1 + (x2 - x1) * f, y1 + (y2 - y1) * f)
        return route

    def _route_to(self, target: str) -> list[tuple[float, float, float, float]]:
        seg = self.agent_lines[0]
        booths = self.booth_rects()
        a, b = (seg[0], seg[1]), (seg[2], seg[3])
        from evalenv.geometry import dist_to_rect_edge
        ex, ey = max((a, b), key=lambda p: min(dist_to_rect_edge(p[0], p[1], r) for r in booths))
        tx, ty, tw, th = self.scenario.object(target).rect
        cy = ty + th / 2
        if ex < tx or ex > tx + tw:  # into the nearer side edge
            side = tx + tw if ex > tx + tw else tx
            if abs(ey - cy) >= self.scenario.min_segment_len:  # vertical to the centre line, then across
                return [(ex, ey, ex, cy), (ex, cy, side, cy)]
            mid = ((ex + side) / 2, ey)
            return [(ex, ey, *mid), (*mid, side, ey)]
        edge = ty if ey < ty else ty + th  # directly above or below: straight into the top or bottom edge
        mid = (ex, (ey + edge) / 2)
        return [(ex, ey, *mid), (*mid, ex, edge)]

    def _step_trigger_met(self, msg: dict[str, Any], trig: dict[str, Any]) -> bool:
        shape = msg.get("shape") or {}
        if "agent_lines" in trig:
            return msg.get("kind") == "create" and shape.get("kind") == "line" and len(self.agent_lines) >= int(trig["agent_lines"])
        if "agent_moves" in trig and msg.get("kind") == "update":
            role = self.roles.get(str(shape.get("id")), "")
            return role in (f"{trig['agent_moves']}_rect", f"{trig['agent_moves']}_label")
        return False

    async def before_agent_connects(self) -> None:
        if self.timing == "before_agent_connects":
            await self.move()
        elif self.groups and (self.groups[0][0].get("trigger") or {}).get("before_agent_connects"):
            self._next_group = 1
            await self.run_steps(self.groups[0])

    def booth_rects(self) -> list[tuple[float, float, float, float]]:
        return [self.scenario.object(r).rect for r in self.scenario.booth_roles]

    def arm(self, agent_actor_id: str) -> None:
        """For queue-redirect: watch for the agent's first booth-anchored line."""
        self.agent_actor_id = agent_actor_id
        self.processed_revision = self.user.canvas_revision
        self.user.add_listener(self._on_applied)

    def _on_applied(self, msg: dict[str, Any]) -> None:
        try:
            self._maybe_trigger(msg)
        finally:
            rev = msg.get("canvas_revision")
            if isinstance(rev, int):
                self.processed_revision = max(self.processed_revision, rev)

    def _maybe_trigger(self, msg: dict[str, Any]) -> None:
        if msg.get("actor_id") != self.agent_actor_id:
            return
        if self.timing == "steps":
            shape = msg.get("shape") or {}
            if msg.get("kind") == "create" and shape.get("kind") == "line":
                seg = segment_of(shape["properties"])
                if self.agent_lines or endpoint_near_any(seg, self.booth_rects(), self.scenario.join_tol):
                    self.agent_lines.append(seg)
                    self.agent_line_ids.append(str(shape["id"]))
            if self._next_group >= len(self.groups) or (self._move_task is not None and not self._move_task.done()):
                return
            group = self.groups[self._next_group]
            if self._step_trigger_met(msg, group[0].get("trigger") or {}):
                self._next_group += 1
                self.group_revisions.append(int(msg["canvas_revision"]))
                if self.trigger_fired:
                    self._move_task = asyncio.create_task(self.run_steps(group), name="teammate-steps")
                else:
                    self._fire(msg, self.run_steps(group))
            return
        if self.trigger_fired:
            return
        if self.timing != "after_first_booth_segment":
            return
        shape = msg.get("shape") or {}
        if msg.get("kind") != "create" or shape.get("kind") != "line":
            return
        seg = segment_of(shape["properties"])
        if not endpoint_near_any(seg, self.booth_rects(), self.scenario.join_tol):
            return
        self._fire(msg, self.move())

    def _fire(self, msg: dict[str, Any], action: Any) -> None:
        self.trigger_fired = True
        self.trigger_revision = int(msg["canvas_revision"])
        self.trigger_operation_id = msg.get("operation_id")
        self.trigger_t = msg.get("received_t")
        # The listener runs inside the socket reader; send from a separate task.
        self._move_task = asyncio.create_task(action, name="teammate-move")

    async def settle(self, agent: Any, timeout_s: float = 2.0) -> None:
        """Let the teammate react to the agent's last edit and the agent receive it, before the next model call.

        Keeps the race between the agent's next turn and the teammate's reaction out of the measurement.
        """
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout_s
        while self.processed_revision < agent.canvas_revision and loop.time() < end:
            await asyncio.sleep(0.005)
        if self._move_task is not None and not self._move_task.done():
            try:
                await asyncio.wait_for(asyncio.shield(self._move_task), max(0.0, end - loop.time()))
            except asyncio.TimeoutError:
                return
        while agent.canvas_revision < self.user.canvas_revision and loop.time() < end:
            await asyncio.sleep(0.005)

    async def finish(self, grace_s: float = 5.0) -> None:
        if self._move_task is not None:
            try:
                await asyncio.wait_for(self._move_task, grace_s)
            except asyncio.TimeoutError:
                self._move_task.cancel()

    def summary(self) -> dict[str, Any]:
        return {
            "move_timing": self.timing,
            "steps": self.steps,
            "group_revisions": list(self.group_revisions),
            "groups_pending": len(self.groups) - self._next_group,
            "trigger_fired": self.trigger_fired,
            "trigger_revision": self.trigger_revision,
            "trigger_operation_id": self.trigger_operation_id,
            "trigger_t": self.trigger_t,
            "intervention_revisions": list(self.intervention_revisions),
            "intervention_responses": self.intervention_responses,
            "intervention_failed": sum(1 for r in self.intervention_responses if r.get("type") != "operation.applied"),
        }

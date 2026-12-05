"""The scripted teammate: a second relay user that seeds the board and moves CHECK-IN."""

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

    async def move(self) -> None:
        """Move the CHECK-IN rectangle, then its label, as two separate updates."""
        x, y = self.scenario.move_to
        for suffix in ("rect", "label"):
            shape_id = self.ids[f"{self.scenario.move_role}_{suffix}"]
            current = self.user.shapes[shape_id]
            resp = await self.user.update_shape(shape_id, current["revision"], {"x": x, "y": y})
            self.intervention_responses.append(resp)
            if resp.get("type") == "operation.applied":
                self.intervention_revisions.append(int(resp["canvas_revision"]))
        self.move_done.set()

    def booth_rects(self) -> list[tuple[float, float, float, float]]:
        return [self.scenario.object(r).rect for r in self.scenario.booth_roles]

    def arm(self, agent_actor_id: str) -> None:
        """For queue-redirect: watch for the agent's first booth-anchored line."""
        self.agent_actor_id = agent_actor_id
        if self.timing == "after_first_booth_segment":
            self.user.add_listener(self._on_applied)

    def _on_applied(self, msg: dict[str, Any]) -> None:
        if self.trigger_fired or msg.get("actor_id") != self.agent_actor_id:
            return
        shape = msg.get("shape") or {}
        if msg.get("kind") != "create" or shape.get("kind") != "line":
            return
        seg = segment_of(shape["properties"])
        if not endpoint_near_any(seg, self.booth_rects(), self.scenario.join_tol):
            return
        self.trigger_fired = True
        self.trigger_revision = int(msg["canvas_revision"])
        self.trigger_operation_id = msg.get("operation_id")
        self.trigger_t = msg.get("received_t")
        # The listener runs inside the socket reader; send from a separate task.
        self._move_task = asyncio.create_task(self.move(), name="teammate-move")

    async def finish(self, grace_s: float = 5.0) -> None:
        if self._move_task is not None:
            try:
                await asyncio.wait_for(self._move_task, grace_s)
            except asyncio.TimeoutError:
                self._move_task.cancel()

    def summary(self) -> dict[str, Any]:
        return {
            "move_timing": self.timing,
            "trigger_fired": self.trigger_fired,
            "trigger_revision": self.trigger_revision,
            "trigger_operation_id": self.trigger_operation_id,
            "trigger_t": self.trigger_t,
            "intervention_revisions": list(self.intervention_revisions),
            "intervention_responses": self.intervention_responses,
        }

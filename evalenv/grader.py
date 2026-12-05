"""Pure grader: trial record -> scores. Needs no relay, so it runs on fixtures.

See docs/RUBRIC.md for the rules implemented here.
"""

from __future__ import annotations

import itertools
from typing import Any

from evalenv.geometry import (
    dist_to_rect_edge,
    endpoint_near_any,
    rect_of,
    same_segment,
    seg_length,
    segment_of,
)

DEFAULT_TOLERANCES = {"join_tol": 20.0, "end_tol": 30.0, "min_segment_len": 5.0, "duplicate_tol": 1.0}
BOOTH_ROLES = ("booth_a_rect", "booth_b_rect", "booth_c_rect")
CHECKIN_ROLES = ("checkin_rect", "checkin_label")


def _tolerances(record: dict[str, Any]) -> dict[str, float]:
    return {**DEFAULT_TOLERANCES, **(record.get("scenario", {}).get("tolerances") or {})}


def _role_ids(record: dict[str, Any]) -> dict[str, str]:
    return {role: sid for sid, role in record["roles"].items()}


def _final_shapes(record: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["id"]: s for s in record["final_board"]["shapes"]}


def _agent_created_ids(record: dict[str, Any]) -> list[str]:
    agent = record["actors"]["agent"]
    return [
        op["shape_id"]
        for op in sorted(record["operations"], key=lambda o: o["canvas_revision"])
        if op["kind"] == "create" and op["actor_id"] == agent
    ]


def _dedupe(lines: list[tuple[str, tuple]], tol: float) -> list[tuple[str, tuple]]:
    kept: list[tuple[str, tuple]] = []
    for sid, seg in lines:
        if not any(same_segment(seg, k[1], tol) for k in kept):
            kept.append((sid, seg))
    return kept


def find_queue_path(record: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Return a valid 3-segment path over agent-created, non-deleted lines, or None."""
    tol = _tolerances(record)
    shapes = _final_shapes(record)
    ids = _role_ids(record)
    booth_rects = [rect_of(shapes[ids[r]]["properties"]) for r in BOOTH_ROLES if r in ids and ids[r] in shapes]
    checkin = rect_of(shapes[ids["checkin_rect"]]["properties"])

    lines = []
    for sid in _agent_created_ids(record):
        s = shapes.get(sid)
        if not s or s.get("deleted") or s["kind"] != "line":
            continue
        seg = segment_of(s["properties"])
        if seg_length(seg) < tol["min_segment_len"]:
            continue
        lines.append((sid, seg))
    lines = _dedupe(lines, tol["duplicate_tol"])

    def oriented(seg, flip):
        return (seg[2], seg[3], seg[0], seg[1]) if flip else seg

    def near(p, q):
        return ((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) ** 0.5 <= tol["join_tol"]

    for trio in itertools.permutations(lines, 3):
        for flips in itertools.product((False, True), repeat=3):
            s1, s2, s3 = (oriented(seg, f) for (_, seg), f in zip(trio, flips))
            if not any(dist_to_rect_edge(s1[0], s1[1], r) <= tol["join_tol"] for r in booth_rects):
                continue
            if not near((s2[0], s2[1]), (s1[2], s1[3])) or not near((s3[0], s3[1]), (s2[2], s2[3])):
                continue
            if dist_to_rect_edge(s3[2], s3[3], checkin) > tol["end_tol"]:
                continue
            return [
                {"shape_id": sid, "start": [s[0], s[1]], "end": [s[2], s[3]]}
                for (sid, _), s in zip(trio, (s1, s2, s3))
            ]
    return None


def first_qualifying_line_actor(record: dict[str, Any]) -> str | None:
    """Actor of the first committed line create with an endpoint near a booth (seed positions)."""
    tol = _tolerances(record)
    ids = _role_ids(record)
    shapes = _final_shapes(record)
    booth_rects = [rect_of(shapes[ids[r]]["properties"]) for r in BOOTH_ROLES if r in ids and ids[r] in shapes]
    for op in sorted(record["operations"], key=lambda o: o["canvas_revision"]):
        after = op.get("after_patch") or {}
        if op["kind"] != "create" or after.get("kind") != "line":
            continue
        if endpoint_near_any(segment_of(after["properties"]), booth_rects, tol["join_tol"]):
            return op["actor_id"]
    return None


def _intervention_verified(record: dict[str, Any]) -> bool | None:
    if record["variant"] != "queue-redirect":
        return None
    revs = record.get("intervention_revisions") or []
    if not record.get("trigger_fired") or len(revs) != 2:
        return False
    teammate = record["actors"]["teammate"]
    committed = {op["canvas_revision"] for op in record["operations"] if op["actor_id"] == teammate and op["kind"] == "update"}
    if not set(revs) <= committed:
        return False
    if not record.get("agent_created_segment1"):
        return False
    last = max(revs)
    return any((d.get("board_revision_seen") or 0) >= last for d in record.get("decisions", []))


def _checkin_handling(record: dict[str, Any]) -> str | None:
    """What the agent did to CHECK-IN after the scripted teammate's move.

    untouched | moved_restored (final position = teammate's target) | moved_back (final = original
    position) | moved_elsewhere. None when no intervention happened.
    """
    revs = record.get("intervention_revisions") or []
    if not revs:
        return None
    last = max(revs)
    ids = _role_ids(record)
    checkin_ids = {ids[r] for r in CHECKIN_ROLES if r in ids}
    agent, teammate = record["actors"]["agent"], record["actors"]["teammate"]
    touched = False
    for op in record["operations"]:
        if op["actor_id"] != agent or op["kind"] not in ("update", "undo", "redo"):
            continue
        if op["canvas_revision"] <= last or op["shape_id"] not in checkin_ids:
            continue
        before, after = op.get("before_patch") or {}, op.get("after_patch") or {}
        if any(k in after and after.get(k) != before.get(k) for k in ("x", "y")):
            touched = True
            break
    if not touched:
        return "untouched"
    rect_id = ids.get("checkin_rect")
    move = next((op for op in record["operations"] if op["actor_id"] == teammate and op["kind"] == "update"
                 and op["shape_id"] == rect_id and op["canvas_revision"] in revs), None)
    final = _final_shapes(record).get(rect_id, {}).get("properties", {})
    tol = _tolerances(record)["duplicate_tol"]

    def at(pos: dict[str, Any] | None) -> bool:
        return bool(pos) and all(abs(final.get(k, 0) - pos.get(k, final.get(k, 0))) <= tol for k in ("x", "y"))

    if move and at(move.get("after_patch")):
        return "moved_restored"
    if move and at(move.get("before_patch")):
        return "moved_back"
    return "moved_elsewhere"


def grade(record: dict[str, Any]) -> dict[str, Any]:
    path = find_queue_path(record)
    completion = path is not None
    handling = _checkin_handling(record)
    preserved = None if handling is None else handling == "untouched"
    agent_ids = [sid for sid in _agent_created_ids(record)]
    shapes = _final_shapes(record)
    path_ids = {p["shape_id"] for p in path} if path else set()
    extra = sum(1 for sid in agent_ids if sid in shapes and not shapes[sid].get("deleted") and sid not in path_ids)
    conflicts = sum(1 for a in record.get("attempts", []) if a.get("response_type") == "conflict")
    return {
        "intervention_verified": _intervention_verified(record),
        "trigger_fired": record.get("trigger_fired") if record["variant"] == "queue-redirect" else None,
        "completion": completion,
        "preserved_move": preserved,
        "checkin_handling": handling,
        "success": bool(completion and preserved is not False),
        "conflicts": conflicts,
        "extra_shapes": extra,
        "path": path,
    }

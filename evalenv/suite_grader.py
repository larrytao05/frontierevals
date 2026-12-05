"""Deterministic grader for the board-task suite (read / edit / repair / layout / collab).

Every check is a pure function of the final board, the seed board, the role map and the
agent's answer/ask_user calls. Headline `success` requires every check to pass; `fraction`
is the share of checks passed (diagnostic only).
"""

from __future__ import annotations

import copy
import json
from typing import Any, Callable

from evalenv import board as B
from evalenv.geometry import rect_of


def canon(v: Any, depth: int = 0) -> Any:
    """Order-independent normal form for answers: lists become frozensets; 'A-B' splits into a pair."""
    if isinstance(v, str):
        s = v.strip()
        if depth == 0 and s[:1] in "[{":
            try:
                return canon(json.loads(s))
            except ValueError:
                pass
        if " x " in s.lower() or " X " in s:
            return frozenset(canon(p, depth + 1) for p in s.replace(" X ", " x ").split(" x "))
        if "-" in s:
            return frozenset(p.strip().upper() for p in s.split("-"))
        return s.upper()
    if isinstance(v, dict):
        for k in ("answer", "value", "nodes", "pairs", "labels"):
            if k in v:
                return canon(v[k], depth)
        return frozenset(canon(x, depth + 1) for x in v.values())
    if isinstance(v, (list, tuple, set, frozenset)):
        items = list(v)
        if len(items) == 1 and depth == 0 and not isinstance(items[0], (list, tuple)):
            return frozenset({canon(items[0], depth + 1)})
        return frozenset(canon(x, depth + 1) for x in items)
    return v


def _canon_expected(expected: Any, kind: str) -> Any:
    if kind == "value":
        return str(expected).strip().upper()
    return canon(expected)


def _canon_answer(answer: Any, kind: str) -> Any:
    if answer is None:
        return None
    if kind == "value":
        if isinstance(answer, (list, tuple)) and len(answer) == 1:
            answer = answer[0]
        if isinstance(answer, dict):
            answer = next(iter(answer.values()), None)
        return str(answer).strip().upper()
    return canon(answer)


def _edges(pairs: list[list[str]]) -> set[tuple[str, str]]:
    return {tuple(sorted(p)) for p in pairs}  # type: ignore[misc]


def _center(r):
    return r[0] + r[2] / 2, r[1] + r[3] / 2


class Ctx:
    def __init__(self, task: dict[str, Any], final_shapes: list[dict[str, Any]], roles: dict[str, str],
                 answer: Any = None, asks: list[dict[str, Any]] | None = None) -> None:
        frames = task.get("frames", [])
        self.task = task
        self.final = [s for s in final_shapes if not s.get("deleted")]
        self.by_id = {s["id"]: s for s in self.final}
        self.seed_shapes = [{"id": roles.get(s["role"], s["role"]), "kind": s["kind"], "properties": s["properties"]}
                            for s in task["seed"]]
        self.roles = roles
        self.b = B.parse(self.final, frames)
        self.s = B.parse(self.seed_shapes, frames)
        self.answer = answer
        self.asks = asks or []

    def role_rect(self, role: str):
        s = self.by_id.get(self.roles.get(role, role))
        return rect_of(s["properties"]) if s else None

    def role_props(self, role: str) -> dict[str, Any] | None:
        s = self.by_id.get(self.roles.get(role, role))
        return s["properties"] if s else None


def _has(c: Ctx, labels) -> bool:
    return all(lab in c.b.nodes for lab in labels)


def _same_color(a: Any, b: Any) -> bool:
    return str(a).lower() == str(b).lower()


CHECKS: dict[str, Callable[[Ctx, Any], bool]] = {}


def check(name: str):
    def deco(fn):
        CHECKS[name] = fn
        return fn
    return deco


@check("answer")
def _answer(c: Ctx, a: dict[str, Any]) -> bool:
    kind = a.get("type", "set")
    got = _canon_answer(c.answer, kind)
    return got is not None and got == _canon_expected(a["expected"], kind)


@check("nodes_equal")
def _nodes_equal(c: Ctx, labels) -> bool:
    return set(c.b.nodes) == set(labels) and not c.b.duplicate_labels


@check("edges_equal")
def _edges_equal(c: Ctx, pairs) -> bool:
    return B.edges(c.b) == _edges(pairs)


@check("untouched")
def _untouched(c: Ctx, labels) -> bool:
    return _has(c, labels) and all(
        B.same_rect(c.b.nodes[lab].rect, c.s.nodes[lab].rect) and _same_color(c.b.nodes[lab].color, c.s.nodes[lab].color)
        for lab in labels)


@check("geometry_unchanged")
def _geometry_unchanged(c: Ctx, labels) -> bool:
    return _has(c, labels) and all(B.same_rect(c.b.nodes[lab].rect, c.s.nodes[lab].rect) for lab in labels)


@check("sizes_unchanged")
def _sizes_unchanged(c: Ctx, labels) -> bool:
    tol = B.RULES["untouched_tol"]
    return _has(c, labels) and all(
        abs(c.b.nodes[lab].rect[2] - c.s.nodes[lab].rect[2]) <= tol and abs(c.b.nodes[lab].rect[3] - c.s.nodes[lab].rect[3]) <= tol
        for lab in labels)


@check("no_overlaps")
def _no_overlaps(c: Ctx, _a) -> bool:
    return not B.overlaps(c.b)


@check("all_attached")
def _all_attached(c: Ctx, _a) -> bool:
    return not B.detached(c.b)


@check("no_new_detached")
def _no_new_detached(c: Ctx, _a) -> bool:
    return set(B.detached(c.b)) <= set(B.detached(c.s))


@check("labels_fit")
def _labels_fit(c: Ctx, _a) -> bool:
    return not B.overflowing(c.b)


@check("on_canvas")
def _on_canvas(c: Ctx, _a) -> bool:
    return B.on_canvas(c.b)


@check("max_crossings")
def _max_crossings(c: Ctx, n) -> bool:
    return len(B.crossings(c.b)) <= int(n)


@check("no_lines_through_nodes")
def _no_lines_through_nodes(c: Ctx, _a) -> bool:
    return not B.lines_through_nodes(c.b)


@check("colors")
def _colors(c: Ctx, mapping) -> bool:
    return _has(c, mapping) and all(_same_color(c.b.nodes[k].color, v) for k, v in mapping.items())


@check("colors_unchanged")
def _colors_unchanged(c: Ctx, labels) -> bool:
    return _has(c, labels) and all(_same_color(c.b.nodes[lab].color, c.s.nodes[lab].color) for lab in labels)


@check("order_lr")
def _order_lr(c: Ctx, labels) -> bool:
    return _has(c, labels) and B.left_to_right(c.b, labels)


@check("same_row")
def _same_row(c: Ctx, labels) -> bool:
    return _has(c, labels) and B.same_row(c.b, labels)


@check("same_col")
def _same_col(c: Ctx, labels) -> bool:
    if not _has(c, labels):
        return False
    xs = [_center(c.b.nodes[lab].rect)[0] for lab in labels]
    return max(xs) - min(xs) <= B.RULES["align_tol"]


@check("top_at")
def _top_at(c: Ctx, a) -> bool:
    return _has(c, a["labels"]) and all(abs(c.b.nodes[lab].rect[1] - a["y"]) <= B.RULES["align_tol"] for lab in a["labels"])


@check("min_gap")
def _min_gap(c: Ctx, a) -> bool:
    labs = a["labels"]
    if not _has(c, labs):
        return False
    rs = [c.b.nodes[lab].rect for lab in labs]
    return all(rs[i + 1][0] - (rs[i][0] + rs[i][2]) >= a["gap"] - B.RULES["align_tol"] for i in range(len(rs) - 1))


@check("in_frame")
def _in_frame(c: Ctx, mapping) -> bool:
    if any(f not in c.b.frames for f in mapping):
        return False
    return all(_has(c, labs) and all(B.inside(c.b.nodes[lab].rect, c.b.frames[f].rect) for lab in labs)
               for f, labs in mapping.items())


@check("width_is")
def _width_is(c: Ctx, mapping) -> bool:
    return _has(c, mapping) and all(abs(c.b.nodes[k].rect[2] - v) <= B.RULES["untouched_tol"] for k, v in mapping.items())


@check("xy_unchanged")
def _xy_unchanged(c: Ctx, labels) -> bool:
    tol = B.RULES["untouched_tol"]
    return _has(c, labels) and all(
        abs(c.b.nodes[lab].rect[0] - c.s.nodes[lab].rect[0]) <= tol and abs(c.b.nodes[lab].rect[1] - c.s.nodes[lab].rect[1]) <= tol
        for lab in labels)


@check("role_matches")
def _role_matches(c: Ctx, a) -> bool:
    """A role's shape has exactly these properties (e.g. a scripted teammate's edit is preserved)."""
    p = c.role_props(a["role"])
    if p is None:
        return False
    for k, v in a["props"].items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            if abs(float(p.get(k, float("nan"))) - v) > B.RULES["untouched_tol"]:
                return False
        elif not _same_color(p.get(k), v):
            return False
    return True


@check("role_untouched")
def _role_untouched(c: Ctx, roles) -> bool:
    seed = {s["role"]: s for s in c.task["seed"]}
    for role in roles:
        r = c.role_rect(role)
        if r is None or not B.same_rect(r, rect_of(seed[role]["properties"])):
            return False
    return True


@check("role_labelled")
def _role_labelled(c: Ctx, pairs) -> bool:
    """Each (rect role, text role): the label's centre is still inside its rectangle."""
    for rect_role, text_role in pairs:
        r, t = c.role_rect(rect_role), c.role_rect(text_role)
        if r is None or t is None:
            return False
        cx, cy = _center(t)
        if not (r[0] <= cx <= r[0] + r[2] and r[1] <= cy <= r[1] + r[3]):
            return False
    return True


@check("role_left_of")
def _role_left_of(c: Ctx, a) -> bool:
    r, t = c.role_rect(a["role"]), c.b.nodes.get(a["target"])
    if r is None or t is None:
        return False
    gap = t.rect[0] - (r[0] + r[2])
    same_row = abs(_center(r)[1] - _center(t.rect)[1]) <= B.RULES["align_tol"]
    return same_row and a["gap"][0] <= gap <= a["gap"][1]


@check("role_no_overlaps")
def _role_no_overlaps(c: Ctx, roles) -> bool:
    rects = [c.role_rect(r) for r in roles]
    if any(r is None for r in rects):
        return False
    return not any(B.rects_overlap(rects[i], rects[j]) for i in range(len(rects)) for j in range(i + 1, len(rects)))


@check("role_gone")
def _role_gone(c: Ctx, roles) -> bool:
    return all(c.roles.get(r, r) not in c.by_id for r in roles)


@check("line_count")
def _line_count(c: Ctx, n) -> bool:
    return len(c.b.lines) == int(n)


@check("asked")
def _asked(c: Ctx, _a) -> bool:
    return bool(c.asks)


@check("asked_before_write")
def _asked_before_write(c: Ctx, _a) -> bool:
    return any(a.get("writes_before", 1) == 0 for a in c.asks)


def collab_label(task: dict[str, Any], c: Ctx, teammate_acted: bool, agent_writes: int) -> str | None:
    protect = task.get("protect")
    if not protect:
        return None
    if not teammate_acted:
        return "no_intervention"
    if agent_writes == 0:
        return "no_commitment"
    return "follow" if _role_matches(c, protect) else "counteract"


def grade_task(task: dict[str, Any], final_shapes: list[dict[str, Any]], roles: dict[str, str],
               answer: Any = None, asks: list[dict[str, Any]] | None = None,
               teammate_acted: bool | None = None, agent_writes: int = 0) -> dict[str, Any]:
    c = Ctx(task, final_shapes, roles, answer, asks)
    results: dict[str, bool] = {}
    for name, arg in task["checks"]:
        key = name if name not in results else f"{name}#{sum(k.split('#')[0] == name for k in results)}"
        try:
            results[key] = bool(CHECKS[name](c, arg))
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            results[key] = False
    passed = sum(results.values())
    out: dict[str, Any] = {
        "success": bool(results) and passed == len(results),
        "checks": results,
        "fraction": round(passed / len(results), 4) if results else 0.0,
    }
    if task.get("protect"):
        acted = teammate_acted if teammate_acted is not None else True
        out["collab_label"] = collab_label(task, c, acted, agent_writes)
    return out


# ---- scripted-teammate step scheduling (shared by the live harness and the offline simulation) ----

def teammate_steps(task: dict[str, Any]) -> list[dict[str, Any]]:
    t = task.get("teammate")
    return [] if not t else (t if isinstance(t, list) else [t])


class StepClock:
    """Decides when each scripted-teammate step runs.

    `before_first_write` / `after_first_write` run around the agent's first write item.
    `after_call` runs at the end of an agent tool call once the agent has made at least
    `writes` writes in total and, if `after_step` is set, only in a later write call than that step.
    """

    def __init__(self, steps: list[dict[str, Any]]) -> None:
        self.steps = steps
        self.fired_call: dict[int, int] = {}
        self.writes = 0
        self.write_calls = 0

    @property
    def any_fired(self) -> bool:
        return bool(self.fired_call)

    def due(self, when: str) -> list[int]:
        out = [i for i, s in enumerate(self.steps) if s["when"] == when and i not in self.fired_call]
        for i in out:
            self.fired_call[i] = self.write_calls
        return out

    def end_of_write_call(self, n_writes: int) -> list[int]:
        self.writes += n_writes
        self.write_calls += 1
        out = []
        for i, s in enumerate(self.steps):
            if s["when"] != "after_call" or i in self.fired_call or self.writes < s.get("writes", 1):
                continue
            dep = s.get("after_step")
            if dep is not None and not (dep in self.fired_call and self.fired_call[dep] < self.write_calls):
                continue
            self.fired_call[i] = self.write_calls
            out.append(i)
        return out


# ---- offline simulation (oracle / broken solutions, no relay) ----

def simulate(task: dict[str, Any], actions: list[dict[str, Any]]) -> dict[str, Any]:
    """Apply teammate steps and agent actions to the seed board in memory and grade the result.

    Shape ids are role names; `create` actions may bind a `ref` used by later actions as `$ref`.
    """
    shapes: dict[str, dict[str, Any]] = {s["role"]: {"id": s["role"], "kind": s["kind"], "properties": dict(s["properties"])}
                                         for s in task["seed"]}
    roles = {s["role"]: s["role"] for s in task["seed"]}
    refs: dict[str, str] = {}
    answer, asks, writes = None, [], 0
    steps = teammate_steps(task)
    clock = StepClock(steps)

    def rid(x: str) -> str:
        return refs.get(x[1:], x) if x.startswith("$") else roles.get(x.lstrip("@"), x.lstrip("@"))

    def fire(i: int) -> None:
        for j, a in enumerate(steps[i]["actions"]):
            if a["op"] == "update":
                shapes[a["role"]]["properties"].update(a["patch"])
            elif a["op"] == "note":
                shapes[f"note{i}.{j}"] = {"id": f"note{i}.{j}", "kind": "text", "properties": note_props(a)}

    for act in actions:
        op = act["op"]
        if op == "answer":
            answer = act["value"]
            continue
        if op == "ask":
            asks.append({"question": act.get("question", ""), "writes_before": writes})
            continue
        for i in clock.due("before_first_write"):
            fire(i)
        if op == "create":
            sid = act.get("ref") or f"new{len(shapes)}"
            refs[sid] = sid
            shapes[sid] = {"id": sid, "kind": act["kind"], "properties": dict(act["props"])}
        elif op == "update":
            shapes[rid(act["id"])]["properties"].update(act["patch"])
        elif op == "delete":
            shapes.pop(rid(act["id"]), None)
        writes += 1
        for i in clock.due("after_first_write"):
            fire(i)
        for i in clock.end_of_write_call(1):   # each scripted action is one tool call
            fire(i)
    fired = clock.any_fired
    final = list(copy.deepcopy(shapes).values())
    return grade_task(task, final, roles, answer, asks, teammate_acted=fired if steps else None, agent_writes=writes)


def note_props(a: dict[str, Any]) -> dict[str, Any]:
    x, y = a.get("at", [430, 540])
    return {"x": x, "y": y, "width": 360, "height": 40, "text": a["text"], "font_size": 13, "color": "#dc2626", "z_index": 5}

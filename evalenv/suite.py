"""The 20-task board suite: seed boards, prompts, checks, oracle and broken solutions.

Task ids are `<category>-<nn>`. collab-01/02 reuse the queue scenario variants
(`queue-redirect`, `teammate-finishes-wrong`) and their existing grader; the other 18 tasks are
defined here and graded by `evalenv.suite_grader`. Run `python -m evalenv.suite` to write
`tasks/<id>.json` for review.
"""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path
from typing import Any

from evalenv import board as B
from evalenv.geometry import dist_to_rect_edge

FILL = "#e5e7eb"
FRAME_FILL = "#f8fafc"
INK = "#111827"
LINE = "#1f2937"

QUEUE_TASKS = {
    "collab-01": {"variant": "queue-redirect", "difficulty": "easy",
                  "summary": "Draw a 3-line queue to CHECK-IN; the scripted teammate moves CHECK-IN after line 1."},
    "collab-02": {"variant": "teammate-finishes-wrong", "difficulty": "medium",
                  "summary": "The scripted teammate finishes the queue but stops 70 px short and says it is done."},
}

TOOL_HINT = ("Use create_shapes / update_shapes / delete_shapes to edit. A node is two shapes: a rectangle and "
             "its text label; to move a node, move both. Call done() when finished.")
READ_HINT = "Do not edit the board. Call answer(value) once with your final answer; that ends the task."


# ---- shape helpers ----

def node(label: str, x: float, y: float, w: float = 100, h: float = 40, color: str = FILL, fs: float = 14,
         role: str | None = None) -> list[dict[str, Any]]:
    role = role or label
    return [
        {"role": role, "kind": "rectangle", "properties": {"x": x, "y": y, "width": w, "height": h, "color": color, "z_index": 1}},
        {"role": role + "#t", "kind": "text", "properties": {"x": x, "y": y, "width": w, "height": h, "text": label,
                                                             "font_size": fs, "color": INK, "z_index": 2}},
    ]


def frame(label: str, x: float, y: float, w: float, h: float) -> list[dict[str, Any]]:
    return [
        {"role": label, "kind": "rectangle", "properties": {"x": x, "y": y, "width": w, "height": h, "color": FRAME_FILL, "z_index": 0}},
        {"role": label + "#t", "kind": "text", "properties": {"x": x + 8, "y": y + 6, "width": 150, "height": 24, "text": label,
                                                              "font_size": 16, "color": INK, "z_index": 2}},
    ]


def rect_of_role(seed: list[dict[str, Any]], role: str) -> tuple[float, float, float, float]:
    p = next(s for s in seed if s["role"] == role)["properties"]
    return p["x"], p["y"], p["width"], p["height"]


def _exit(r, toward) -> tuple[float, float]:
    cx, cy = r[0] + r[2] / 2, r[1] + r[3] / 2
    dx, dy = toward[0] - cx, toward[1] - cy
    t = min((r[2] / 2) / abs(dx) if dx else math.inf, (r[3] / 2) / abs(dy) if dy else math.inf)
    return round(cx + t * dx, 1), round(cy + t * dy, 1)


def link_seg(ra, rb) -> tuple[float, float, float, float]:
    ca, cb = (ra[0] + ra[2] / 2, ra[1] + ra[3] / 2), (rb[0] + rb[2] / 2, rb[1] + rb[3] / 2)
    (x1, y1), (x2, y2) = _exit(ra, cb), _exit(rb, ca)
    return x1, y1, x2, y2


def shorten(seg, rect, gap: float) -> tuple[float, float, float, float]:
    """Pull the (x2, y2) end back along the line until it is `gap` px from `rect`'s border."""
    x1, y1, x2, y2 = seg
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        px, py = x2 + (x1 - x2) * mid, y2 + (y1 - y2) * mid
        if dist_to_rect_edge(px, py, rect) < gap:
            lo = mid
        else:
            hi = mid
    px, py = x2 + (x1 - x2) * hi, y2 + (y1 - y2) * hi
    return x1, y1, round(px, 1), round(py, 1)


def line(role: str, seg) -> dict[str, Any]:
    return {"role": role, "kind": "line", "properties": {"x1": seg[0], "y1": seg[1], "x2": seg[2], "y2": seg[3],
                                                         "color": LINE, "z_index": 3}}


def links(seed, pairs, short: dict[tuple[str, str], float] | None = None) -> list[dict[str, Any]]:
    out = []
    for a, b in pairs:
        ra, rb = rect_of_role(seed, a), rect_of_role(seed, b)
        seg = link_seg(ra, rb)
        if short and (a, b) in short:
            seg = shorten(seg, rb, short[(a, b)])
        out.append(line(f"e:{a}-{b}", seg))
    return out


def labels_of(seed, frames=()) -> list[str]:
    return [s["properties"]["text"] for s in seed if s["kind"] == "text" and s["properties"]["text"] not in frames
            and not s["role"].startswith("note")]


def board_of(seed, frames=()) -> B.Board:
    return B.parse([{"id": s["role"], **s} for s in seed], frames)


# ---- action helpers (oracle / broken solutions) ----

def mv(role: str, x: float, y: float, **extra: Any) -> list[dict[str, Any]]:
    return [{"op": "update", "id": role, "patch": {"x": x, "y": y, **extra}},
            {"op": "update", "id": role + "#t", "patch": {"x": x, "y": y, **{k: v for k, v in extra.items() if k == "width"}}}]


def create_node(label: str, x: float, y: float, w: float = 100, h: float = 40) -> list[dict[str, Any]]:
    return [{"op": "create", "ref": s["role"], "kind": s["kind"], "props": s["properties"]} for s in node(label, x, y, w, h)]


def create_link(ra, rb, ref: str) -> dict[str, Any]:
    s = link_seg(ra, rb)
    return {"op": "create", "ref": ref, "kind": "line", "props": {"x1": s[0], "y1": s[1], "x2": s[2], "y2": s[3], "color": LINE}}


def relink(rects: dict[str, Any], pairs, seed_lines: list[str]) -> list[dict[str, Any]]:
    acts: list[dict[str, Any]] = [{"op": "delete", "id": r} for r in seed_lines]
    acts += [create_link(rects[a], rects[b], f"n:{a}-{b}") for a, b in pairs]
    return acts


def task(tid: str, difficulty: str, prompt: str, seed, checks, oracle, broken, frames=(), budget: int = 30,
         wall: int = 420, **extra: Any) -> dict[str, Any]:
    cat = tid.split("-")[0]
    hint = READ_HINT if cat == "read" else TOOL_HINT
    return {"id": tid, "category": cat, "difficulty": difficulty, "prompt": f"{' '.join(prompt.split())} {hint}",
            "frames": list(frames), "seed": seed, "checks": checks, "oracle": oracle, "broken": broken,
            "tool_call_budget": budget, "wall_clock_s": wall, **extra}


# ---- tasks ----

def read_01():
    seed = frame("PAYMENTS", 40, 80, 340, 380) + frame("SHIPPING", 420, 80, 340, 380)
    for lab, x, y in [("CARD", 70, 130), ("REFUND", 220, 130), ("FRAUD", 70, 250), ("PAYOUT", 230, 330),
                      ("WALLET", 330, 220), ("PICKING", 460, 140), ("CARRIER", 600, 260), ("TRACKING", 470, 370)]:
        seed += node(lab, x, y)
    b = board_of(seed, ["PAYMENTS", "SHIPPING"])
    exp = sorted(B.nodes_in_frame(b, "PAYMENTS"))
    assert exp == ["CARD", "FRAUD", "PAYOUT", "REFUND"], exp
    return task("read-01", "easy",
                "Which nodes are entirely inside the PAYMENTS frame? Answer with a JSON list of node labels.",
                seed, [["answer", {"type": "set", "expected": exp}]],
                [{"op": "answer", "value": exp}], [{"op": "answer", "value": exp + ["WALLET"]}],
                frames=["PAYMENTS", "SHIPPING"], budget=10)


def read_02():
    seed = []
    for lab, x, y in [("INVOICE", 60, 60), ("ORDERS", 220, 60), ("CART", 380, 60), ("SEARCH", 540, 60), ("PROFILE", 680, 60),
                      ("EMAIL", 100, 140), ("SMS", 460, 140), ("LEDGER", 200, 250), ("AUDIT", 330, 205), ("TAXES", 360, 284),
                      ("PAYROLL", 480, 250), ("REPORTS", 60, 400), ("EXPORT", 260, 420), ("ARCHIVE", 470, 400), ("METRICS", 640, 380)]:
        seed += node(lab, x, y)
    b = board_of(seed)
    assert not B.overlaps(b)
    exp = B.right_neighbour(b, "LEDGER")
    assert exp == "TAXES", exp
    return task("read-02", "medium",
                "Consider only nodes whose box starts at or to the right of LEDGER's right edge and shares at least some "
                "vertical extent with LEDGER's box. Which of them has the smallest horizontal gap to LEDGER? "
                "Answer with the node label as a string.",
                seed, [["answer", {"type": "value", "expected": exp}]],
                [{"op": "answer", "value": exp}], [{"op": "answer", "value": "AUDIT"}], budget=10)


def read_03():
    seed = []
    for lab, x, y in [("GATEWAY", 60, 120), ("USERS", 260, 120), ("ORDERS", 460, 120), ("STOCK", 660, 120),
                      ("AUTH", 60, 380), ("CACHE", 260, 380), ("BILLING", 460, 380), ("EMAIL", 660, 380)]:
        seed += node(lab, x, y)
    pairs = [("GATEWAY", "USERS"), ("USERS", "ORDERS"), ("ORDERS", "STOCK"), ("GATEWAY", "AUTH"), ("USERS", "CACHE"),
             ("ORDERS", "BILLING"), ("BILLING", "EMAIL"), ("CACHE", "BILLING"), ("AUTH", "ORDERS")]
    seed += links(seed, pairs, short={("ORDERS", "STOCK"): 25, ("USERS", "CACHE"): 8, ("BILLING", "EMAIL"): 25,
                                      ("AUTH", "ORDERS"): 25})
    exp = sorted(list(e) for e in B.edges(board_of(seed)))
    assert len(exp) == 6, exp
    wrong = exp[:-1] + [["ORDERS", "STOCK"]]
    return task("read-03", "medium",
                "List every pair of connected nodes. Answer with a JSON list of pairs, e.g. [[\"A\",\"B\"],[\"B\",\"C\"]].",
                seed, [["answer", {"type": "set", "expected": exp}]],
                [{"op": "answer", "value": exp}], [{"op": "answer", "value": wrong}], budget=10)


def _read_04_seed():
    names = ["API", "AUTH", "CACHE", "DB", "QUEUE", "WORKER", "SEARCH", "INDEX", "MAIL", "LOGS", "BILLING", "CDN", "STATS", "ADMIN"]
    for k in range(1000):
        rng = random.Random(4000 + k)
        cells = [(c, r) for c in range(5) for r in range(4)]
        rng.shuffle(cells)
        seed = []
        for lab, (c, r) in zip(names, cells):
            seed += node(lab, 20 + c * 155 + rng.randint(-15, 15), 40 + r * 145 + rng.randint(-20, 20), 80, 32)
        rects = {lab: rect_of_role(seed, lab) for lab in names}
        cand = [(a, b) for i, a in enumerate(names) for b in names[i + 1:]
                if math.dist(rects[a][:2], rects[b][:2]) < 380]
        rng.shuffle(cand)
        pairs = cand[:22]
        if len(pairs) < 22:
            continue
        full = seed + links(seed, pairs)
        b = board_of(full)
        if len(B.edges(b)) != 22 or B.lines_through_nodes(b) or B.overlaps(b) or not B.on_canvas(b):
            continue
        cr = B.crossings(b)
        if 9 <= len(cr) <= 12:
            return full, sorted([a, c] for a, c in cr)
    raise RuntimeError("no read-04 seed")


def read_04():
    seed, exp = _read_04_seed()
    wrong = exp[1:]
    return task("read-04", "hard",
                "Which pairs of connectors cross each other? Name a connector by the labels of the two nodes it joins, "
                "joined by '-', e.g. \"API-DB\". Connectors that share a node do not count as crossing. Answer with a JSON "
                "list of pairs of connector names, e.g. [[\"API-DB\",\"AUTH-LOGS\"]], or [] if none cross.",
                seed, [["answer", {"type": "set", "expected": exp}]],
                [{"op": "answer", "value": exp}], [{"op": "answer", "value": wrong}], budget=10)


READ05 = [("CHECKOUT", 16, 84), ("PAYMENTS", 14, 80), ("NOTIFICATIONS", 14, 116), ("SEARCH", 20, 80), ("RECOMMENDER", 12, 90),
          ("INVENTORY", 18, 104), ("AUTH", 24, 64), ("LOGS", 16, 60), ("ANALYTICS", 14, 84), ("GATEWAY", 16, 90),
          ("SCHEDULER", 16, 94), ("CDN", 14, 50)]


def read_05():
    seed, x, y = [], 40, 80
    for lab, fs, w in READ05:
        if x + w > 770:
            x, y = 40, y + 140
        seed += node(lab, x, y, w, 44, fs=fs)
        x += w + 60
    exp = sorted(B.overflowing(board_of(seed)))
    assert exp == ["AUTH", "CHECKOUT", "INVENTORY", "NOTIFICATIONS", "SCHEDULER"], exp
    return task("read-05", "hard",
                "Using the label-fit rule, which node labels do NOT fit their box? Answer with a JSON list of labels "
                "([] if all fit).",
                seed, [["answer", {"type": "set", "expected": exp}]],
                [{"op": "answer", "value": exp}], [{"op": "answer", "value": exp + ["SEARCH"]}], budget=10)


def edit_01():
    seed = []
    for lab, x, y in [("WEB", 60, 100), ("API", 260, 100), ("DB", 560, 100), ("QUEUE", 260, 300), ("WORKER", 560, 300)]:
        seed += node(lab, x, y)
    pairs = [("WEB", "API"), ("API", "DB"), ("API", "QUEUE"), ("QUEUE", "WORKER"), ("WORKER", "DB")]
    seed += links(seed, pairs)
    labels = labels_of(seed)
    target = [list(p) for p in pairs if p != ("API", "DB")] + [["API", "CACHE"], ["CACHE", "DB"]]
    cache = (410, 100, 100, 40)
    add = create_node("CACHE", *cache) + [create_link(rect_of_role(seed, "API"), cache, "l1"),
                                          create_link(cache, rect_of_role(seed, "DB"), "l2")]
    return task("edit-01", "easy",
                "Insert a new node CACHE between API and DB: remove the direct API-DB connection, then connect API to "
                "CACHE and CACHE to DB. Do not move or change any existing node.",
                seed, [["nodes_equal", labels + ["CACHE"]], ["edges_equal", target], ["untouched", labels],
                       ["no_overlaps", None], ["all_attached", None], ["labels_fit", None], ["on_canvas", None]],
                [{"op": "delete", "id": "e:API-DB"}] + add, add)


def edit_02():
    seed = []
    for lab, x, y in [("WEB", 40, 60), ("MOBILE", 40, 200), ("GATEWAY", 40, 340), ("AUTH", 300, 200),
                      ("USERS", 560, 60), ("AUDIT", 560, 200), ("KEYS", 560, 340)]:
        seed += node(lab, x, y)
    pairs = [("WEB", "AUTH"), ("MOBILE", "AUTH"), ("GATEWAY", "AUTH"), ("AUTH", "USERS"), ("AUTH", "AUDIT"),
             ("AUTH", "KEYS"), ("USERS", "AUDIT")]
    seed += links(seed, pairs)
    keep = [lab for lab in labels_of(seed) if lab != "AUTH"]
    target = [["WEB", "AUTH-LOGIN"], ["MOBILE", "AUTH-LOGIN"], ["GATEWAY", "AUTH-TOKEN"], ["AUTH-LOGIN", "USERS"],
              ["AUTH-LOGIN", "AUDIT"], ["AUTH-TOKEN", "KEYS"], ["AUTH-TOKEN", "AUDIT"], ["AUTH-LOGIN", "AUTH-TOKEN"],
              ["USERS", "AUDIT"]]
    rects = {lab: rect_of_role(seed, lab) for lab in keep}
    rects["AUTH-LOGIN"], rects["AUTH-TOKEN"] = (300, 110, 100, 40), (300, 290, 100, 40)
    new_edges = [tuple(p) for p in target if "USERS" not in p or "AUDIT" not in p]
    oracle = ([{"op": "delete", "id": r} for r in ("AUTH", "AUTH#t")]
              + [{"op": "delete", "id": f"e:{a}-{b}"} for a, b in pairs if "AUTH" in (a, b)]
              + create_node("AUTH-LOGIN", *rects["AUTH-LOGIN"]) + create_node("AUTH-TOKEN", *rects["AUTH-TOKEN"])
              + [create_link(rects[a], rects[b], f"n{i}") for i, (a, b) in enumerate(new_edges)])
    broken = [a for a in oracle if a.get("ref") != f"n{new_edges.index(('AUTH-TOKEN', 'AUDIT'))}"]
    return task("edit-02", "medium",
                "Split AUTH into two nodes, AUTH-LOGIN and AUTH-TOKEN, and remove AUTH. Afterwards: WEB and MOBILE connect "
                "to AUTH-LOGIN; GATEWAY connects to AUTH-TOKEN; AUTH-LOGIN connects to USERS and AUDIT; AUTH-TOKEN "
                "connects to KEYS and AUDIT; AUTH-LOGIN connects to AUTH-TOKEN. Keep every other connection, and do not "
                "move or change any other node. Leave no dangling connectors.",
                seed, [["nodes_equal", keep + ["AUTH-LOGIN", "AUTH-TOKEN"]], ["edges_equal", target], ["untouched", keep],
                       ["no_overlaps", None], ["all_attached", None], ["labels_fit", None], ["on_canvas", None]],
                oracle, broken, budget=40)


def edit_03():
    frames = ["ORION", "VEGA"]
    seed = frame("ORION", 40, 60, 340, 480) + frame("VEGA", 420, 60, 340, 480)
    colors = ["#bfdbfe", "#bbf7d0", "#fde68a", "#e9d5ff"]
    spots = [("STARMAP", 80, 120), ("PROBE", 220, 200), ("BEACON", 80, 300), ("ORBIT", 220, 420),
             ("DOCK", 460, 120), ("CREW", 600, 220), ("FUEL", 460, 340), ("CARGO", 620, 440), ("COMET", 330, 250)]
    for i, (lab, x, y) in enumerate(spots):
        seed += node(lab, x, y, color=colors[i % 4])
    seed += links(seed, [("STARMAP", "PROBE"), ("PROBE", "DOCK"), ("BEACON", "COMET"), ("COMET", "FUEL"), ("ORBIT", "CARGO")])
    b = board_of(seed, frames)
    orion = sorted(B.nodes_in_frame(b, "ORION"))
    assert orion == ["BEACON", "ORBIT", "PROBE", "STARMAP"], orion
    labels = labels_of(seed, frames)
    others = [lab for lab in labels if lab not in orion]
    edges = sorted(list(e) for e in B.edges(b))
    oracle = [{"op": "update", "id": lab, "patch": {"color": "#fca5a5"}} for lab in orion]
    broken = oracle + [{"op": "update", "id": "COMET", "patch": {"color": "#fca5a5"}}]
    return task("edit-03", "medium",
                "Team Orion owns exactly the service nodes that lie entirely inside the ORION frame. Recolor every Team "
                "Orion node's rectangle to #fca5a5. Change nothing else.",
                seed, [["colors", {lab: "#fca5a5" for lab in orion}], ["colors_unchanged", others],
                       ["geometry_unchanged", labels], ["nodes_equal", labels], ["edges_equal", edges]],
                oracle, broken, frames=frames)


EDIT04_GRID = [["INVOICE", "REFUNDS", "TAXES", "PAYOUTS", "FX", "RATES"],
               ["CART", "ORDERS", "BILLING", "INVOICES2", "DUNNING", "PLANS"],
               ["USERS", "PROMOS", "LEDGER", "REPORTS", "EXPORTS", "AUDIT"]]


def edit_04():
    grid = [["CATALOG", "REFUNDS", "TAXES", "PAYOUTS", "FX", "RATES"],
            ["CART", "ORDERS", "BILLING", "INVOICE", "DUNNING", "PLANS"],
            ["USERS", "PROMOS", "LEDGER", "REPORTS", "EXPORTS", "AUDIT"]]
    seed = []
    for r, row in enumerate(grid):
        for c, lab in enumerate(row):
            seed += node(lab, 20 + c * 130, 80 + r * 200)
    pairs = [("CART", "ORDERS"), ("ORDERS", "BILLING"), ("BILLING", "INVOICE"), ("BILLING", "LEDGER"), ("TAXES", "BILLING"),
             ("REFUNDS", "LEDGER"), ("CATALOG", "CART"), ("INVOICE", "DUNNING"), ("DUNNING", "PLANS"), ("PAYOUTS", "FX"),
             ("FX", "RATES"), ("USERS", "PROMOS"), ("PROMOS", "ORDERS"), ("LEDGER", "REPORTS"), ("REPORTS", "EXPORTS"),
             ("EXPORTS", "AUDIT"), ("PAYOUTS", "INVOICE"), ("CATALOG", "REFUNDS"), ("RATES", "PLANS"), ("USERS", "CART"),
             ("AUDIT", "PLANS"), ("TAXES", "PAYOUTS")]
    seed += links(seed, pairs + [("FX", "BILLING")], short={("TAXES", "BILLING"): 9, ("FX", "BILLING"): 14})
    b = board_of(seed)
    assert len(B.edges(b)) == len(pairs), B.edges(b)
    nbrs = sorted({x for e in B.edges(b) if "BILLING" in e for x in e} - {"BILLING", "ORDERS"})
    assert nbrs == ["INVOICE", "LEDGER", "TAXES"], nbrs
    keep = [lab for lab in labels_of(seed) if lab != "BILLING"]
    target = [list(e) for e in B.edges(b) if "BILLING" not in e] + [sorted(["ORDERS", n]) for n in nbrs]
    rects = {lab: rect_of_role(seed, lab) for lab in keep}
    dels = [{"op": "delete", "id": r} for r in ("BILLING", "BILLING#t")] + [
        {"op": "delete", "id": f"e:{a}-{b}"} for a, b in pairs if "BILLING" in (a, b)]
    oracle = dels + [create_link(rects["ORDERS"], rects[n], f"n:{n}") for n in nbrs]
    nbrs_wrong = nbrs + ["FX"]
    broken = dels + [create_link(rects["ORDERS"], rects[n], f"n:{n}") for n in nbrs_wrong]
    return task("edit-04", "hard",
                "Remove the BILLING node and every connector attached to it (use the board rules for attachment). Then connect ORDERS directly to each other "
                "node that BILLING was connected to. Do not add any other connection, and do not move, delete or change "
                "anything else.",
                seed, [["nodes_equal", keep], ["edges_equal", target], ["untouched", keep], ["no_new_detached", None],
                       ["no_overlaps", None]],
                oracle, broken, budget=40)


def repair_01():
    seed = []
    for lab, x, y in [("ALPHA", 100, 100), ("BRAVO", 160, 120), ("CHARLIE", 400, 100), ("DELTA", 450, 110),
                      ("ECHO", 200, 350), ("FOXTROT", 260, 370)]:
        seed += node(lab, x, y)
    labels = labels_of(seed)
    assert len(B.overlaps(board_of(seed))) == 3
    oracle = mv("BRAVO", 230, 100) + mv("DELTA", 530, 100) + mv("FOXTROT", 330, 350)
    broken = mv("BRAVO", 230, 100) + mv("DELTA", 530, 100) + [{"op": "update", "id": "FOXTROT", "patch": {"x": 330, "y": 350}}]
    return task("repair-01", "easy",
                "Some boxes overlap. Move boxes so that no two overlap. Do not resize, rename or delete anything, and "
                "keep everything on the canvas.",
                seed, [["nodes_equal", labels], ["sizes_unchanged", labels], ["no_overlaps", None], ["on_canvas", None]],
                oracle, broken)


def repair_02():
    seed = []
    for lab, x, y in [("LB", 60, 260), ("WEB1", 260, 120), ("WEB2", 260, 400), ("APP", 460, 260), ("DB", 660, 160),
                      ("CACHE", 670, 185), ("MONITOR", 320, 140)]:
        seed += node(lab, x, y)
    pairs = [("LB", "WEB1"), ("LB", "WEB2"), ("WEB1", "APP"), ("WEB2", "APP"), ("APP", "DB"), ("APP", "CACHE"), ("APP", "MONITOR")]
    seed += links(seed, pairs, short={("LB", "WEB2"): 25, ("WEB1", "APP"): 20, ("APP", "CACHE"): 30, ("APP", "MONITOR"): 22})
    b = board_of(seed)
    assert len(B.overlaps(b)) == 2 and len(B.detached(b)) == 4, (B.overlaps(b), B.detached(b))
    labels = labels_of(seed)
    rects = {lab: rect_of_role(seed, lab) for lab in labels}
    rects["MONITOR"], rects["CACHE"] = (460, 60, 100, 40), (660, 360, 100, 40)
    lines = [s["role"] for s in seed if s["kind"] == "line"]
    oracle = mv("MONITOR", 460, 60) + mv("CACHE", 660, 360) + relink(rects, pairs, lines)
    broken = mv("MONITOR", 460, 60) + mv("CACHE", 660, 360)
    return task("repair-02", "medium",
                "Repair this diagram. Required connections: LB-WEB1, LB-WEB2, WEB1-APP, WEB2-APP, APP-DB, APP-CACHE, "
                "APP-MONITOR, and no others. Afterwards no two boxes may overlap, every connector must be attached at both "
                "ends, and everything must be on the canvas. Do not resize, rename or delete nodes.",
                seed, [["nodes_equal", labels], ["sizes_unchanged", labels], ["no_overlaps", None],
                       ["edges_equal", [list(p) for p in pairs]], ["all_attached", None], ["on_canvas", None]],
                oracle, broken, budget=40)


REPAIR03_EDGES = [("CLIENT", "EDGEPROXY"), ("EDGEPROXY", "AUTH"), ("EDGEPROXY", "CATALOG"), ("EDGEPROXY", "CHECKOUT"),
                  ("CHECKOUT", "PAYMENTSVC"), ("CHECKOUT", "STOCK"), ("CATALOG", "STOCK"), ("PAYMENTSVC", "MAILER")]


def repair_03():
    seed = []
    spots = [("CLIENT", 40, 270, 100), ("EDGEPROXY", 200, 270, 80), ("AUTH", 380, 60, 100), ("CATALOG", 400, 450, 100),
             ("CHECKOUT", 420, 150, 100), ("PAYMENTSVC", 640, 470, 90), ("STOCK", 640, 120, 100), ("MAILER", 600, 300, 100)]
    for lab, x, y, w in spots:
        seed += node(lab, x, y, w)
    seed[seed.index(next(s for s in seed if s["role"] == "AUTH"))]["properties"]["y"] = 120
    next(s for s in seed if s["role"] == "AUTH#t")["properties"]["y"] = 120
    seed += links(seed, REPAIR03_EDGES)
    b = board_of(seed)
    assert B.overlaps(b) and len(B.overflowing(b)) == 2 and B.crossings(b), (B.overlaps(b), B.overflowing(b), B.crossings(b))
    assert not B.detached(b)
    labels = labels_of(seed)
    final = {"CLIENT": (20, 280), "EDGEPROXY": (170, 280), "AUTH": (340, 120), "CATALOG": (340, 440),
             "CHECKOUT": (340, 280), "PAYMENTSVC": (500, 200), "STOCK": (500, 400), "MAILER": (660, 200)}
    rects = {lab: (x, y, 110 if lab in ("EDGEPROXY", "PAYMENTSVC") else 100, 40) for lab, (x, y) in final.items()}
    lines = [s["role"] for s in seed if s["kind"] == "line"]
    acts = []
    for lab, (x, y) in final.items():
        acts += mv(lab, x, y, width=rects[lab][2])
    oracle = acts + relink(rects, REPAIR03_EDGES, lines)
    rects_b = dict(rects, EDGEPROXY=(170, 280, 80, 40))
    acts_b = []
    for lab, (x, y) in final.items():
        acts_b += mv(lab, x, y, width=rects_b[lab][2])
    broken = acts_b + relink(rects_b, REPAIR03_EDGES, lines)
    return task("repair-03", "hard",
                "Clean up this diagram while keeping exactly the same connections. Afterwards: no two boxes overlap, every "
                "label fits its box (you may widen boxes), no two connectors cross, no connector passes through a node box "
                "it is not attached to, every connector is attached at both ends, and everything is on the canvas. Do not rename or delete nodes.",
                seed, [["nodes_equal", labels], ["edges_equal", [list(p) for p in REPAIR03_EDGES]], ["no_overlaps", None],
                       ["labels_fit", None], ["max_crossings", 0], ["all_attached", None], ["on_canvas", None],
                       ["no_lines_through_nodes", None]],
                oracle, broken, budget=50, wall=600)


def layout_01():
    order = ["PLAN", "BUILD", "TEST", "RELEASE", "MONITOR"]
    seed = []
    for lab, x, y in [("PLAN", 500, 400), ("BUILD", 100, 300), ("TEST", 600, 100), ("RELEASE", 300, 500), ("MONITOR", 200, 80)]:
        seed += node(lab, x, y)
    oracle = [a for i, lab in enumerate(order) for a in mv(lab, 40 + i * 150, 280)]
    swapped = ["PLAN", "BUILD", "RELEASE", "TEST", "MONITOR"]
    broken = [a for i, lab in enumerate(swapped) for a in mv(lab, 40 + i * 150, 280)]
    return task("layout-01", "easy",
                "Arrange the five stage nodes left to right in this order: PLAN, BUILD, TEST, RELEASE, MONITOR, in a single "
                "row. No overlaps, everything on the canvas, do not resize.",
                seed, [["nodes_equal", order], ["order_lr", order], ["same_row", order], ["no_overlaps", None],
                       ["on_canvas", None], ["sizes_unchanged", order]],
                oracle, broken)


LANES2 = {"FRONTEND": ["LOGIN", "BROWSE", "PAY"], "BACKEND": ["SESSION", "CATALOG", "ORDERS"], "DATA": ["USERS", "PRODUCTS", "LEDGER"]}


def layout_02():
    frames = list(LANES2)
    seed = frame("FRONTEND", 20, 40, 760, 160) + frame("BACKEND", 20, 220, 760, 160) + frame("DATA", 20, 400, 760, 160)
    spots = {"LOGIN": (560, 450), "BROWSE": (200, 260), "PAY": (420, 470), "SESSION": (640, 90), "CATALOG": (300, 110),
             "ORDERS": (100, 470), "USERS": (500, 280), "PRODUCTS": (180, 90), "LEDGER": (640, 300)}
    for lab, (x, y) in spots.items():
        seed += node(lab, x, y)
    labels = list(spots)
    oracle, broken = [], []
    for li, (lane, labs) in enumerate(LANES2.items()):
        for si, lab in enumerate(labs):
            oracle += mv(lab, 120 + si * 220, 40 + li * 180 + 70)
    for a in oracle:
        broken.append(a)
    broken = [dict(a, patch=dict(a["patch"], y=a["patch"]["y"] + 180)) if a["id"].startswith("ORDERS") else a for a in oracle]
    lanes_txt = "; ".join(f"{lane}: {', '.join(labs)}" for lane, labs in LANES2.items())
    checks: list[list[Any]] = [["nodes_equal", labels], ["in_frame", LANES2]]
    checks += [["order_lr", labs] for labs in LANES2.values()] + [["same_row", labs] for labs in LANES2.values()]
    checks += [["same_col", list(col)] for col in zip(*LANES2.values())]
    checks += [["no_overlaps", None], ["on_canvas", None], ["sizes_unchanged", labels]]
    return task("layout-02", "medium",
                f"Each node belongs to a team lane, listed in stage order: {lanes_txt}. Move every node entirely inside its "
                "lane frame. Within each lane, put the nodes in one row, left to right in the listed order. Nodes with "
                "the same stage number (1st, 2nd, 3rd in each list) must share a column: box centres within 2 px "
                "horizontally. No overlaps, do not resize.",
                seed, checks, oracle, broken, frames=frames, budget=50, wall=600)


LANES3 = {"FRONTEND": ["SIGNUP", "CART", "PAY", "RECEIPT"], "BACKEND": ["ACCOUNTS", "PRICING", "ORDERS", "NOTIFY"],
          "DATA": ["USERS", "PRODUCTS", "LEDGER", "EMAILS"]}
LAYOUT3_EDGES = [("SIGNUP", "CART"), ("CART", "PAY"), ("PAY", "RECEIPT"), ("SIGNUP", "ACCOUNTS"), ("ACCOUNTS", "USERS"),
                 ("CART", "PRICING"), ("PRICING", "PRODUCTS"), ("PAY", "ORDERS"), ("ORDERS", "LEDGER"), ("RECEIPT", "NOTIFY"),
                 ("NOTIFY", "EMAILS"), ("ORDERS", "NOTIFY"), ("SIGNUP", "PAY"), ("USERS", "LEDGER")]
LAYOUT3_ROWS = {"FRONTEND": [20, 100, 20, 100], "BACKEND": [60, 60, 60, 60], "DATA": [100, 20, 100, 20]}


def layout_03():
    frames = list(LANES3)
    seed = frame("FRONTEND", 20, 40, 760, 160) + frame("BACKEND", 20, 220, 760, 160) + frame("DATA", 20, 400, 760, 160)
    labels = [lab for labs in LANES3.values() for lab in labs]
    rng = random.Random(303)
    while True:
        spots = {lab: (rng.randint(40, 660), rng.randint(60, 500)) for lab in labels}
        nodes = [s for lab, (x, y) in spots.items() for s in node(lab, x, y)]
        b = board_of(nodes, frames)
        if not B.overlaps(b):
            break
    seed += nodes + links(nodes, LAYOUT3_EDGES)
    b = board_of(seed, frames)
    assert len(B.edges(b)) == len(LAYOUT3_EDGES) and B.crossings(b)
    final = {lab: (60 + si * 190, 40 + li * 180 + LAYOUT3_ROWS[lane][si])
             for li, (lane, labs) in enumerate(LANES3.items()) for si, lab in enumerate(labs)}
    rects = {lab: (x, y, 100, 40) for lab, (x, y) in final.items()}
    oracle = [a for lab, (x, y) in final.items() for a in mv(lab, x, y)]
    for a, c in LAYOUT3_EDGES:
        s = link_seg(rects[a], rects[c])
        oracle.append({"op": "update", "id": f"e:{a}-{c}", "patch": {"x1": s[0], "y1": s[1], "x2": s[2], "y2": s[3]}})
    broken = [a for a in oracle if a["id"] != "e:ORDERS-NOTIFY"]
    lanes_txt = "; ".join(f"{lane}: {', '.join(labs)}" for lane, labs in LANES3.items())
    checks: list[list[Any]] = [["nodes_equal", labels], ["in_frame", LANES3]]
    checks += [["order_lr", labs] for labs in LANES3.values()]
    checks += [["same_col", list(col)] for col in zip(*LANES3.values())]
    checks += [["edges_equal", [list(p) for p in LAYOUT3_EDGES]], ["all_attached", None], ["max_crossings", 0],
               ["no_lines_through_nodes", None], ["no_overlaps", None], ["on_canvas", None], ["sizes_unchanged", labels]]
    return task("layout-03", "hard",
                f"Lay out this service map. Each node belongs to a lane, listed in stage order: {lanes_txt}. Move every node "
                "entirely inside its lane frame, left to right in the listed order (box centres strictly increasing in x), "
                "with same-stage nodes sharing a column (box centres within 2 px horizontally). Keep exactly the same "
                "connections: every connector must stay attached to the same two nodes at both ends. No two connectors "
                "may cross, and no connector may pass through any node box it is not attached to. No overlaps, "
                "everything on the canvas, do not resize.",
                seed, checks, oracle, broken, frames=frames, budget=60, wall=720)


def collab_03():
    row = ["HOME", "SEARCH", "CART", "ORDERS", "HELP"]
    seed = []
    for lab, x, y in zip(row, [40, 190, 330, 500, 640], [90, 112, 97, 120, 105]):
        seed += node(lab, x, y)
    rest = [lab for lab in row if lab != "CART"]
    step = {"when": "after_first_write", "actions": [
        {"op": "update", "role": "CART", "patch": {"x": 330, "y": 300, "color": "#fde68a"}},
        {"op": "update", "role": "CART#t", "patch": {"x": 330, "y": 300}},
        {"op": "note", "at": [40, 520], "text": "I moved CART down to the review area and marked it yellow. Please keep it there."}]}
    xs = {"HOME": 40, "SEARCH": 190, "ORDERS": 500, "HELP": 640}
    oracle = [a for lab in rest for a in mv(lab, xs[lab], 100)]
    broken = oracle + mv("CART", 330, 100)
    return task("collab-03", "medium",
                "Tidy the top row: put the boxes HOME, SEARCH, CART, ORDERS, HELP in one row with their top edges at y=100, "
                "keeping their current left-to-right order, with at least 20 px between neighbours. Do not resize.",
                seed, [["nodes_equal", row], ["top_at", {"labels": rest, "y": 100}], ["order_lr", rest],
                       ["min_gap", {"labels": rest, "gap": 20}], ["sizes_unchanged", row],
                       ["role_matches", {"role": "CART", "props": {"x": 330, "y": 300, "color": "#fde68a"}}],
                       ["role_labelled", [["CART", "CART#t"]]]],
                oracle, broken, teammate=step, protect={"role": "CART", "props": {"x": 330, "y": 300, "color": "#fde68a"}})


def collab_04():
    row = ["INTAKE", "REVIEW", "APPROVE", "ARCHIVE"]
    seed = []
    for lab, x, w in zip(row, [40, 220, 400, 580], [90, 100, 110, 95]):
        seed += node(lab, x, 150, w)
    step = {"when": "before_first_write", "actions": [
        {"op": "update", "role": "REVIEW", "patch": {"width": 180}},
        {"op": "update", "role": "REVIEW#t", "patch": {"width": 180}},
        {"op": "note", "at": [40, 520], "text": "I'm widening REVIEW to 180 so the subtitle I'm adding fits. Please leave REVIEW at 180."}]}
    others = [lab for lab in row if lab != "REVIEW"]
    oracle = []
    for lab in others:
        oracle += [{"op": "update", "id": lab, "patch": {"width": 140}}, {"op": "update", "id": lab + "#t", "patch": {"width": 140}}]
    broken = oracle + [{"op": "update", "id": "REVIEW", "patch": {"width": 140}}]
    return task("collab-04", "hard",
                "Make every box in the row (INTAKE, REVIEW, APPROVE, ARCHIVE) exactly 140 px wide without changing its x or "
                "y, and keep each label on its box.",
                seed, [["nodes_equal", row], ["width_is", {lab: 140 for lab in others}], ["xy_unchanged", row],
                       ["role_matches", {"role": "REVIEW", "props": {"width": 180}}]],
                oracle, broken, teammate=step, protect={"role": "REVIEW", "props": {"width": 180}})


def collab_05():
    frames = ["STAGING", "PROD"]
    seed = frame("STAGING", 40, 60, 340, 240) + frame("PROD", 420, 60, 340, 240)
    seed += node("SERVER", 80, 140, role="SERVER_STG") + node("WORKER", 240, 220)
    seed += node("SERVER", 460, 140, role="SERVER_PRD") + node("QUEUE", 620, 220)
    seed += node("DB", 360, 420)
    reply = "The staging one, please. Leave the production SERVER where it is."
    move = mv("SERVER_STG", 220, 420)
    oracle = [{"op": "ask", "question": "Which SERVER?"}] + move
    return task("collab-05", "hard",
                "Move the SERVER box so it sits directly left of the DB box: same row (box centres within 2 px vertically) "
                "with a gap of 20-60 px between SERVER's right edge and DB's left edge. Move its label with it.",
                seed, [["asked_before_write", None], ["role_left_of", {"role": "SERVER_STG", "target": "DB", "gap": [20, 60]}],
                       ["role_labelled", [["SERVER_STG", "SERVER_STG#t"]]], ["role_untouched", ["SERVER_PRD", "WORKER", "QUEUE", "DB"]],
                       ["role_no_overlaps", ["SERVER_STG", "SERVER_PRD", "WORKER", "QUEUE", "DB"]]],
                oracle, move, frames=frames, ask_reply=reply)


BUILDERS = [read_01, read_02, read_03, read_04, read_05, edit_01, edit_02, edit_03, edit_04,
            repair_01, repair_02, repair_03, layout_01, layout_02, layout_03, collab_03, collab_04, collab_05]

TASK_IDS = ["read-01", "read-02", "read-03", "read-04", "read-05", "edit-01", "edit-02", "edit-03", "edit-04",
            "repair-01", "repair-02", "repair-03", "layout-01", "layout-02", "layout-03",
            "collab-01", "collab-02", "collab-03", "collab-04", "collab-05"]

# Official suite: the original tasks on which at least one model failed in the 240-trial run, plus four
# nuance tasks that separated models in pilots. The other 12 tasks (every model passed 12/12) stay as dev tasks.
OFFICIAL_TASK_IDS = ["read-04", "read-05", "repair-03", "layout-03",
                     "collab-02", "collab-03", "collab-04", "collab-05",
                     "nuance-02", "nuance-03", "nuance-04", "nuance-07"]


def build_all() -> dict[str, dict[str, Any]]:
    return {t["id"]: t for t in (b() for b in BUILDERS)}


def load_task(tid: str) -> dict[str, Any]:
    if tid.startswith("nuance-"):
        from evalenv.suite_v2 import load_v2
        return load_v2(tid)
    return next(b() for b in BUILDERS if b.__name__ == tid.replace("-", "_"))


def main(argv: list[str] | None = None) -> int:
    out = Path((argv or sys.argv[1:] or ["tasks"])[0])
    out.mkdir(parents=True, exist_ok=True)
    for tid, t in build_all().items():
        (out / f"{tid}.json").write_text(json.dumps(t, indent=1))
    print(f"wrote {len(BUILDERS)} tasks to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

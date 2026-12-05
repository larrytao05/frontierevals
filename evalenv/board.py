"""Deterministic whiteboard semantics shared by the task generator and the suite grader.

A *node* is a rectangle with a text label whose centre lies inside it (a text belongs to the
smallest such rectangle). Rectangles whose label is a declared frame name are *frames*.
A *connector* is a line; each endpoint attaches to the nearest node whose border is within
RULES["attach_tol"] px. The board graph is the set of node-label pairs joined by connectors.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from evalenv.geometry import Rect, Segment, dist_to_rect_edge, rect_of, segment_intersects_rect, segment_of

RULES: dict[str, float] = {
    "canvas_w": 800,
    "canvas_h": 600,
    "attach_tol": 10,      # px from a node's border for a connector endpoint to attach
    "overlap_pad": 2,      # boxes overlap if they share more than this many px in both directions
    "align_tol": 2,        # px for "same row/column" checks
    "untouched_tol": 1,    # px for "left where it was"
    "char_w": 0.6,         # text width = char_w * font_size * characters
    "text_pad": 4,         # plus this padding on each side
}

RULES_TEXT = (
    "Board rules (the grader uses exactly these): "
    "A node is a rectangle with a text label centred on it; the label names the node. "
    "Frames/lanes are large labelled rectangles that contain nodes. "
    "A connector is a line; an end is attached to a node if it is within 10 px of that node's border. "
    "Two nodes are connected if a connector has one end attached to each. "
    "Two boxes overlap if they share more than 2 px both horizontally and vertically. "
    "A label fits its box if 0.6 * font_size * number_of_characters + 8 <= box width. "
    "Same row means box centres within 2 px vertically. A connector passes through a box if its segment intersects the box. The canvas is 800 x 600."
)


def text_width(text: str, font_size: float) -> float:
    return RULES["char_w"] * font_size * len(text) + 2 * RULES["text_pad"]


@dataclass
class Node:
    label: str
    rect_id: str
    text_id: str | None
    rect: Rect
    color: Any
    font_size: float = 16


@dataclass
class Board:
    nodes: dict[str, Node] = field(default_factory=dict)
    frames: dict[str, Node] = field(default_factory=dict)
    lines: list[tuple[str, Segment]] = field(default_factory=list)
    duplicate_labels: list[str] = field(default_factory=list)
    shapes: list[dict[str, Any]] = field(default_factory=list)


def _center(r: Rect) -> tuple[float, float]:
    return r[0] + r[2] / 2, r[1] + r[3] / 2


def _contains_pt(r: Rect, p: tuple[float, float]) -> bool:
    return r[0] <= p[0] <= r[0] + r[2] and r[1] <= p[1] <= r[1] + r[3]


def parse(shapes: Iterable[dict[str, Any]], frames: Iterable[str] = ()) -> Board:
    shapes = [s for s in shapes if not s.get("deleted")]
    frame_set = set(frames)
    rects = [s for s in shapes if s["kind"] == "rectangle"]
    texts = [s for s in shapes if s["kind"] == "text"]
    owner: dict[str, dict[str, Any]] = {}
    for t in texts:
        c = _center(rect_of(t["properties"]))
        hits = [r for r in rects if _contains_pt(rect_of(r["properties"]), c)]
        # A frame title is matched to its frame even though nodes may sit inside the frame.
        if not hits:
            continue
        tp = t["properties"]
        if tp.get("text") in frame_set:
            # A frame title sits at its frame's top-left corner, possibly inside other frames.
            r = min(hits, key=lambda r: abs(r["properties"]["x"] - tp["x"]) + abs(r["properties"]["y"] - tp["y"]))
        else:
            free = [r for r in hits if r["id"] not in owner] or hits
            r = min(free, key=lambda r: (r["properties"]["width"] * r["properties"]["height"],
                                         abs(_center(rect_of(r["properties"]))[0] - c[0])
                                         + abs(_center(rect_of(r["properties"]))[1] - c[1])))
        if r["id"] not in owner:
            owner[r["id"]] = t
    b = Board(shapes=shapes)
    for r in rects:
        t = owner.get(r["id"])
        if t is None:
            continue
        label = str(t["properties"].get("text", "")).strip()
        node = Node(label, r["id"], t["id"], rect_of(r["properties"]), r["properties"].get("color"),
                    float(t["properties"].get("font_size", 16)))
        target = b.frames if label in frame_set else b.nodes
        if label in target:
            b.duplicate_labels.append(label)
            continue
        target[label] = node
    b.lines = [(s["id"], segment_of(s["properties"])) for s in shapes if s["kind"] == "line"]
    return b


def attach(b: Board, x: float, y: float) -> str | None:
    best, best_d = None, RULES["attach_tol"]
    for label, n in b.nodes.items():
        d = dist_to_rect_edge(x, y, n.rect)
        if d <= best_d:
            best, best_d = label, d
    return best


def connectors(b: Board) -> list[dict[str, Any]]:
    out = []
    for sid, seg in b.lines:
        a, c = attach(b, seg[0], seg[1]), attach(b, seg[2], seg[3])
        out.append({"id": sid, "seg": seg, "a": a, "b": c, "attached": a is not None and c is not None and a != c})
    return out


def edges(b: Board) -> set[tuple[str, str]]:
    return {tuple(sorted((c["a"], c["b"]))) for c in connectors(b) if c["attached"]}  # type: ignore[misc]


def detached(b: Board) -> list[str]:
    return [c["id"] for c in connectors(b) if not c["attached"]]


def rects_overlap(r1: Rect, r2: Rect, pad: float | None = None) -> bool:
    pad = RULES["overlap_pad"] if pad is None else pad
    ix = min(r1[0] + r1[2], r2[0] + r2[2]) - max(r1[0], r2[0])
    iy = min(r1[1] + r1[3], r2[1] + r2[3]) - max(r1[1], r2[1])
    return ix > pad and iy > pad


def overlaps(b: Board) -> set[tuple[str, str]]:
    labels = sorted(b.nodes)
    return {(p, q) for i, p in enumerate(labels) for q in labels[i + 1:]
            if rects_overlap(b.nodes[p].rect, b.nodes[q].rect)}


def overflowing(b: Board) -> set[str]:
    return {lab for lab, n in b.nodes.items() if text_width(lab, n.font_size) > n.rect[2] + 1e-6}


def _orient(ax: float, ay: float, bx: float, by: float, cx: float, cy: float) -> float:
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def segments_cross(s: Segment, t: Segment) -> bool:
    """Proper crossing: the segments intersect at a single interior point."""
    d1 = _orient(t[0], t[1], t[2], t[3], s[0], s[1])
    d2 = _orient(t[0], t[1], t[2], t[3], s[2], s[3])
    d3 = _orient(s[0], s[1], s[2], s[3], t[0], t[1])
    d4 = _orient(s[0], s[1], s[2], s[3], t[2], t[3])
    return d1 * d2 < 0 and d3 * d4 < 0


def crossings(b: Board, names: bool = True) -> set[tuple[str, str]]:
    """Pairs of connectors that cross, excluding pairs that share an attached node."""
    cs = connectors(b)
    out = set()
    for i, c in enumerate(cs):
        for d in cs[i + 1:]:
            if {c["a"], c["b"]} & {d["a"], d["b"]} - {None}:
                continue
            if segments_cross(c["seg"], d["seg"]):
                key = (_edge_name(c), _edge_name(d)) if names else (c["id"], d["id"])
                out.add(tuple(sorted(key)))  # type: ignore[arg-type]
    return out


def _edge_name(c: dict[str, Any]) -> str:
    return "-".join(sorted((str(c["a"]), str(c["b"]))))


def lines_through_nodes(b: Board) -> set[str]:
    """Connectors whose segment passes through a node box other than the two it attaches to."""
    out = set()
    for c in connectors(b):
        for lab, n in b.nodes.items():
            if lab not in (c["a"], c["b"]) and segment_intersects_rect(c["seg"], n.rect):
                out.add(c["id"])
    return out


def inside(inner: Rect, outer: Rect, tol: float = 0) -> bool:
    return (inner[0] >= outer[0] - tol and inner[1] >= outer[1] - tol
            and inner[0] + inner[2] <= outer[0] + outer[2] + tol
            and inner[1] + inner[3] <= outer[1] + outer[3] + tol)


def nodes_in_frame(b: Board, frame: str) -> set[str]:
    f = b.frames[frame].rect
    return {lab for lab, n in b.nodes.items() if inside(n.rect, f)}


def right_neighbour(b: Board, label: str) -> str | None:
    """Nearest node to the right whose vertical span overlaps `label`'s."""
    r = b.nodes[label].rect
    best, best_gap = None, float("inf")
    for lab, n in b.nodes.items():
        if lab == label:
            continue
        q = n.rect
        if q[0] >= r[0] + r[2] and min(r[1] + r[3], q[1] + q[3]) - max(r[1], q[1]) > 0:
            gap = q[0] - (r[0] + r[2])
            if gap < best_gap:
                best, best_gap = lab, gap
    return best


def on_canvas(b: Board) -> bool:
    W, H = RULES["canvas_w"], RULES["canvas_h"]
    for n in list(b.nodes.values()) + list(b.frames.values()):
        x, y, w, h = n.rect
        if x < 0 or y < 0 or x + w > W or y + h > H:
            return False
    for _, s in b.lines:
        if min(s[0], s[2]) < 0 or min(s[1], s[3]) < 0 or max(s[0], s[2]) > W or max(s[1], s[3]) > H:
            return False
    return True


def same_rect(r1: Rect, r2: Rect, tol: float | None = None) -> bool:
    tol = RULES["untouched_tol"] if tol is None else tol
    return all(abs(a - c) <= tol for a, c in zip(r1, r2))


def same_row(b: Board, labels: Iterable[str]) -> bool:
    ys = [_center(b.nodes[lab].rect)[1] for lab in labels]
    return max(ys) - min(ys) <= RULES["align_tol"]


def left_to_right(b: Board, labels: list[str]) -> bool:
    rs = [b.nodes[lab].rect for lab in labels]
    return all(rs[i][0] + rs[i][2] <= rs[i + 1][0] + RULES["overlap_pad"] for i in range(len(rs) - 1))

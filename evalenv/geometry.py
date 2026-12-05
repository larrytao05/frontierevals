"""Pure geometry helpers shared by the scripted teammate and the grader."""

from __future__ import annotations

import math
from typing import Iterable, Mapping

Rect = tuple[float, float, float, float]  # x, y, width, height
Segment = tuple[float, float, float, float]  # x1, y1, x2, y2


def rect_of(properties: Mapping[str, object]) -> Rect:
    return (
        float(properties["x"]),
        float(properties["y"]),
        float(properties["width"]),
        float(properties["height"]),
    )


def segment_of(properties: Mapping[str, object]) -> Segment:
    return (
        float(properties["x1"]),
        float(properties["y1"]),
        float(properties["x2"]),
        float(properties["y2"]),
    )


def dist_to_rect_edge(px: float, py: float, rect: Rect) -> float:
    """Distance from a point to the boundary of an axis-aligned rectangle."""
    x, y, w, h = rect
    x0, y0, x1, y1 = x, y, x + w, y + h
    if x0 <= px <= x1 and y0 <= py <= y1:
        return min(px - x0, x1 - px, py - y0, y1 - py)
    dx = max(x0 - px, 0.0, px - x1)
    dy = max(y0 - py, 0.0, py - y1)
    return math.hypot(dx, dy)


def seg_length(seg: Segment) -> float:
    return math.hypot(seg[2] - seg[0], seg[3] - seg[1])


def endpoint_near_any(seg: Segment, rects: Iterable[Rect], tol: float) -> bool:
    rects = list(rects)
    for px, py in ((seg[0], seg[1]), (seg[2], seg[3])):
        if any(dist_to_rect_edge(px, py, r) <= tol for r in rects):
            return True
    return False


def same_segment(a: Segment, b: Segment, tol: float) -> bool:
    def close(p, q):
        return math.hypot(p[0] - q[0], p[1] - q[1]) <= tol

    a1, a2 = (a[0], a[1]), (a[2], a[3])
    b1, b2 = (b[0], b[1]), (b[2], b[3])
    return (close(a1, b1) and close(a2, b2)) or (close(a1, b2) and close(a2, b1))


def segment_intersects_rect(seg: Segment, rect: Rect) -> bool:
    """True if any part of the segment lies inside or on the rectangle (Liang-Barsky clipping)."""
    x, y, w, h = rect
    x1, y1, x2, y2 = seg
    dx, dy = x2 - x1, y2 - y1
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x1 - x), (dx, x + w - x1), (-dy, y1 - y), (dy, y + h - y1)):
        if p == 0:
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True

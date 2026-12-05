"""Board-suite validation: every task's oracle passes, its broken solution and doing nothing fail."""

import pytest

from evalenv import board as B
from evalenv.suite import TASK_IDS, QUEUE_TASKS, build_all, node
from evalenv.suite_grader import canon, simulate

TASKS = build_all()


def test_twenty_tasks():
    assert len(TASKS) + len(QUEUE_TASKS) == 20
    assert sorted(list(TASKS) + list(QUEUE_TASKS)) == sorted(TASK_IDS)


@pytest.mark.parametrize("tid", sorted(TASKS))
def test_oracle_passes(tid):
    assert simulate(TASKS[tid], TASKS[tid]["oracle"])["success"]


@pytest.mark.parametrize("tid", sorted(TASKS))
def test_broken_fails(tid):
    assert not simulate(TASKS[tid], TASKS[tid]["broken"])["success"]


@pytest.mark.parametrize("tid", sorted(TASKS))
def test_null_fails(tid):
    assert not simulate(TASKS[tid], [])["success"]


def _shapes(*nodes):
    return [{"id": s["role"], **s} for n in nodes for s in n]


def test_label_belongs_to_its_own_box_when_boxes_overlap():
    b = B.parse(_shapes(node("A", 400, 100), node("B", 450, 110)))
    assert set(b.nodes) == {"A", "B"} and B.overlaps(b) == {("A", "B")}


def test_overlap_padding():
    assert not B.rects_overlap((0, 0, 100, 40), (98, 0, 100, 40))   # 2 px shared: allowed
    assert B.rects_overlap((0, 0, 100, 40), (97, 0, 100, 40))


def test_attach_tolerance_and_edges():
    shapes = _shapes(node("A", 0, 0), node("B", 300, 0)) + [
        {"id": "l1", "kind": "line", "properties": {"x1": 100, "y1": 20, "x2": 290, "y2": 20}},   # 10 px short: attached
        {"id": "l2", "kind": "line", "properties": {"x1": 100, "y1": 30, "x2": 289, "y2": 30}}]   # 11 px short: detached
    b = B.parse(shapes)
    assert B.edges(b) == {("A", "B")} and B.detached(b) == ["l2"]


def test_crossings_ignore_shared_nodes():
    shapes = _shapes(node("A", 0, 0), node("B", 300, 200), node("C", 0, 200), node("D", 300, 0)) + [
        {"id": "ab", "kind": "line", "properties": {"x1": 100, "y1": 40, "x2": 300, "y2": 200}},
        {"id": "cd", "kind": "line", "properties": {"x1": 100, "y1": 200, "x2": 300, "y2": 40}},
        {"id": "ad", "kind": "line", "properties": {"x1": 100, "y1": 20, "x2": 300, "y2": 20}}]
    assert B.crossings(B.parse(shapes)) == {("A-B", "C-D")}


def test_text_fit_rule():
    assert B.text_width("SEARCH", 20) == pytest.approx(80)
    b = B.parse(_shapes(node("SEARCH", 0, 0, 80, 40, fs=20), node("CHECKOUT", 0, 100, 84, 40, fs=16)))
    assert B.overflowing(b) == {"CHECKOUT"}


def test_frame_title_and_containment():
    from evalenv.suite import frame
    b = B.parse(_shapes(frame("F", 0, 0, 300, 300), node("IN", 50, 50), node("EDGE", 250, 50)), ["F"])
    assert set(b.frames) == {"F"} and B.nodes_in_frame(b, "F") == {"IN"}


def test_answer_canon_is_order_and_format_independent():
    assert canon([["B", "A"], ["C", "D"]]) == canon(["D-C", "a-b"]) == canon('[["A","B"],["C","D"]]')
    assert canon([["A-B", "C-D"]]) == canon(["C-D x A-B"])

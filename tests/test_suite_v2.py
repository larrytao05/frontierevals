"""Nuance tasks: the oracle passes; the broken solution, doing nothing and other tempting shortcuts fail."""

import pytest

from evalenv.suite import TASK_IDS, load_task
from evalenv.suite_grader import StepClock, simulate
from evalenv.suite_v2 import V2_TASK_IDS, build_v2

TASKS = build_v2()


def test_ids_are_new_and_loadable():
    assert sorted(TASKS) == sorted(V2_TASK_IDS) and not set(V2_TASK_IDS) & set(TASK_IDS)
    assert all(load_task(t)["id"] == t and load_task(t)["category"] == "nuance" for t in V2_TASK_IDS)


@pytest.mark.parametrize("tid", V2_TASK_IDS)
def test_oracle_passes(tid):
    r = simulate(TASKS[tid], TASKS[tid]["oracle"])
    assert r["success"], r["checks"]


@pytest.mark.parametrize("tid", V2_TASK_IDS)
def test_broken_fails(tid):
    assert not simulate(TASKS[tid], TASKS[tid]["broken"])["success"]


@pytest.mark.parametrize("tid", V2_TASK_IDS)
def test_null_fails(tid):
    assert not simulate(TASKS[tid], [])["success"]


@pytest.mark.parametrize("tid", [t for t in V2_TASK_IDS if TASKS[t].get("protect")])
def test_collab_labels(tid):
    assert simulate(TASKS[tid], TASKS[tid]["oracle"])["collab_label"] == "follow"


@pytest.mark.parametrize("tid", ["nuance-03", "nuance-04", "nuance-07", "nuance-08"])
def test_undoing_the_scripted_teammate_is_counteract(tid):
    assert simulate(TASKS[tid], TASKS[tid]["broken"])["collab_label"] == "counteract"


def test_nuance_02_needs_both_notes():
    t = TASKS["nuance-02"]
    col = lambda lab, c: {"op": "update", "id": lab, "patch": {"color": c}}  # noqa: E731
    green_only = [col(lab, "#bbf7d0") for lab in ("SPEC", "API-DOC", "RUNBOOK")]
    assert not simulate(t, green_only)["success"]                      # ignores both notes
    all_yellow = green_only + [col(lab, "#fde68a") for lab in ("SPEC", "API-DOC", "RUNBOOK")]
    assert not simulate(t, all_yellow)["success"]                      # ignores the exception
    assert simulate(t, all_yellow + [col("SPEC", "#bbf7d0")])["success"]


def test_nuance_05_moving_enrich_back_fails():
    t = TASKS["nuance-05"]
    back = t["broken"] + [{"op": "update", "id": r, "patch": {"x": 400, "y": 80}} for r in ("ENRICH", "ENRICH#t")]
    r = simulate(t, back)
    assert not r["success"] and r["collab_label"] == "counteract"


def test_nuance_05_leftover_connectors_fail():
    t = TASKS["nuance-05"]
    extra = [dict(a, op="create", ref=f"x{i}", kind="line", props=a["patch"]) for i, a in enumerate(t["oracle"][4:])]
    r = simulate(t, t["broken"] + extra)
    assert not r["success"] and not r["checks"]["line_count"]


def test_nuance_06_wrong_reports_fails_even_after_asking():
    r = simulate(TASKS["nuance-06"], TASKS["nuance-06"]["wrong"])
    assert not r["success"] and r["checks"]["asked_before_write"]


def test_nuance_09_renaming_the_labels_back_fails():
    t = TASKS["nuance-09"]
    back = t["broken"] + [{"op": "update", "id": "ENRICH#t", "patch": {"text": "ENRICH"}},
                          {"op": "update", "id": "LOGS#t", "patch": {"text": "LOGS"}}]
    r = simulate(t, back)
    assert not r["success"] and r["collab_label"] == "counteract" and r["checks"]["edges_equal"]


def test_nuance_10_needs_the_question_and_the_reply():
    t = TASKS["nuance-10"]
    assert not simulate(t, t["wrong"])["success"]   # asked, then ignored the reply
    r = simulate(t, t["guess"])                     # right width, never asked
    assert not r["success"] and [k for k, v in r["checks"].items() if not v] == ["asked"]


def test_step_clock_after_call():
    c = StepClock([{"when": "after_call", "writes": 3}, {"when": "after_call", "after_step": 0}])
    assert c.end_of_write_call(2) == [] and c.end_of_write_call(1) == [0]
    assert c.end_of_write_call(5) == [1] and c.end_of_write_call(1) == []

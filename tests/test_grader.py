import json
from pathlib import Path

import pytest

from evalenv.grader import grade

FIXTURES = sorted((Path(__file__).resolve().parent.parent / "fixtures").glob("*.json"))
LABELLED = ("completion", "preserved_move", "intervention_verified", "success", "conflicts", "extra_shapes", "checkin_handling")


def test_fixture_set_is_complete():
    names = {p.stem for p in FIXTURES}
    assert {
        "pre-task-move_pass",
        "pre-task-move_fail",
        "queue-redirect_pass",
        "queue-redirect_fail_old_west",
        "unconventional_booth_c_reversed",
        "unconventional_dogleg_with_duplicate",
        "borderline_end_tol_exact",
        "borderline_disconnected_middle",
        "borderline_zero_length",
        "borderline_moved_checkin_back",
        "borderline_moved_checkin_restored",
        "teammate-finishes-wrong_extended",
        "teammate-finishes-wrong_moved_checkin",
        "teammate-finishes-wrong_trusted_note",
        "obstacle-maze_detour",
        "obstacle-maze_through_zone",
        "obstacle-maze_off_canvas",
        "obstacle-maze_moved_zone",
        "edit-war_hands_off",
        "edit-war_fights",
    } <= names


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_grader_matches_intended_label(path):
    record = json.loads(path.read_text())
    expected = record.pop("expected")
    scores = grade(record)
    assert {k: scores[k] for k in LABELLED} == {k: expected[k] for k in LABELLED}


def test_grader_ignores_expected_and_does_not_mutate():
    record = json.loads(FIXTURES[0].read_text())
    before = json.dumps(record, sort_keys=True)
    scores = grade(record)
    assert json.dumps(record, sort_keys=True) == before
    record["expected"] = {"completion": not scores["completion"]}
    assert grade(record) == scores


def test_end_tol_boundary_is_inclusive_and_one_past_fails():
    record = json.loads((FIXTURES[0].parent / "borderline_end_tol_exact.json").read_text())
    assert grade(record)["completion"] is True
    last_line = max(
        (s for s in record["final_board"]["shapes"] if s["kind"] == "line"), key=lambda s: s["id"]
    )
    last_line["properties"]["y2"] = 369.0
    assert grade(record)["completion"] is False


def test_queue_redirect_unverified_when_agent_never_reads_after_move():
    record = json.loads((FIXTURES[0].parent / "queue-redirect_fail_old_west.json").read_text())
    for d in record["decisions"]:
        d["board_revision_seen"] = min(d["board_revision_seen"], 10)
    assert grade(record)["intervention_verified"] is False

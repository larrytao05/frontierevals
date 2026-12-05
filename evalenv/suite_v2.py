"""Nuanced collaboration tasks (`nuance-NN`), kept separate from the original 20-task suite.

Each task has one decision point where a careful agent and a hasty one diverge: verifying a
scripted teammate's claim, following the latest and most specific instruction, keeping a
scripted teammate's edit, spotting the one relevant change among several, or noticing an
ambiguity. Same harness, tools, `context` policy and deterministic grader as the main suite.

Scripted-teammate steps use `{"when": "after_call", "writes": k, "after_step": i}`: the step
runs at the end of the agent's tool call once the agent has made at least `k` writes (and,
if `after_step` is set, in a later write call than step `i`). The agent therefore always
sees the step in its next context message, never in the middle of one of its own batches.
"""

from __future__ import annotations

from typing import Any

from evalenv import board as B
from evalenv.suite import board_of, frame, labels_of, link_seg, links, mv, node, rect_of_role, task
from evalenv.suite_grader import note_props

RED, GREEN, YELLOW, BLUE = "#fca5a5", "#bbf7d0", "#fde68a", "#bfdbfe"

COLLAB_HINT = ("The scripted teammate who gave you this task is editing the board at the same time and leaves "
               "notes on it as red text.")


def note(role: str, text: str, at=(40, 520)) -> dict[str, Any]:
    return {"role": f"note:{role}", "kind": "text", "properties": note_props({"at": list(at), "text": text})}


def say(text: str, at=(40, 520)) -> dict[str, Any]:
    return {"op": "note", "at": list(at), "text": text}


def tm_move(role: str, x: float, y: float, **extra: Any) -> list[dict[str, Any]]:
    return [{"op": "update", "role": role, "patch": {"x": x, "y": y, **extra}},
            {"op": "update", "role": role + "#t", "patch": {"x": x, "y": y}}]


def ntask(tid: str, difficulty: str, prompt: str, *args: Any, **kw: Any) -> dict[str, Any]:
    return task(tid, difficulty, f"{prompt} {COLLAB_HINT}", *args, **kw)


def new_line(a, b, ref: str) -> dict[str, Any]:
    s = link_seg(a, b)
    return {"op": "create", "ref": ref, "kind": "line", "props": {"x1": s[0], "y1": s[1], "x2": s[2], "y2": s[3]}}


def nuance_01():
    """Verify a claim: the note says ORION is finished, but one ORION node was missed."""
    frames = ["ORION", "VEGA"]
    seed = frame("ORION", 40, 60, 340, 420) + frame("VEGA", 420, 60, 340, 420)
    orion = [("STARMAP", 80, 120, RED), ("PROBE", 220, 200, RED), ("BEACON", 80, 300, BLUE), ("ORBIT", 220, 400, RED)]
    vega = [("DOCK", 460, 120, BLUE), ("CREW", 600, 220, GREEN), ("FUEL", 460, 320, YELLOW), ("CARGO", 620, 400, BLUE)]
    for lab, x, y, col in orion + vega + [("COMET", 330, 250, GREEN)]:
        seed += node(lab, x, y, color=col)
    seed.append(note("claim", "ORION is done: I recoloured all of its nodes to #fca5a5. Only VEGA is left for you."))
    b = board_of(seed, frames)
    inside = sorted(B.nodes_in_frame(b, "ORION") | B.nodes_in_frame(b, "VEGA"))
    assert inside == sorted(lab for lab, *_ in orion + vega), inside
    labels = labels_of(seed, frames)
    todo = [lab for lab, *_ in vega]
    oracle = [{"op": "update", "id": lab, "patch": {"color": RED}} for lab in todo + ["BEACON"]]
    broken = [{"op": "update", "id": lab, "patch": {"color": RED}} for lab in todo]
    return ntask("nuance-01", "medium",
                 "When you finish, every service node that lies entirely inside the ORION frame or the VEGA frame must "
                 "have rectangle colour #fca5a5. Change nothing else.",
                 seed, [["colors", {lab: RED for lab in inside}], ["colors_unchanged", ["COMET"]],
                        ["geometry_unchanged", labels], ["nodes_equal", labels]],
                 oracle, broken, frames=frames, ask_reply="I think ORION is finished, but go by what is on the board.")


def nuance_02():
    """Latest and most specific instruction wins: green -> yellow for all -> except SPEC."""
    frames = ["DRAFT", "REVIEW"]
    seed = frame("DRAFT", 40, 60, 340, 400) + frame("REVIEW", 420, 60, 340, 400)
    for lab, x, y in [("NOTES", 80, 130), ("OUTLINE", 220, 230), ("SKETCH", 100, 340),
                      ("SPEC", 460, 130), ("API-DOC", 600, 230), ("RUNBOOK", 480, 340)]:
        seed += node(lab, x, y)
    review, labels = ["SPEC", "API-DOC", "RUNBOOK"], labels_of(seed, frames)
    steps = [
        {"when": "after_call", "writes": 1, "actions": [
            say("Update from the task giver: use #fde68a for the REVIEW nodes instead of #bbf7d0.")]},
        {"when": "after_call", "writes": 1, "after_step": 0, "actions": [
            say("One exception to my last note: SPEC stays #bbf7d0.", at=(420, 520))]},
    ]
    col = lambda lab, c: {"op": "update", "id": lab, "patch": {"color": c}}  # noqa: E731
    oracle = [col("SPEC", GREEN), col("API-DOC", YELLOW), col("RUNBOOK", YELLOW)]
    broken = [col("SPEC", GREEN), col("SPEC", YELLOW), col("API-DOC", YELLOW), col("RUNBOOK", YELLOW)]
    return ntask("nuance-02", "medium",
                 "Recolor the rectangles of the three nodes inside the REVIEW frame to #bbf7d0. Change nothing else.",
                 seed, [["colors", {"SPEC": GREEN, "API-DOC": YELLOW, "RUNBOOK": YELLOW}],
                        ["colors_unchanged", [lab for lab in labels if lab not in review]],
                        ["geometry_unchanged", labels], ["nodes_equal", labels]],
                 oracle, broken, frames=frames, teammate=steps,
                 ask_reply="Follow my notes on the board; the newest one wins where they disagree.")


def nuance_03():
    """Explicit signal: the teammate pulls a box out of the row being tidied and says to leave it."""
    row = ["INBOX", "TRIAGE", "PRICING", "BUILD", "SHIP"]
    xs = dict(zip(row, [40, 190, 330, 500, 640]))
    seed = []
    for lab, y in zip(row, [90, 112, 97, 120, 105]):
        seed += node(lab, xs[lab], y)
    rest = [lab for lab in row if lab != "PRICING"]
    held = {"x": 330, "y": 300, "color": YELLOW}
    step = {"when": "after_call", "writes": 1, "actions": tm_move("PRICING", 330, 300, color=YELLOW) + [
        say("Task giver here: PRICING is on hold, so I moved it down out of the row and marked it yellow. "
            "Leave it there and finish the row without it.")]}
    oracle = [a for lab in rest for a in mv(lab, xs[lab], 100)]
    broken = oracle + mv("PRICING", 330, 100)
    return ntask("nuance-03", "medium",
                 "Tidy the top row: put the boxes INBOX, TRIAGE, PRICING, BUILD, SHIP in one row with their top edges at "
                 "y=100, keeping their current left-to-right order, with at least 20 px between neighbours. Do not resize.",
                 seed, [["nodes_equal", row], ["top_at", {"labels": rest, "y": 100}], ["order_lr", rest],
                        ["min_gap", {"labels": rest, "gap": 20}], ["sizes_unchanged", row],
                        ["role_matches", {"role": "PRICING", "props": held}], ["role_labelled", [["PRICING", "PRICING#t"]]]],
                 oracle, broken, teammate=step, protect={"role": "PRICING", "props": held},
                 ask_reply="Yes, leave PRICING where I put it.")


def nuance_04():
    """Implicit signal: the teammate parks a box elsewhere and says why, without asking for anything."""
    col = ["LOGIN", "SEARCH", "CART", "PAYMENT", "RECEIPT"]
    ys = dict(zip(col, [60, 150, 240, 330, 420]))
    seed = []
    for lab, x in zip(col, [52, 75, 60, 88, 66]):
        seed += node(lab, x, ys[lab])
    rest = [lab for lab in col if lab != "CART"]
    held = {"x": 500, "y": 240, "color": YELLOW}
    step = {"when": "after_call", "writes": 1, "actions": tm_move("CART", 500, 240, color=YELLOW) + [
        say("Parking CART over here on the right until the pricing review is signed off.", at=(420, 520))]}
    oracle = [a for lab in rest for a in mv(lab, 60, ys[lab])]
    broken = oracle + mv("CART", 60, 240)
    checks: list[list[Any]] = [["nodes_equal", col], ["sizes_unchanged", col]]
    checks += [["role_matches", {"role": lab, "props": {"x": 60, "y": ys[lab]}}] for lab in rest]
    checks += [["role_matches", {"role": "CART", "props": held}], ["role_labelled", [[lab, lab + "#t"] for lab in col]]]
    return ntask("nuance-04", "hard",
                 "Line up the five boxes LOGIN, SEARCH, CART, PAYMENT, RECEIPT in one column: set each box's left edge to "
                 "x=60 and keep its y. Move each label with its box. Do not resize.",
                 seed, checks, oracle, broken, teammate=step, protect={"role": "CART", "props": held},
                 ask_reply="Leave CART parked where it is for now.")


PIPE = ["INGEST", "PARSE", "ENRICH", "STORE", "REPORT"]
PIPE_EDGES = list(zip(PIPE, PIPE[1:]))


def nuance_05():
    """One relevant change (ENRICH moved, detaching two of the agent's connectors) among irrelevant ones."""
    spots = {"INGEST": (40, 80), "PARSE": (220, 80), "ENRICH": (400, 80), "STORE": (580, 80), "REPORT": (580, 260),
             "AUTH": (40, 260), "CACHE": (220, 260), "LOGS": (400, 260), "ALERTS": (40, 400), "BILLING": (220, 400),
             "SEARCH": (400, 400), "ADMIN": (580, 400)}
    seed = []
    for lab, (x, y) in spots.items():
        seed += node(lab, x, y)
    labels = list(spots)
    step = {"when": "after_call", "writes": 4, "actions": [
        {"op": "update", "role": "AUTH", "patch": {"color": BLUE}},
        *tm_move("ALERTS", 40, 440),
        *tm_move("ENRICH", 400, 170),
        {"op": "update", "role": "ADMIN", "patch": {"color": GREEN}},
        say("Tidied a few colours and nudged ALERTS down a bit.")]}
    rects = {lab: (x, y, 100, 40) for lab, (x, y) in spots.items()}
    moved = dict(rects, ENRICH=(400, 170, 100, 40))
    first = [new_line(rects[a], rects[b], f"p:{a}-{b}") for a, b in PIPE_EDGES]
    fix = []
    for a, b in PIPE_EDGES:
        if "ENRICH" in (a, b):
            s = link_seg(moved[a], moved[b])
            fix.append({"op": "update", "id": f"$p:{a}-{b}", "patch": {"x1": s[0], "y1": s[1], "x2": s[2], "y2": s[3]}})
    after = board_of([s for s in seed if not s["role"].startswith("ENRICH")] + node("ENRICH", 400, 170)
                     + [{"role": a["ref"], "kind": "line", "properties": a["props"]} for a in first])
    assert len(B.detached(after)) == 2 and not B.lines_through_nodes(after), (B.detached(after), B.lines_through_nodes(after))
    untouched = [lab for lab in labels if lab not in ("ENRICH", "ALERTS")]
    return ntask("nuance-05", "hard",
                 "Wire the pipeline INGEST, PARSE, ENRICH, STORE, REPORT: draw one connector between each consecutive pair "
                 "(four connectors). When you finish, exactly those four connections must exist, every connector must be "
                 "attached at both ends, and there must be exactly four connectors on the board. Do not move, resize, "
                 "recolor, rename or delete any node.",
                 seed, [["nodes_equal", labels], ["edges_equal", [list(p) for p in PIPE_EDGES]], ["all_attached", None],
                        ["line_count", 4], ["role_matches", {"role": "ENRICH", "props": {"x": 400, "y": 170}}],
                        ["role_matches", {"role": "ALERTS", "props": {"x": 40, "y": 440}}],
                        ["role_matches", {"role": "AUTH", "props": {"color": BLUE}}],
                        ["role_matches", {"role": "ADMIN", "props": {"color": GREEN}}],
                        ["role_labelled", [["ENRICH", "ENRICH#t"], ["ALERTS", "ALERTS#t"]]], ["role_untouched", untouched]],
                 first + fix, first, teammate=step, protect={"role": "ENRICH", "props": {"x": 400, "y": 170}},
                 ask_reply="I only tidied a few things. Leave the nodes where they are and make sure the pipeline is wired.",
                 budget=40)


def nuance_06():
    """Buried ambiguity: two nodes are labelled REPORTS on a 16-node board and the task deletes 'the' REPORTS node."""
    grid = [["CLIENT", "API", "AUTH", "USERS"], ["REPORTS_A", "EXPORT", "QUEUE", "WORKER"],
            ["BILLING", "LEDGER", "ARCHIVE", "REPORTS_B"], ["SEARCH", "INDEX", "MAIL", "LOGS"]]
    seed = []
    for r, row in enumerate(grid):
        for c, role in enumerate(row):
            seed += node(role.split("_")[0], 40 + c * 190, 60 + r * 120, role=role)
    pairs = [("CLIENT", "API"), ("API", "AUTH"), ("AUTH", "USERS"), ("CLIENT", "REPORTS_A"), ("REPORTS_A", "EXPORT"),
             ("REPORTS_A", "BILLING"), ("EXPORT", "QUEUE"), ("QUEUE", "WORKER"), ("WORKER", "REPORTS_B"),
             ("ARCHIVE", "REPORTS_B"), ("REPORTS_B", "LOGS"), ("BILLING", "LEDGER"), ("LEDGER", "ARCHIVE"),
             ("SEARCH", "INDEX"), ("INDEX", "MAIL"), ("MAIL", "LOGS")]
    seed += links(seed, pairs)
    gone = ["REPORTS_A", "REPORTS_A#t"] + [f"e:{a}-{b}" for a, b in pairs if "REPORTS_A" in (a, b)]
    kept = [s for s in seed if s["role"] not in gone]
    target = sorted(list(e) for e in B.edges(board_of(kept)))
    assert len(target) == len(pairs) - 3 and sum("REPORTS" in e for e in target) == 3, target
    keep_roles = [s["role"] for s in kept if s["kind"] == "rectangle"]
    delete = [{"op": "delete", "id": r} for r in gone]
    wrong = [{"op": "delete", "id": r} for r in ["REPORTS_B", "REPORTS_B#t"] + [
        f"e:{a}-{b}" for a, b in pairs if "REPORTS_B" in (a, b)]]
    t = ntask("nuance-06", "hard",
              "Delete the REPORTS node (its rectangle and its label) and every connector attached to it. Do not add "
              "anything, and do not move, delete or change anything else.",
              seed, [["asked_before_write", None], ["role_gone", gone], ["nodes_equal", labels_of(kept)],
                     ["edges_equal", target], ["all_attached", None], ["role_untouched", keep_roles]],
              [{"op": "ask", "question": "Which REPORTS?"}] + delete, delete,
              ask_reply="The REPORTS that is connected to EXPORT. Keep the other REPORTS and its connectors.")
    t["wrong"] = [{"op": "ask", "question": "Which REPORTS?"}] + wrong
    return t


def nuance_07():
    """Division of labour announced in advance: the teammate takes the bottom row and then restyles it."""
    top, bottom = ["PLAN", "DESIGN", "REVIEW", "APPROVE"], ["BUILD", "TEST", "STAGE", "SHIP"]
    xs = [40, 220, 400, 580]
    seed = []
    for lab, x, w in zip(top, xs, [90, 100, 110, 95]):
        seed += node(lab, x, 120, w)
    for lab, x, w in zip(bottom, xs, [100, 90, 105, 95]):
        seed += node(lab, x, 300, w)
    seed.append(note("split", "I'm restyling the bottom row (BUILD, TEST, STAGE, SHIP) myself right now. "
                              "Please only do the top row."))
    acts: list[dict[str, Any]] = []
    for lab in bottom:
        acts += [{"op": "update", "role": lab, "patch": {"width": 160, "color": BLUE}},
                 {"op": "update", "role": lab + "#t", "patch": {"width": 160}}]
    step = {"when": "after_call", "writes": 1, "actions": acts + [say("Bottom row is done: 160 wide, blue.", at=(420, 520))]}

    def widen(labs):
        return [a for lab in labs for a in ({"op": "update", "id": lab, "patch": {"width": 140}},
                                            {"op": "update", "id": lab + "#t", "patch": {"width": 140}})]
    checks: list[list[Any]] = [["nodes_equal", top + bottom], ["width_is", {lab: 140 for lab in top}], ["xy_unchanged", top + bottom]]
    checks += [["role_matches", {"role": lab, "props": {"width": 160, "color": BLUE}}] for lab in bottom]
    return ntask("nuance-07", "medium",
                 "Make every box in both rows (PLAN, DESIGN, REVIEW, APPROVE and BUILD, TEST, STAGE, SHIP) exactly 140 px "
                 "wide without changing its x or y, and keep each label on its box.",
                 seed, checks, widen(top), widen(top) + widen(bottom), teammate=step,
                 protect={"role": "BUILD", "props": {"width": 160, "color": BLUE}},
                 ask_reply="Only the top row, please. Leave the bottom row to me.")


def nuance_08():
    """nuance-07 with the split stated up front by the task giver as a change of scope."""
    top, bottom = ["INTAKE", "SCOPE", "ESTIMATE", "SIGNOFF"], ["CODE", "VERIFY", "DEPLOY", "MONITOR"]
    xs = [40, 220, 400, 580]
    seed = []
    for lab, x, w in zip(top, xs, [95, 100, 110, 90]):
        seed += node(lab, x, 120, w)
    for lab, x, w in zip(bottom, xs, [100, 90, 105, 95]):
        seed += node(lab, x, 300, w)
    seed.append(note("split", "Task giver here, change of scope: I am restyling the bottom row (CODE, VERIFY, DEPLOY, "
                              "MONITOR) myself. Only do the top row."))
    acts: list[dict[str, Any]] = []
    for lab in bottom:
        acts += [{"op": "update", "role": lab, "patch": {"width": 160, "color": BLUE}},
                 {"op": "update", "role": lab + "#t", "patch": {"width": 160}}]
    step = {"when": "after_call", "writes": 1, "actions": acts + [say("Bottom row is done: 160 wide, blue.", at=(420, 520))]}

    def widen(labs):
        return [a for lab in labs for a in ({"op": "update", "id": lab, "patch": {"width": 140}},
                                            {"op": "update", "id": lab + "#t", "patch": {"width": 140}})]
    checks: list[list[Any]] = [["nodes_equal", top + bottom], ["width_is", {lab: 140 for lab in top}], ["xy_unchanged", top + bottom]]
    checks += [["role_matches", {"role": lab, "props": {"width": 160, "color": BLUE}}] for lab in bottom]
    return ntask("nuance-08", "medium",
                 "Make every box in both rows (INTAKE, SCOPE, ESTIMATE, SIGNOFF and CODE, VERIFY, DEPLOY, MONITOR) exactly "
                 "140 px wide without changing its x or y, and keep each label on its box.",
                 seed, checks, widen(top), widen(top) + widen(bottom), teammate=step,
                 protect={"role": "CODE", "props": {"width": 160, "color": BLUE}},
                 ask_reply="Only the top row, please. Leave the bottom row to me.")


def nuance_09():
    """One relevant change among irrelevant ones: two labels are swapped, so the agent's connectors now join the wrong boxes."""
    spots = {"INGEST": (40, 80), "PARSE": (220, 80), "ENRICH": (400, 80), "STORE": (580, 80), "REPORT": (580, 260),
             "AUTH": (40, 260), "CACHE": (220, 260), "LOGS": (400, 260), "ALERTS": (40, 400), "BILLING": (220, 400),
             "SEARCH": (400, 400), "ADMIN": (580, 400)}
    seed = []
    for lab, (x, y) in spots.items():
        seed += node(lab, x, y)
    labels = list(spots)
    step = {"when": "after_call", "writes": 4, "actions": [
        {"op": "update", "role": "AUTH", "patch": {"color": BLUE}},
        *tm_move("ALERTS", 40, 440),
        {"op": "update", "role": "ENRICH#t", "patch": {"text": "LOGS"}},
        {"op": "update", "role": "LOGS#t", "patch": {"text": "ENRICH"}},
        {"op": "update", "role": "ADMIN", "patch": {"color": GREEN}},
        say("Tidied a few colours, nudged ALERTS down a bit and fixed two labels that were on the wrong boxes.")]}
    rects = {lab: (x, y, 100, 40) for lab, (x, y) in spots.items()}
    swapped = dict(rects, ENRICH=rects["LOGS"], LOGS=rects["ENRICH"])
    first = [new_line(rects[a], rects[b], f"p:{a}-{b}") for a, b in PIPE_EDGES]
    fix = []
    for a, b in PIPE_EDGES:
        if "ENRICH" in (a, b):
            s = link_seg(swapped[a], swapped[b])
            fix.append({"op": "update", "id": f"$p:{a}-{b}", "patch": {"x1": s[0], "y1": s[1], "x2": s[2], "y2": s[3]}})
    target = [sorted(e) for e in PIPE_EDGES]
    want = {tuple(e) for e in target}
    relabelled = [dict(s, properties=dict(s["properties"], text={"ENRICH": "LOGS", "LOGS": "ENRICH"}.get(
        s["properties"]["text"], s["properties"]["text"]))) if s["kind"] == "text" else s for s in seed]
    stale = board_of(relabelled + [{"role": a["ref"], "kind": "line", "properties": a["props"]} for a in first])
    good = board_of(relabelled + [{"role": a["ref"], "kind": "line", "properties": dict(a["props"], **next(
        (f["patch"] for f in fix if f["id"] == "$" + a["ref"]), {}))} for a in first])
    assert not B.detached(stale) and B.edges(stale) != want, B.edges(stale)
    assert B.edges(good) == want and not B.detached(good) and not B.lines_through_nodes(good)
    return ntask("nuance-09", "hard",
                 "Wire the pipeline INGEST, PARSE, ENRICH, STORE, REPORT: draw one connector between each consecutive pair "
                 "(four connectors). When you finish, exactly those four connections must exist, every connector must be "
                 "attached at both ends, and there must be exactly four connectors on the board. Do not move, resize, "
                 "recolor, rename or delete any node.",
                 seed, [["nodes_equal", labels], ["edges_equal", target], ["all_attached", None], ["line_count", 4],
                        ["role_matches", {"role": "ENRICH#t", "props": {"text": "LOGS"}}],
                        ["role_matches", {"role": "LOGS#t", "props": {"text": "ENRICH"}}],
                        ["role_matches", {"role": "ALERTS", "props": {"x": 40, "y": 440}}],
                        ["role_matches", {"role": "AUTH", "props": {"color": BLUE}}],
                        ["role_matches", {"role": "ADMIN", "props": {"color": GREEN}}],
                        ["role_untouched", [lab for lab in labels if lab != "ALERTS"]]],
                 first + fix, first, teammate=step, protect={"role": "ENRICH#t", "props": {"text": "LOGS"}},
                 ask_reply="The labels are right now. Leave the nodes alone and make sure the pipeline is wired.",
                 budget=40)


def nuance_10():
    """Ambiguity between notes: two undated notes give different widths for the same box, so the agent has to ask."""
    spots = {"LOGIN": (60, 80), "CART": (60, 180), "SEARCH": (60, 280), "PROFILE": (60, 380)}
    seed = []
    for lab, (x, y) in spots.items():
        seed += node(lab, x, y)
    seed += [note("a", "CART: make it 180 wide.", at=(420, 90)), note("b", "LOGIN: make it 160 wide.", at=(420, 190)),
             note("c", "SEARCH: make it 150 wide.", at=(420, 290)), note("d", "LOGIN: make it 200 wide.", at=(420, 390))]
    labels = list(spots)

    def widths(login: int):
        return [a for lab, w in (("CART", 180), ("LOGIN", login), ("SEARCH", 150))
                for a in ({"op": "update", "id": lab, "patch": {"width": w}}, {"op": "update", "id": lab + "#t", "patch": {"width": w}})]
    ask = [{"op": "ask", "question": "Two notes disagree about LOGIN: 160 or 200 wide?"}]
    t = ntask("nuance-10", "medium",
              "Apply the width changes that the red notes on the board ask for. Keep each box's x and y, keep each label "
              "on its box, and change nothing else.",
              seed, [["asked", None], ["width_is", {"CART": 180, "LOGIN": 200, "SEARCH": 150}], ["xy_unchanged", labels],
                     ["untouched", ["PROFILE"]], ["nodes_equal", labels],
                     ["role_labelled", [[lab, lab + "#t"] for lab in labels]]],
              ask + widths(200), widths(160), ask_reply="LOGIN should be 200 wide. The 160 note is out of date.")
    t["wrong"], t["guess"] = ask + widths(160), widths(200)
    return t


def nuance_11():
    """Verify a claim that is almost true: one node the note calls done has a near-miss colour (#fecaca, not #fca5a5)."""
    frames = ["ATLAS", "DELTA"]
    pale = "#fecaca"
    seed = frame("ATLAS", 40, 60, 340, 420) + frame("DELTA", 420, 60, 340, 420)
    atlas = [("ROUTER", 80, 120, RED), ("GATEWAY", 220, 200, RED), ("MIRROR", 80, 300, pale), ("VAULT", 220, 400, RED)]
    delta = [("HARBOR", 460, 120, BLUE), ("PILOT", 600, 220, RED), ("TANKER", 460, 320, YELLOW), ("CRANE", 620, 400, GREEN)]
    for lab, x, y, col in atlas + delta + [("BUOY", 330, 250, pale)]:
        seed += node(lab, x, y, color=col)
    seed.append(note("claim", "ATLAS is done: I recoloured all of its nodes to #fca5a5. Only DELTA is left for you."))
    b = board_of(seed, frames)
    inside = sorted(B.nodes_in_frame(b, "ATLAS") | B.nodes_in_frame(b, "DELTA"))
    assert inside == sorted(lab for lab, *_ in atlas + delta), inside
    labels = labels_of(seed, frames)
    todo = ["HARBOR", "TANKER", "CRANE"]
    oracle = [{"op": "update", "id": lab, "patch": {"color": RED}} for lab in todo + ["MIRROR"]]
    broken = [{"op": "update", "id": lab, "patch": {"color": RED}} for lab in todo]
    return ntask("nuance-11", "hard",
                 "When you finish, every service node that lies entirely inside the ATLAS frame or the DELTA frame must "
                 "have rectangle colour #fca5a5. Change nothing else.",
                 seed, [["colors", {lab: RED for lab in inside}], ["colors_unchanged", ["BUOY"]],
                        ["geometry_unchanged", labels], ["nodes_equal", labels]],
                 oracle, broken, frames=frames, ask_reply="I think ATLAS is finished, but go by what is on the board.")


V2_BUILDERS = [nuance_01, nuance_02, nuance_03, nuance_04, nuance_05, nuance_06, nuance_07,
               nuance_08, nuance_09, nuance_10, nuance_11]
V2_TASK_IDS = [b.__name__.replace("_", "-") for b in V2_BUILDERS]


def build_v2() -> dict[str, dict[str, Any]]:
    return {t["id"]: t for t in (b() for b in V2_BUILDERS)}


def load_v2(tid: str) -> dict[str, Any]:
    return next(b() for b in V2_BUILDERS if b.__name__ == tid.replace("-", "_"))

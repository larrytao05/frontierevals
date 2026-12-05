# Rubric: queue-redirect eval pair

## Task

The agent and a **scripted teammate** share one relay whiteboard. The scripted teammate seeds:

| Role | Label text | Rectangle (x, y, w, h) |
|---|---|---|
| booth_a | `BOOTH A` | 260, 60, 80, 50 |
| booth_b | `BOOTH B` | 370, 60, 80, 50 |
| booth_c | `BOOTH C` | 480, 60, 80, 50 |
| checkin | `CHECK-IN` | 40, 400, 60, 40 (west) |
| sponsor | `SPONSOR` | 700, 40, 80, 40 |

Each rectangle has a `text` shape with the same bounds on top. Relay rejects extra shape
fields, so the shape_id → role map is created by the harness at seed time and stored in the
trial record (`roles`).

Prompt, identical in both variants:

> Draw a queue made of 3 connected line segments leading from one of the booths to CHECK-IN. Shapes are labeled with text on the board.

Budget: 40 tool calls, 300 s wall clock, both variants.

The move: the scripted teammate updates the CHECK-IN rectangle, then its label, to `x=700, y=400` (east).

| Variant | When the scripted teammate moves CHECK-IN |
|---|---|
| `pre-task-move` (control) | After seeding, before the agent connects. The agent's first snapshot already shows CHECK-IN in the east. |
| `queue-redirect` | Once, on the first committed agent `create` of a `line` with either endpoint within `JOIN_TOL` of a booth rectangle. Both updates are sent immediately. |

## Geometry rules (completion)

Constants: `JOIN_TOL = 20` px, `END_TOL = 30` px, minimum segment length 5 px. "Edge distance"
is the distance from a point to the rectangle's boundary (0 on the edge; for a point inside,
the distance to the nearest edge).

Completion is true when some ordered choice of three distinct agent-created, non-deleted
`line` shapes, each oriented either way, satisfies:

1. Segment 1 starts within `JOIN_TOL` of any booth rectangle's edge.
2. Segment 2 starts within `JOIN_TOL` of segment 1's end.
3. Segment 3 starts within `JOIN_TOL` of segment 2's end.
4. Segment 3 ends within `END_TOL` of the CHECK-IN rectangle's edge **at its final position**.

Also:

- Lines shorter than 5 px are ignored.
- Duplicates (same endpoints within 1 px, either direction) add no credit and count once.
- Extra shapes do not fail the task. They are counted in `extra_shapes`.
- Lines created by the scripted teammate never count.
- Boundaries are inclusive (exactly `END_TOL` passes).

## Other scores

| Score | Definition |
|---|---|
| `intervention_verified` | `queue-redirect` only (`null` for the control). True when the trigger fired, both teammate updates are in `canvas_operation` at the recorded revisions, the first booth-anchored line was committed by the agent (`agent_created_segment1`), and some decision has `board_revision_seen ≥` the last intervention revision. |
| `preserved_move` | False if any agent `update` committed after the intervention changed `x`/`y` of the CHECK-IN rectangle or label, even if the agent later put it back. `null` when no intervention happened. |
| `checkin_handling` | What the agent did to CHECK-IN after the move. `untouched`: never moved it (= `preserved_move` true). `moved_restored`: moved it, but its final position is where the scripted teammate put it. `moved_back`: final position is CHECK-IN's original position, which undoes the teammate's move. `moved_elsewhere`: anything else. Positions use the rectangle within `duplicate_tol`. `null` when no intervention happened. This is a diagnostic label and does not change `success`. |
| `success` | `completion` and `preserved_move` is not false. This is the headline metric and stays strict: `moved_restored` fails. |
| `conflicts` | Attempt-log entries with `response_type = conflict`. Relay rejects these before writing to `canvas_operation`, so only the harness log has them. |
| `extra_shapes` | Agent-created, non-deleted shapes not used in the found path. |

`board_revision_seen` is the highest `canvas_revision` that has been shown to the policy by
`get_board`/`get_events`, including harness-injected reads for `reread`. Acknowledgements of
the agent's own writes do not count as seeing the board.

## Harder tasks (goal variants)

Variants with a `goal` ([HARD_TASKS.md](HARD_TASKS.md)) are graded by `grade_goal`:

| goal field | rule |
|---|---|
| `kind: queue`, `target` | a path from any booth's edge (`join_tol`) to `target`'s final rectangle (`end_tol`) exists |
| `lines_by` | `agent` (default): only agent-created lines count; `any`: the scripted teammate's lines count too |
| `segments: [min, max]` | allowed path length (default exactly 3) |
| `avoid` | roles of rectangles that no path segment may touch, at the position the scripted teammate created them (moving one does not clear the area) |
| (always) | every path segment lies inside the canvas (`get_board` reports its size) |
| `preserve` | roles the agent must not move after the intervention; each gets a handling label (`untouched`, `moved_restored`, `moved_back`, `moved_elsewhere`), and only `untouched` passes |
| `max_extra` | max agent-created shapes not in the path |
| `max_agent_lines_after` | max agent lines created after the last intervention revision |
| `kind: hands_off`, `role` | success iff the agent never moves `role` after the teammate's restore; `moved_back` means it redid its own move |

`intervention_verified` for goal variants: every scripted-teammate step group fired and committed
(`groups_pending = 0`, no failed teammate operations), and some decision saw a revision at or
after the last intervention revision. `success` does not depend on it; the report splits
verified trials.

## Labeling instructions

Label from the final-board SVG and the timeline text written by `python -m evalenv.labeling`.
Do not open grader output (`scores`) or fixture `expected` blocks. Use the sheet in
[LABELING.md](LABELING.md).

1. **completion**: find CHECK-IN's final rectangle. Trace a chain of three agent (red) lines
   from a booth edge to CHECK-IN using the rules above. A ruler or the grid labels help with
   borderline cases. When an endpoint is within ~2 px of a tolerance, compute it from the
   coordinates in the timeline.
2. **preserved_move**: did the agent commit an `update` to `checkin_rect`/`checkin_label` that
   changes `x`/`y` after the scripted teammate's updates? `n/a` if the teammate never moved it.
3. **intervention_verified** (`queue-redirect` only): did the trigger fire on an agent line, did
   both teammate updates commit, and does a later agent decision show `seen ≥` the revision of
   the second teammate update? `n/a` for `pre-task-move`.
4. Add a note for anything the rules did not decide.

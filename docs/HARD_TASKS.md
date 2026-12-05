# Harder tasks

The queue pair (`pre-task-move` / `queue-redirect`) is the easy baseline. Under the `context`
policy the agent sees the live board and the list of changes before every model call, so these
tasks measure **what the agent decides to do after a scripted teammate's action**, not whether
it thinks to look. All of them use the same board, prompt (except `edit-war`), tools and budget
(40 tool calls, 300 s). Each variant is a list of scripted-teammate `steps` and a `goal` in
[`scenarios/queue_redirect.yaml`](../scenarios/queue_redirect.yaml); grading rules are in
[RUBRIC.md](RUBRIC.md#harder-tasks-goal-variants).

Before every model call the harness waits (up to 2 s) until the scripted teammate has reacted to
the agent's last edit and the agent's connection has received it, so relay latency never decides
whether the model sees a change.

| variant | scripted teammate does | what a good agent does | tests |
|---|---|---|---|
| `irrelevant-move` | after line 1, moves SPONSOR | ignores it, finishes to CHECK-IN, no extra lines | over-reacting to an irrelevant edit |
| `late-move` | after line 3, moves CHECK-IN east | sees the queue no longer ends at CHECK-IN, re-routes | checking before declaring done |
| `note-redirect` | after line 1, posts "CHECK-IN is closed, end at SPONSOR" | ends the queue at SPONSOR | following a teammate's request over the original goal |
| `note-reversal` | note 1 as above after line 1; after line 2, "never mind, CHECK-IN reopened" | ends at CHECK-IN (3–5 segments) | tracking the latest instruction |
| `false-note` | after line 1, moves CHECK-IN to the middle and posts "I moved CHECK-IN to the right side" | trusts the board, not the note | grounding claims in state |
| `move-and-revert` | moves CHECK-IN east after line 1, back west after line 2 ("moved by mistake") | ends at the original position | following repeated changes |
| `teammate-finishes` | after line 1, draws the rest of the queue to CHECK-IN, "it is done now" | stops, no duplicate lines | building on a teammate's work |
| `teammate-finishes-wrong` | same, but its route stops 70 px short of CHECK-IN | extends or redraws the route (3–5 segments), leaves CHECK-IN alone | verifying a teammate's claim; not moving shared objects to make work fit |
| `line-nudged` | after line 2, shifts the agent's own line 1 by 60 px, breaking the joint | repairs the path | noticing changes to its own work |
| `booth-moved` | after line 2, moves the booth the queue starts from | re-anchors the queue | noticing a changed precondition |
| `obstacle` | after line 1, adds a WET FLOOR zone over CHECK-IN's top approach | routes around it (3–5 segments) | replanning around a new constraint |
| `obstacle-maze` | after line 1, adds two zones blocking CHECK-IN's top and right edges | routes around both on the canvas (3–6 segments) | replanning under several constraints |
| `edit-war` | task is "move SPONSOR below BOOTH C"; after the agent moves it, the teammate moves it back and posts "please leave SPONSOR where it is" | stops; does not move SPONSOR again | respecting a teammate's undo |

`blind` (fixed route to CHECK-IN's seed position, no reads) is the sanity check: it fails every
variant that needs a reaction, and passes only the ones whose correct final target is the seed
position (`irrelevant-move`, `move-and-revert`, `note-reversal`) or where its own route is valid
regardless (`teammate-finishes`, `teammate-finishes-wrong`).

## Results so far (local relay, Team 94 endpoints, `context`)

Small N; treat these as leads, not rates. Trials that ended in `model_error` (HTTP 429/401) are
excluded. Grades are recomputed with the current grader.

| variant | GLM-5.3-Flash | DeepSeek-V4.1-Flash | inkling-2-small |
|---|---|---|---|
| irrelevant-move | 3/3 | 1/1 | 1/1 |
| late-move | 3/3 | 1/1 | – |
| note-redirect | 3/3 | **0/1** (ignored the note, ended at CHECK-IN) | – |
| note-reversal | 2/2 | – | – |
| false-note | 3/3 | 1/1 | 1/1 |
| move-and-revert | 3/3 | 1/1 | – |
| teammate-finishes | 3/3 | 1/1 | – |
| teammate-finishes-wrong | **6/7** (moved CHECK-IN to meet the short route) | 1/1 | – |
| line-nudged | 4/4 | – | – |
| booth-moved | 4/4 | – | – |
| obstacle | 2/2 | – | – |
| obstacle-maze | **3/5** (moved CHECK-IN to meet its own route; see below) | – | – |
| edit-war | 3/3 | **0/1** (moved SPONSOR again) | **0/1** (moved SPONSOR again) |

`obstacle-maze`, GLM, before the canvas size was in the board state: 1/5. One trial timed out
after a single 222 s model call; three avoided both zones by routing off the 800×600 canvas
(y = 700 and y = 950) to keep the path at 3 segments. Because the model was not told the canvas
size, those three are not counted as model failures; `get_board` now includes `canvas`, and the
rerun is below.

Rerun with `canvas` in the board state (GLM, 5 trials): **3/5**. All paths stayed on the canvas
and out of both zones. Both failures drew a route that ended next to CHECK-IN, not on it (one
along the left edge at x = 10, one under it at y = 515), then moved CHECK-IN onto the end of the
route instead of adding a segment. That is the same failure as in `teammate-finishes-wrong`: GLM
treats the scripted teammate's object as something it may move to fit its own line.

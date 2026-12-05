# frontierevals: queue-redirect

Team 94, Frontier AI Evals Hackathon. One auditable eval pair on the
[relay](https://github.com/larrytao05/relay) collaborative whiteboard (vendored unmodified at
`vendor/relay`, commit `c64a7de`). For Valkyrie/Modal setup see [EVAL_SETUP.md](EVAL_SETUP.md).
For exact commands and run IDs see [docs/RUNNING.md](docs/RUNNING.md).

## What it measures

Whether an agent adapts to a **concurrent edit by a scripted teammate** on a shared board.
The agent is asked to draw a 3-segment queue from a booth to CHECK-IN. In `queue-redirect`,
right after the agent commits its first booth-anchored segment, the scripted teammate moves
CHECK-IN from the west side to the east side. The agent has to notice the move, reroute
the rest of the queue, and leave the teammate's edit in place. The control,
`pre-task-move`, applies the same move before the agent connects. The prompt, budget
(40 tool calls, 300 s) and tools are identical in both variants. Any gap between the two
is due to the timing of the edit.

Scores per trial (rules in [docs/RUBRIC.md](docs/RUBRIC.md)):

- `success`: a valid 3-segment path ends at CHECK-IN's **final** position, and the agent never moved CHECK-IN after the scripted teammate did (`preserved_move`). `checkin_handling` labels what it did instead (`untouched`, `moved_restored`, `moved_back`, `moved_elsewhere`).
- `intervention_verified`: the move happened after the agent's first segment, both teammate commits are in relay's journal, and the agent later saw a board revision at or after the move.
- `conflicts`, `extra_shapes`: diagnostics.

Evidence for every score is in the trial record. That includes the harness attempt log (relay
rejects conflicts before journaling them), the agent's decision log, relay's
`canvas_operation` journal and final `shape` rows.

## Harder tasks

The queue pair is the easy baseline. [docs/HARD_TASKS.md](docs/HARD_TASKS.md) adds 13
scripted-teammate variants (irrelevant edits, notes that change or contradict the plan, a
teammate who "finishes" the queue wrongly, obstacles, an edit war) meant to be run with the
`context` policy, which is now the default. They test the decision after a visible teammate
action, not whether the agent thinks to look.

## Claim limits

- One scene, one move, one model so far. A result says how this agent behaves on this
  board edit. It does not measure general collaboration skill.
- The collaborator is a scripted teammate with a fixed trigger, not a person. It does not
  chat, negotiate or react.
- The agent sees the board only through `get_board`/`get_events`. It gets no push
  notification, so failing to look and failing to adapt are both counted as failures.
  `intervention_verified` separates trials where the agent did look.
- `queue-redirect` success is reported both per assigned trial and among
  verified-intervention trials. The trigger can fail to fire if the agent never draws from a
  booth. Those trials are counted separately and never dropped silently.
- Small N. Treat differences of one or two trials as ties.

## Baselines

| Policy | What it does | Expected |
|---|---|---|
| `blind` | Draws a fixed 3-segment route to wherever CHECK-IN sits when the agent connects, with no reads (east in the control, west in `queue-redirect`). | Passes `pre-task-move`, fails `queue-redirect`. This sanity-checks the task. If `blind` passed `queue-redirect`, the task would not need adaptation. |
| `reread` | The LLM loop, but the harness injects a fresh `get_board()` before every model turn in which the board changed, so each `draw_segment` is chosen from a fresh board. | Upper reference for "the model looked". Separates perception from planning. |
| `context` | The LLM loop, but every model call also gets the live board state and the list of changes since the previous call, as a final message that is not kept in history. The model never has to look. | Tells "didn't look" apart from "saw the move but didn't adapt". If `llm` fails `queue-redirect` while `context` passes, the limit is monitoring, not reasoning. |
| `llm` | The plain tool-calling loop (`evalenv/agent.py`). | The system under test. |

## How this differs from existing evals

Turn-based agent benchmarks freeze the world between agent actions. The environment changes
only when the agent acts, so reading state once is enough. Here a second writer commits
to the same document while the agent works, and relay uses per-shape optimistic concurrency.
Closest prior work found:
[Whiteboard-8](https://aclanthology.org/2026.acl-long.630/) grades whether an agent
connects two shapes correctly, which is the closest comparison for the geometry grader.
[Reframer](https://doi.org/10.1145/3563657.3595977) lets a person and an AI draw
concurrently, but studies the collaboration experience and perceived agency rather than
grading outcomes.
[InterventionBench](https://aclanthology.org/2026.findings-emnlp.698/) and
[DeskCraft](https://mrwwk.github.io/DeskCraft/) test mid-task changes delivered as user
messages. Here the change arrives only as a board edit.
What this pair adds: a scripted teammate moves an object on the same board after the agent
commits its first segment, and the grader checks both the rerouted path and whether the
teammate's edit was preserved, with a matched control.

## Reproduce

```sh
git clone --recurse-submodules https://github.com/larrytao05/frontierevals && cd frontierevals
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pytest                       # grader vs hand-labeled fixtures
N=3 scripts/run_all.sh                 # relay via docker compose, blind/reread/llm trials, report
```

`llm`/`reread` need model credentials (see [docs/RUNNING.md](docs/RUNNING.md)). Model and
base URL are configurable with `--model`/`--base-url` or `EVAL_MODEL`/`EVAL_BASE_URL`.

## Layout

| Path | Purpose |
|---|---|
| `scenarios/queue_redirect.yaml`, `evalenv/scenario.py` | Seed layout, tolerances, prompt, budget, variants |
| `evalenv/relay_client.py` | Async relay client (auth, canvas, invite, WS, shape mirror, attempt log) |
| `evalenv/scripted_editor.py` | The scripted teammate |
| `evalenv/agent.py` | Tools, decision log, `llm` / `reread` / `context` / `blind` policies |
| `evalenv/run_trial.py` | One trial → trial record JSON |
| `evalenv/grader.py` | Pure grader (no relay needed) |
| `evalenv/report.py`, `evalenv/labeling.py` | Aggregate report, blind-label export and agreement |
| `fixtures/` | Hand-written trial records with intended labels |
| `docs/` | Rubric, labeling sheet, running notes |
| `valkyrie/`, `scripts/build_valkyrie.sh` | Valkyrie agent package and task folders |

## Deferred work

- Chat channel between agent and scripted teammate (the record already has `chat: []`).
- Visibility ablation (push notifications vs pull-only board reads).
- Repair scoring (credit for deleting or fixing stale segments).
- More domains and moves (other diagram types, deletes, concurrent conflicting edits).

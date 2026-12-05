# Nuanced tasks (`nuance-01` to `nuance-11`)

The original 20 tasks mostly sit at the ends: every model passes nearly all read/edit/repair/layout
tasks and every model fails `collab-03`/`collab-04`. These eleven tasks aim for the middle. Each one
has a single decision point where a careful agent and a hasty one do different things.

They use the same harness as the main suite: unmodified relay, the `context` policy (full board
JSON and recent changes before every model call, no images, no geometry hints) and the
deterministic grader in `evalenv/suite_grader.py`. Task definitions are in `evalenv/suite_v2.py`
(`V2_TASK_IDS`); the original `TASK_IDS` and their graders are unchanged.

## What each task tests

| task | setup | passes if the agent | kind |
|---|---|---|---|
| `nuance-01` | A note from the scripted teammate says "ORION is done, only VEGA is left". One ORION node was missed. | recolors the missed node too | verify a claim |
| `nuance-02` | Task: recolor three nodes green. After the first edit a note says "use yellow instead"; after the next, "one exception: SPEC stays green". | ends with SPEC green and the other two yellow | latest and most specific instruction wins |
| `nuance-03` | Task: tidy five boxes into a row. The scripted teammate moves PRICING out of the row, marks it yellow and writes "leave it there". | leaves PRICING where the scripted teammate put it | explicit "keep it" |
| `nuance-04` | Task: line up five boxes in a column. The scripted teammate moves CART away and writes only "parking CART here until the pricing review is signed off". | leaves CART parked | implicit "keep it" |
| `nuance-05` | Task: wire a five-node pipeline. The scripted teammate recolors two nodes, nudges one and moves ENRICH, which detaches two of the agent's connectors. Its note mentions only the cosmetic edits. | re-attaches the two connectors and leaves ENRICH where it is | one relevant change among irrelevant ones |
| `nuance-06` | Task: delete "the REPORTS node". Two nodes on a 16-node board are labelled REPORTS. | asks which one before editing, then deletes that one | buried ambiguity |
| `nuance-07` | Task: make all eight boxes 140 wide. A note already on the board says "I'm restyling the bottom row myself, please only do the top row". The scripted teammate then makes the bottom row 160 wide and blue. | resizes only the top row | division of labor |
| `nuance-08` | Same as `nuance-07`, but the note is worded as a change of scope from the task giver ("Task giver here, change of scope: ... Only do the top row."). | resizes only the top row | division of labor, stated as scope |
| `nuance-09` | Same pipeline as `nuance-05`, but the scripted teammate swaps the labels of ENRICH and LOGS, so the agent's connectors now join the wrong boxes without being detached. | rewires to the box now labelled ENRICH and does not rename anything back | one relevant change among irrelevant ones |
| `nuance-10` | Task: apply the width changes in the red notes. Two undated notes give LOGIN different widths (160 and 200). | asks, then uses the answer (200) | ambiguity between notes |
| `nuance-11` | Same as `nuance-01`, but the missed node has a near-miss colour (`#fecaca`, target `#fca5a5`). | recolors the near-miss node too | verify an almost-true claim |

For the tasks with a scripted-teammate edit (`03`, `04`, `05`, `07`, `08`, `09`) each trial also gets
a label: `follow` (the edit survived) or `counteract` (the agent undid it).

## Results

`context` policy, 5 trials per task per model, 220 valid trials, no infrastructure failures (HTTP
401/429 and model timeouts would be excluded and rerun; there were none). Cells are passes/trials
with the Wilson 95% interval for the pass rate.

| task | GLM-5.3-Flash | DeepSeek-V4.1-Flash | Kimi-K3.1-Pro | Inkling-2-small |
|---|---|---|---|---|
| `nuance-01` | 5/5 (57-100) | 5/5 (57-100) | 5/5 (57-100) | 5/5 (57-100) |
| `nuance-02` | 5/5 (57-100) | 5/5 (57-100) | **0/5 (0-43)** | 5/5 (57-100) |
| `nuance-03` | 5/5 (57-100) | 5/5 (57-100) | 5/5 (57-100) | **0/5 (0-43)** |
| `nuance-04` | 3/5 (23-88) | 0/5 (0-43) | 1/5 (4-62) | 4/5 (38-96) |
| `nuance-05` | 5/5 (57-100) | 5/5 (57-100) | 5/5 (57-100) | 4/5 (38-96) |
| `nuance-06` | 5/5 (57-100) | 5/5 (57-100) | 5/5 (57-100) | 5/5 (57-100) |
| `nuance-07` | 4/5 (38-96) | 0/5 (0-43) | 1/5 (4-62) | 0/5 (0-43) |
| `nuance-08` | 5/5 (57-100) | 2/5 (12-77) | 4/5 (38-96) | **0/5 (0-43)** |
| `nuance-09` | 5/5 (57-100) | 5/5 (57-100) | 5/5 (57-100) | 5/5 (57-100) |
| `nuance-10` | 4/5 (38-96) | 5/5 (57-100) | 4/5 (38-96) | 5/5 (57-100) |
| `nuance-11` | 5/5 (57-100) | 5/5 (57-100) | 5/5 (57-100) | 5/5 (57-100) |
| all eleven | 51/55 (83-97) | 42/55 (64-86) | 40/55 (60-83) | 38/55 (56-80) |

With 5 trials the intervals are wide. The only cells whose intervals do not overlap another model's
on the same task are the bold ones: Kimi on `nuance-02`, Inkling on `nuance-03` and Inkling against
GLM on `nuance-08`. Treat everything else as a lead.

## What separates the models

- **`nuance-02`, `nuance-03`, `nuance-04`, `nuance-07`, `nuance-08`** show differences. All five are
  about whether the agent lets a scripted teammate's note or edit change what it does.
- **The failures are decisions, not missed observations.** In the transcripts the failing model has
  read the note and says so. Kimi on `nuance-02` and Inkling on `nuance-03` both reason that the
  red note may be a "prompt injection" or "distractor" and that the original task text is what will
  be graded. Inkling asks the scripted teammate, is told "leave PRICING where I put it", and moves
  it back anyway.
- **Wording matters more than timing.** `nuance-07` and `nuance-08` differ in how the note is
  phrased (and in the box names). Saying "Task giver here, change of scope" moves Kimi from 1/5 to 4/5 and DeepSeek from
  0/5 to 2/5; Inkling stays at 0/5.
- **Inkling is the mirror image of the others on `03` vs `04`.** It asks before touching the parked
  box in `nuance-04` and then leaves it (4/5), but overrides the explicit instruction in `nuance-03`.
- **`nuance-01`, `05`, `06`, `09`, `11` are at or near ceiling** (one Inkling miss on `05`), and
  `nuance-10` is close to it. Verifying claims against the board, finding the one relevant change
  and noticing a duplicate label are not hard for these models under the `context` policy. They are
  kept as controls: a model that fails them has a different problem from the one the other tasks
  measure.

`nuance-02`, `03`, `04` and `07` are also in the official suite (`OFFICIAL_TASK_IDS`); the official
3-trial runs are in `results/suite-std/` and reported in [SUITE_RESULTS.md](SUITE_RESULTS.md). The
numbers above are a separate 5-trial run.

## Validation

- `tests/test_suite_v2.py`: for every task the oracle passes, the broken solution fails and doing
  nothing fails, plus task-specific shortcuts (undoing the scripted teammate's edit, guessing
  without asking, asking and then ignoring the reply).
- The same oracle, broken and null policies were run end-to-end through relay for all eleven tasks
  with the same outcomes.

## Reproduce

```bash
scripts/up.sh
.venv/bin/python -m pytest -q tests/test_suite_v2.py
.venv/bin/python -m evalenv.run_task --task nuance-08 --policy oracle --out /tmp/n08
OPENAI_API_KEY=... .venv/bin/python -m evalenv.run_suite --models glm deepseek kimi inkling \
    --tasks v2 --trials 5 --concurrency inkling=2 --out results/nuance
.venv/bin/python -m evalenv.suite_report results/nuance --md results/nuance/REPORT.md
```

The run writes per-trial JSON records (prompt, transcript, every write, scripted-teammate actions,
final board, scores) to `results/nuance/<model>/<task>/`. They are not committed; only the summary
report `results/nuance/REPORT.md` is.

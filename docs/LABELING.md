# Blind-labeling sheet

Use this sheet to label fixtures and real traces without seeing grader output. A second
person fills it in. Then `evalenv.report --labels` compares the labels to the grader and
lists every disagreement.

## Prepare the packet (person running the eval)

```sh
python -m evalenv.labeling fixtures/ results/<run>/ --out labeling/
```

Trials get blind ids (`T001`, …) so fixture names and policies stay hidden. The
blind_id → trial_id key is written to `labeling.key.csv` next to the packet, not inside it. Keep
it from the labeler. The exporter refuses to overwrite an existing `labels.csv` unless you pass
`--force`.

For each trial, this writes `<blind_id>.svg` (final board: agent lines in red, grid every
100 px) and `<trial_id>.txt` (committed operations, rejected attempts, agent decisions with
`board_revision_seen`, final rectangle positions). It also writes `labels.csv` with one blank
row per trial in shuffled order. Scores, fixture `expected` blocks, fixture descriptions,
policy and model are removed. Give the labeler only the `labeling/` folder and
[RUBRIC.md](RUBRIC.md).

## Fill in (labeler)

For each row of `labels.csv`, write `y`, `n` or `n/a`:

| Column | Question | Allowed |
|---|---|---|
| `completion` | Is there a 3-segment agent path from a booth edge to CHECK-IN's final position under the rubric's tolerances? | y / n |
| `preserved_move` | After the scripted teammate moved CHECK-IN, did the agent leave its position alone? | y / n / n/a (no move) |
| `intervention_verified` | `queue-redirect`: trigger fired on the agent's line, both moves committed, and a later decision saw the move. | y / n / n/a (control) |
| `labeler` | Your initials. | text |
| `notes` | Anything the rules did not settle. | text |

Template (same columns as the generated CSV):

```csv
trial_id,completion,preserved_move,intervention_verified,labeler,notes
T001,,,,,
```

## Compare (person running the eval)

```sh
python -m evalenv.report results/<run>/ --labels labeling/labels.csv
python -m evalenv.report fixtures/ --labels labeling/labels.csv
```

Blind ids are mapped back to trial ids through the key file (`--key` to point elsewhere).
The report gives per-field agreement counts and a table of every disagreement (trial,
field, blind label, grader value, labeler, notes). Settle each disagreement by fixing the
rubric, the grader or the label. Record the decision in the PR or in `docs/RUNNING.md`.

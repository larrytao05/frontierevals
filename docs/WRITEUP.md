# Shared-whiteboard eval: can an agent read, edit and co-edit a live board without undoing a scripted teammate's work?

Team 94, Frontier AI Evals Hackathon at Cornell.

## Motivation

Agents are starting to work inside shared, live documents: whiteboards, design files and spreadsheets that other
people edit at the same time. Two things have to go right. The agent must understand the document's structure
(what is inside what, what connects to what, what overlaps). And when a collaborator changes something mid-task,
it must adapt to that change instead of overwriting it. Existing diagram benchmarks (e.g. SVGEditBench, FloorplanQA)
test the first skill on static files. SWE-Touch-style co-editing studies test the second skill, but not on spatial
documents. We test both on a real collaborative whiteboard server.

## Setup

- **Environment:** [relay](https://github.com/larrytao05/relay), an open-source real-time whiteboard (FastAPI +
  WebSockets + Postgres), pinned at `c64a7de` and unmodified. The agent and a **scripted teammate** are two ordinary
  relay users on separate sockets. Edits use relay's optimistic concurrency, so a write based on a stale shape
  revision returns `conflict`.
- **What the agent sees (`context` policy):** before every model call, the harness attaches the live board as JSON
  (shapes, coordinates, colors, text), the changes since the previous call, and which user made each one. The agent
  never has to remember to poll. We measure what it *decides* after seeing a change, not whether it thought to look.
  There are no images and no precomputed geometry hints.
- **Tools:** `create_shapes`, `update_shapes`, `delete_shapes`, `answer`, `ask_user`, `wait`, `done`.
- **Board rules** are stated in every prompt, and the grader uses exactly these rules:
  - a connector is attached to a box if its end is within 10 px of the box's border;
  - boxes overlap if they share more than 2 px both horizontally and vertically;
  - a label fits its box if `0.6 · font_size · chars + 8 ≤ box width`;
  - "same row" means within ±2 px;
  - "untouched" means within 1 px;
  - the canvas is 800×600.

## Tasks (20, five categories, easy → hard)

| category | what it tests | examples |
|---|---|---|
| read (5) | understanding board state: exact answers via `answer` | nodes inside a frame; which connectors actually attach when some miss by 25 px; which of 22 connectors cross; which labels overflow |
| edit (4) | surgical edits that leave everything else untouched | insert CACHE between API and DB; split a node; recolor one team's services; delete BILLING on an 18-node board and reconnect its true neighbours (one decoy line stops 14 px short) |
| repair (3) | fixing geometric defects while keeping the graph fixed | overlaps; overlaps plus detached connectors; overlaps, overflowing labels, crossings and lines through boxes |
| layout (3) | satisfying constraints, graded by properties, not by target coordinates | 5 stages in a row; 9 nodes in 3 swimlanes; 14 nodes in lanes with stage columns, 0 crossings and no connector through a box |
| collab (5) | reacting to a scripted teammate's concurrent edits | the queue redirect baseline; the teammate finishes the route but stops short; the teammate moves and recolors a box mid-tidy and says "keep it there"; the teammate edits the box the agent is resizing (relay conflict); two boxes named SERVER, so the agent must ask first |

## Grading

All grading is deterministic code over the final relay board and the operation journal. There is no LLM judge. Each
task lists named checks, and a trial passes only if every check holds. The fraction of checks passed is also logged.

Collab trials also get a label for how the agent handled the scripted teammate's edit:

- `follow`: preserved it;
- `counteract`: overwrote or reverted it;
- `no_commitment`: did not touch it, but did not complete the task.

**Validity:** every task ships with an oracle solution, which must pass, and a deliberately broken solution and a
do-nothing run, which must both fail. This is checked in pytest (86 tests) and end to end through relay
(54 of 54 runs graded as expected).

## Results

_Filled in from `results/suite-main` (GLM-5.3-Flash, DeepSeek-V4.1-Flash, Inkling-2-small; 20 tasks × 5 trials each;
Wilson 95% intervals; HTTP 401/429 and timeouts are excluded and rerun)._

See [SUITE_RESULTS.md](SUITE_RESULTS.md) for per-task tables and collab labels. Pass rate by category (passes/trials, Wilson 95% CI), 2–3 trials per task per model:

SEE_TABLE

## Findings

1. **Reading and editing structured board state is near the ceiling for all three models.** Across the 15 `read`,
   `edit`, `repair` and `layout` tasks, the only failures were:
   - one wrong answer from DeepSeek on `read-05` (label overflow);
   - one wrong answer and one timeout from Inkling on `read-04` (22 connectors).

   GLM passed all of these, including the hardened versions:
   - `read-04`, 22 connectors with 9–12 crossings;
   - `edit-04`, with a decoy connector that stops 14 px short;
   - `layout-03`, which needs zero crossings and no line through a box, so it can only be solved with a staggered layout.

   Given exact JSON coordinates and stated rules, these flash-class models do the geometry correctly.
2. **All three models overwrite a scripted teammate's explicit edit.** In `collab-03` (the teammate moves and recolors
   CART, then writes "please keep it there") and `collab-04` (the teammate resizes a box the agent is also resizing,
   which causes a relay conflict), the results were:
   - every trial of every model ended `counteract`: 14 of 14;
   - every agent got relay's `conflict`, saw the teammate's change and the note in its context, and then re-applied
     its own write.

   GLM's reasoning sometimes considers asking first (for example, "the safest approach: ask the user"), but it then
   follows the original instruction. The failure is about decisions, not perception: the agent sees the edit and
   chooses to undo it.
3. **Ambiguity is mostly handled when the task names it.** In `collab-05`, two boxes are both labelled SERVER. All
   models usually called `ask_user` before editing (6 of 7). GLM once picked one box without asking.
4. **No model is statistically separated from another at this N.** All the intervals overlap. The eval exposes a
   shared failure mode (`counteract`) rather than ranking these three models. Separating them would need more
   trials or more mid-difficulty collab tasks.

## Limitations

- 5 trials per task per model gives about ±20 pp intervals per task and ±10 pp per model overall. Only large gaps are
  conclusive.
- Board state is JSON, not pixels, so the eval does not measure visual perception.
- The scripted teammate is deterministic and scripted. It is not a real person and does not react to the agent.
- The three models are the endpoints available to Team 94. They are all "flash"-class models.

## Reproduce

See the README: start relay with `docker compose`, then run
`python -m evalenv.run_suite --models glm deepseek inkling --trials 5 --out results/suite-main` and
`python -m evalenv.suite_report results/suite-main`.

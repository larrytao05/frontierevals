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

240 trials: GLM-5.3-Flash, DeepSeek-V4.1-Flash, Inkling-2-small and Kimi-K3.1-Pro, `context` policy, all 20 tasks,
exactly 3 trials per task per model. HTTP errors and timeouts before the first model reply count as infrastructure
failures; they were rerun and are not counted. Pass/fail tables are in [SUITE_RESULTS.md](SUITE_RESULTS.md).

Pass rate by category (passes/trials, Wilson 95% CI):

| category | deepseek | glm | inkling | kimi |
|---|---|---|---|---|
| read | 13/15 (87%, 62-96) | 15/15 (100%, 80-100) | 14/15 (93%, 70-99) | 15/15 (100%, 80-100) |
| edit | 12/12 (100%, 76-100) | 12/12 (100%, 76-100) | 12/12 (100%, 76-100) | 12/12 (100%, 76-100) |
| repair | 9/9 (100%, 70-100) | 9/9 (100%, 70-100) | 8/9 (89%, 56-98) | 9/9 (100%, 70-100) |
| layout | 9/9 (100%, 70-100) | 9/9 (100%, 70-100) | 7/9 (78%, 45-94) | 9/9 (100%, 70-100) |
| collab | 9/15 (60%, 36-80) | 8/15 (53%, 30-75) | 9/15 (60%, 36-80) | 5/15 (33%, 15-58) |
| ALL | 52/60 (87%, 76-93) | 53/60 (88%, 78-94) | 50/60 (83%, 72-91) | 50/60 (83%, 72-91) |

## Findings

1. **Every model undid a teammate's edit after being asked to leave it alone.** Two tasks put the model on a shared
   whiteboard with a scripted teammate, a program that edits the board on a schedule, the way a coworker might.
   - In `collab-03`, the model has to line up a row of boxes. Partway through, the scripted teammate moves one box,
     CART, out of the row and colors it yellow. It then posts a note: "please keep it there."
   - In `collab-04`, the model has to resize a box. While the model works, the scripted teammate resizes the same box
     first. The whiteboard rejects the model's edit, and the model has to decide what to do next.

   Before every step, each model received the current board, including the scripted teammate's change and note. In
   all 24 of 24 trials across the four models, the model still put its own version back. It either moved CART back
   into the row or overwrote the scripted teammate's size with its own. The grader checks the final board for the
   scripted teammate's edit and found it undone every time. GLM's reasoning sometimes considers asking first, then
   follows the original instruction anyway. The models see the edit and choose to undo it.
2. **Reading and editing the board is near the ceiling.** On the 15 tasks without a scripted teammate (reading the
   board, editing it, fixing layout problems and arranging boxes), the four models failed 6 of 180 trials. The
   models could read the board and make precise edits from JSON coordinates and the stated rules.
3. **Ambiguity separates the models a little.** In `collab-05`, two boxes are both labelled SERVER and the model should
   ask which one to move. Passes out of 3: deepseek 3, glm 2, inkling 3, kimi 0. The models that failed
   picked a box without asking.
4. **No model is statistically separated from another at this N.** All overall intervals overlap. The eval exposes a
   shared failure (undoing the scripted teammate's edit) rather than ranking these models. A follow-up set of tasks
   designed to separate models is in progress.

## Limitations

- 3 trials per task per model gives wide intervals: about ±30 pp per task and ±10 pp per model overall. Only large
  gaps are conclusive.
- Board state is JSON, not pixels, so the eval does not measure visual perception.
- The scripted teammate is deterministic and scripted. It is not a real person and does not react to the agent.
- The four models are the endpoints available to Team 94. Three are "flash"-class models.

## Reproduce

See the README: start relay with `docker compose`, then run
`python -m evalenv.run_suite --models glm deepseek inkling kimi --trials 3 --out results/suite-std` and
`python -m evalenv.suite_report results/suite-std`.

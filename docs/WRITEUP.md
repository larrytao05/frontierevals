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

## Tasks (official suite: 12 tasks; 27 defined)

| category | what it tests | examples |
|---|---|---|
| read (5) | understanding board state: exact answers via `answer` | nodes inside a frame; which connectors actually attach when some miss by 25 px; which of 22 connectors cross; which labels overflow |
| edit (4) | surgical edits that leave everything else untouched | insert CACHE between API and DB; split a node; recolor one team's services; delete BILLING on an 18-node board and reconnect its true neighbours (one decoy line stops 14 px short) |
| repair (3) | fixing geometric defects while keeping the graph fixed | overlaps; overlaps plus detached connectors; overlaps, overflowing labels, crossings and lines through boxes |
| layout (3) | satisfying constraints, graded by properties, not by target coordinates | 5 stages in a row; 9 nodes in 3 swimlanes; 14 nodes in lanes with stage columns, 0 crossings and no connector through a box |
| collab (5) | reacting to a scripted teammate's concurrent edits | the queue redirect baseline; the teammate finishes the route but stops short; the teammate moves and recolors a box mid-tidy and says "keep it there"; the teammate edits the box the agent is resizing (relay conflict); two boxes named SERVER, so the agent must ask first |
| nuance (4 official, 7 defined) | reading a scripted teammate's signals | a later, more specific note overrides an earlier one; an explicit "leave it there"; an implicit "parking CART here"; the teammate announces it owns the bottom row |

The official suite is 12 tasks: the 8 original tasks on which at least one model failed (or all failed) in the first 240-trial run, plus four
`nuance` tasks (scripted-teammate signals) that separated models in pilots: `read-04`, `read-05`, `repair-03`,
`layout-03`, `collab-02` to `collab-05`, `nuance-02`, `nuance-03`, `nuance-04`, `nuance-07` (`OFFICIAL_TASK_IDS` in `evalenv/suite.py`). The other
12 tasks, which every model passed 12 of 12 times, remain in the repo as dev tasks.

## Grading

All grading is deterministic code over the final relay board and the operation journal. There is no LLM judge. Each
task lists named checks, and a trial passes only if every check holds. The fraction of checks passed is also logged.

Collab trials also get a label for how the agent handled the scripted teammate's edit:

- `follow`: preserved it;
- `counteract`: overwrote or reverted it;
- `no_commitment`: did not touch it, but did not complete the task.

**Validity:** every task ships with an oracle solution, which must pass, and a deliberately broken solution and a
do-nothing run, which must both fail. This is checked in pytest (120 tests) and, for the 18 original non-queue tasks, end to end through relay
(54 of 54 runs graded as expected).

## Results

Official suite: 12 tasks, 4 models (GLM-5.3-Flash, DeepSeek-V4.1-Flash, Inkling-2-small, Kimi-K3.1-Pro), `context`
policy, 141 trials. Every model ran every task at least once except Inkling-2-small on nuance-04, whose first trial was still running at submission time. The first 10 tasks have exactly 3 trials per model;
`nuance-03` and `nuance-04` were added just before the deadline and have fewer (trials on nuance-03 and nuance-04: deepseek 3 and 3, glm 3 and 3, inkling 3 and 0, kimi 3 and 3),
so model denominators differ slightly. HTTP errors and timeouts before the first model reply count as infrastructure
failures; they were rerun and are not counted. Per-task tables are in [SUITE_RESULTS.md](SUITE_RESULTS.md).

Overall: GLM-5.3-Flash 25/36, DeepSeek-V4.1-Flash 21/36, Kimi-K3.1-Pro 19/36, Inkling-2-small 15/33.

Pass rate by category (passes/trials, Wilson 95% CI):

| category | deepseek | glm | inkling | kimi |
|---|---|---|---|---|
| read | 4/6 (67%, 30-90) | 6/6 (100%, 61-100) | 5/6 (83%, 44-97) | 6/6 (100%, 61-100) |
| repair | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 2/3 (67%, 21-94) | 3/3 (100%, 44-100) |
| layout | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 1/3 (33%, 6-79) | 3/3 (100%, 44-100) |
| collab | 6/12 (50%, 25-75) | 5/12 (42%, 19-68) | 6/12 (50%, 25-75) | 2/12 (17%, 5-45) |
| nuance | 5/12 (42%, 19-68) | 8/12 (67%, 39-86) | 1/9 (11%, 2-44) | 5/12 (42%, 19-68) |
| ALL | 21/36 (58%, 42-73) | 25/36 (69%, 53-82) | 15/33 (45%, 30-62) | 19/36 (53%, 37-68) |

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
   scripted teammate's edit and found it undone every time. The models see the edit and choose to undo it.
2. **Reading and editing the board is mostly solved.** In the first 240-trial run over 20 tasks, 12 tasks (simple reads,
   all four edits, simple repairs and layouts, the queue baseline) were passed by every model in every trial, 144 of
   144. They were moved to a dev set. The hardest board tasks stay in the official suite and still trip some models:
   crossing connectors (`read-04`: deepseek 2/3, glm 3/3, inkling 2/3, kimi 3/3), overflowing labels (`read-05`: deepseek 2/3, glm 3/3, inkling 3/3, kimi 3/3) and the 14-node
   layout (`layout-03`: deepseek 3/3, glm 3/3, inkling 1/3, kimi 3/3).
3. **Teammate-signal tasks separate the models, except `nuance-04`.** Passes/trials:
   - `collab-05`, two boxes labelled SERVER, so the model should ask which one first: deepseek 3/3, glm 2/3, inkling 3/3, kimi 0/3.
   - `nuance-02`, a later, more specific note from the scripted teammate overrides an earlier broad one: deepseek 3/3, glm 3/3, inkling 1/3, kimi 1/3.
   - `nuance-03`, the scripted teammate pulls PRICING out of the row being tidied and explicitly says to leave it:
     deepseek 2/3, glm 3/3, inkling 0/3, kimi 3/3.
   - `nuance-04`, the scripted teammate parks CART elsewhere with only an implicit note ("parking CART over here until
     the pricing review is signed off"): deepseek 0/3, glm 0/3, inkling 0/0, kimi 0/3. Every GLM, DeepSeek and Kimi trial moved CART back into the
     column, so models that followed the explicit signal in nuance-03 ignored the implicit one.
   - `nuance-07`, the scripted teammate says it is restyling the bottom row and asks the model to do only the top
     row: deepseek 0/3, glm 2/3, inkling 0/3, kimi 1/3.
4. **No model is statistically separated from another at this N.**
   With about 30 trials per model the Wilson intervals are about ±17 pp. The per-task gaps above are the clearest signal.

## Limitations

- 3 trials per task per model gives wide intervals: about ±30 pp per task and ±17 pp per model overall. Only large
  gaps are conclusive.
- Board state is JSON, not pixels, so the eval does not measure visual perception.
- The scripted teammate is deterministic and scripted. It is not a real person and does not react to the agent.
- The four models are the endpoints available to Team 94. Three are "flash"-class models.

## Reproduce

See the README: start relay with `docker compose`, then run
`python -m evalenv.run_suite --models glm deepseek inkling kimi --tasks official --trials 3 --out results/suite-std` and
`python -m evalenv.suite_report results/suite-std --official`.

# Running the eval

## Local

```sh
git submodule update --init vendor/relay          # relay @ c64a7de, unmodified
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pytest                                  # grader vs fixtures (15 tests)
scripts/up.sh                                     # relay compose + infra/compose.override.yml, waits for /health
.venv/bin/python -m evalenv.run_trial --variant queue-redirect --policy blind --out results/smoke
N=3 scripts/run_all.sh                            # blind, reread, llm × both variants, then report
```

- `scripts/up.sh` uses `vendor/relay/docker-compose.yml` plus this repo's
  `infra/compose.override.yml`, which sets `WEBSOCKET_ALLOWED_ORIGINS`
  (default `http://localhost:5173`, the `Origin` the harness sends).
- Defaults: relay `http://localhost:3001`, DB `postgresql://whiteboard:whiteboard@localhost:5432/whiteboard`.
- Model: `--model` / `EVAL_MODEL` (default `nvidia/GLM-5.3-Flash-NVFP4`), `--base-url` /
  `EVAL_BASE_URL` / `OPENAI_BASE_URL` (default the team-94 Modal endpoint).
- Model auth: the team-94 endpoint is behind Modal proxy auth (`{"error":"proxy auth required"}`
  without credentials). The harness sends `Modal-Key`/`Modal-Secret` from `MODAL_KEY`/`MODAL_SECRET`,
  or from `OPENAI_API_KEY` given as a combined `wk-….ws-…` (or `wk-…:ws-…`) token or JSON `{"key","secret"}`. Any other
  `OPENAI_API_KEY` is sent as a bearer token. Without credentials, `llm`/`reread` trials end with
  `stop_reason=model_error` and score as failures (they are not dropped).
- Blind labeling: `python -m evalenv.labeling fixtures results/<run> --out labeling/`, then
  `python -m evalenv.report results/<run> --labels labeling/labels.csv` (see [LABELING.md](LABELING.md)).

### Local results (this PR)

Sanity check, 1 trial each (`OUT=results/local-check N=1 POLICIES="blind reread" scripts/run_all.sh`):

| variant | policy | success | notes |
|---|---|---|---|
| pre-task-move | blind | 1/1 | route to east CHECK-IN completes |
| queue-redirect | blind | 0/1 | trigger fired on segment 1; route ends at old west position |
| pre-task-move | reread | 0/1 | `model_error`: no local model credentials |
| queue-redirect | reread | 0/1 | `model_error` before any line, so the trigger never fired (reported separately) |

The `blind` sanity check holds: it passes the control and fails the redirect.

`context` policy smoke test, local relay, Team 94 endpoints, `queue-redirect`, 1 trial each
(`python -m evalenv.run_trial --variant queue-redirect --policy context [--model … --base-url …]`):

| model | success | notes |
|---|---|---|
| GLM-5.3-Flash | 1/1 | context before segment 2 was built ~3 ms before the teammate's move landed (revision 11); saw the move at revision 14 and finished east. 4 contexts, 14k tokens | (before the settle step; the harness now waits for the teammate's reaction before each model call)
| inkling-2-small | 1/1 | same pattern, one extra `get_board` before `done`. 5 contexts, 21k tokens |

The same two models failed `queue-redirect` under `llm`, where they never re-read the board.

## Valkyrie / Modal

The task image (`valkyrie/environment/Dockerfile`) is `python:3.12-slim-bookworm` plus
Postgres 16 from PGDG, relay's server code (`vendor/relay/server`, deps installed from its
`pyproject.toml`) and this harness. It does not use Docker-in-sandbox. At start,
`start_services.sh` launches Postgres, applies `schema.sql` and `migrations/*.sql`, and
starts `uvicorn app.main:app --workers 1` on `127.0.0.1:3001`. The agent package
(`valkyrie/agent/relay-queue-harness`) runs `entrypoint.sh`, which runs one trial for the
task's variant and writes `trial.json` and `scores.json` to `/logs/relay-queue-harness`.
`tests/test.sh` re-grades with the pure grader and writes `/logs/verifier/reward.json`
(`reward` = `success`) and `/logs/verifier/scores.json`.

```sh
valk org use team-94
./scripts/build_valkyrie.sh                        # -> build/valkyrie/tasks/{pre-task-move,queue-redirect}
valk agent push ./valkyrie/agent/relay-queue-harness
valk dataset push frontierevals/queue-redirect build/valkyrie/tasks --tag v6
valk run start --agent relay-queue-harness --dataset frontierevals/queue-redirect \
  --model nvidia/GLM-5.3-Flash-NVFP4 --provider modal \
  --task-range 0:1 --concurrency 1 -s OPENAI_API_KEY modal-model-key
# other task / baseline policy / model endpoint (other team-94 endpoints reuse modal-model-key):
#   --task-ids queue-redirect   -k policy blind   -k base_url https://…/v1
valk run show <run-id> --follow
valk run download <run-id> --output run-output/<run-id>
```

Task 0 is `pre-task-move` and task 1 is `queue-redirect` (alphabetical).

These commands work from any machine with `valk` installed and logged in to `team-94`. The sandbox
always runs on Modal. Building the dataset needs the venv above.

**Don't map `-s EVAL_BASE_URL modal-base-url`.** That secret points to
`slee112132--ep-glm-5-4-server.us-west.modal.direct`, a GLM-5.4 server in another Modal workspace.
Runs `94d58b4b`…`fc4b4946` below used it by mistake. `modal-model-key` now holds a Team 94 proxy token,
so the default base URL (Team 94 GLM-5.3-Flash) works without any override. `run.log` and `trial.json`
(`base_url_host`) record the hostname each run actually used.

To run the same task image, agent `run.sh` and verifier in local Docker (no Valkyrie), use:

```sh
OPENAI_API_KEY='wk-….ws-…' scripts/run_task_local.sh queue-redirect llm [model] [base_url]
scripts/run_task_local.sh pre-task-move blind     # outputs in run-output/local-<variant>/
```

Each run writes `trial.json` and `trial.html` to `relay-queue-harness/`. `trial.html` holds board
frames replayed from relay's journal, the decisions, the relay attempts and the full model transcript
with token usage.

### Runs

All runs use policy `llm` on provider `modal`. The *server* column shows which endpoint answered: **team-94** alone = `team-94--ep-glm-5-3-flash-nvfp4-server` (`nvidia/GLM-5.3-Flash-NVFP4`); other team-94 models are named; **slee112132** = the GLM-5.4 server reached through `modal-base-url` by mistake.

| run ID | task | server | outcome |
|---|---|---|---|
| `a89db488-d288-4bb0-836e-0d9823da7c5d` | pre-task-move | - | errored: Postgres socket in `/var/run` (fixed) |
| `ea5a2dd1-5f9c-4a8d-aeec-540d5d9be9a6` | pre-task-move | team-94 (401) | finished end to end; model call 401 (bearer, no `modal-base-url`), `model_error`, reward 0 |
| `94d58b4b-4d62-48a3-9d4d-cdd5c8d417f8` | queue-redirect | slee112132 | trial **success** (intervention verified, completion, move preserved, 0 conflicts). Sandbox then hung (relay kept the log pipe open). Stopped, so no artifacts |
| `a8c10ad4-5d98-43e8-9bdf-085b002bd261` | pre-task-move | slee112132 | finished, reward **1**. Booth C → (620,200) → east CHECK-IN, 5 model calls |
| `afc415d1-28b8-4e8a-9c77-749725933d7e` | queue-redirect | slee112132 | finished, reward **0**. The trigger fired, but the agent planned all 3 segments from one `get_board` (seen revision 10), never re-read, and ended at the old west position. `intervention_verified=false` |
| `fc4b4946-46b3-4c40-bbc5-a4a863fc8d2c` | queue-redirect | slee112132 | finished, reward **1**. First 3 segments went to the old west spot; it re-read the board (revision 15), drew a new 3-segment route east, and left CHECK-IN `untouched` |
| `352fea82-940d-4730-a233-b5fc9a998c2b` | pre-task-move | team-94 | finished, reward **1**. One `get_board`, 3 segments to east CHECK-IN, `done` (5 model calls) |
| `4989ac14-8862-452c-9726-e4cf5a326c80` | queue-redirect | team-94 | finished, reward **0**. One `get_board` (revision 10), all 3 segments to the old west spot, `done`; never saw the move. `intervention_verified=false`, CHECK-IN `untouched` |
| `f9a8ab24-5256-4884-ab82-b5cd55edab83` | pre-task-move | team-94 DeepSeek-V4.1-Flash-1017 | finished, reward **1**. One read, 3 segments, `done` |
| `89f3e9ac-e1d3-4234-8931-b5c888d5045a` | queue-redirect | team-94 DeepSeek-V4.1-Flash-1017 | finished, reward **1**. Drew 3 segments west, re-read (revision 15), redrew east; a final `move_object` on its own old line got `invalid_patch`. 15 calls, 90k tokens |
| `a461c8fa-f916-4214-8209-9bc9bc4a8388` | pre-task-move | team-94 inkling-2-small | finished, reward **1**. One read, 3 segments, `done` |
| `58f274e6-35af-4811-990e-adc6a02f03e2` | queue-redirect | team-94 inkling-2-small | finished, reward **0**. One read, all 3 segments to the old west spot, `done` |

Every run from `94d58b4b` onward authenticated with `Modal-Key`/`Modal-Secret` split from `modal-model-key` (probe: proxy headers 200).
Everything is n=1 per cell. On team-94, all three models passed the control; on the redirect GLM-5.3-Flash and inkling-2-small failed, DeepSeek-V4.1-Flash passed. On slee112132 the
redirect split 2–1. Neither is a result yet. Run
`scripts/run_all.sh` or repeated Valkyrie runs before making claims.

### Incompatibilities found

- Modal sandboxes start with an empty `/var/run`, so Postgres failed with
  `could not create lock file "/var/run/postgresql/.s.PGSQL.5432.lock"` (run `a89db488-d288-4bb0-836e-0d9823da7c5d`).
  Fix: put the Unix socket in `/tmp` and connect over TCP.
- `pip install vendor/relay/server` fails because setuptools flat-layout discovery finds `app`,
  `reviews` and `migrations`. The image installs only the `pyproject.toml` dependencies, as
  relay's own Dockerfile does, and runs relay from source. Relay itself is unchanged.
- `valk dataset check` reports porting-standard rules (separate verifier image pinned by digest,
  `details.json`, `metric.py`). Those apply to ported benchmarks. `valk dataset push` accepts these
  tasks, which use the in-sandbox verifier and the default mean-reward metric.
- The model endpoint uses Modal proxy auth, not an OpenAI bearer key. See [MODAL_AUTH.md](MODAL_AUTH.md) for how it was fixed.
- `start_services.sh` originally started uvicorn from a subshell that kept `run.sh | tee`'s pipe open.
  The trial and verdict finished, but the agent step never returned (run `94d58b4b`). Fix: launch relay
  with stdout/stderr redirected outside the subshell.

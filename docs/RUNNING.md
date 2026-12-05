# Running the eval

## Local

```sh
git submodule update --init vendor/relay          # relay @ c64a7de, unmodified
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pytest                                  # grader vs fixtures (14 tests)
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
valk dataset push frontierevals/queue-redirect build/valkyrie/tasks --tag v2
valk run start --agent relay-queue-harness --dataset frontierevals/queue-redirect \
  --model nvidia/GLM-5.3-Flash-NVFP4 --provider modal \
  --task-range 0:1 --concurrency 1 -s OPENAI_API_KEY modal-model-key
# other task / baseline policy / model endpoint:
#   --task-ids queue-redirect   -k policy blind   -k base_url https://…/v1
valk run show <run-id> --follow
valk run download <run-id> --output run-output/<run-id>
```

Task 0 is `pre-task-move` and task 1 is `queue-redirect` (alphabetical).

### Runs

@RUNS@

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
- The model endpoint uses Modal proxy auth, not an OpenAI bearer key (see above).

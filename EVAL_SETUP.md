# Run an evaluation

Use this guide to configure an agent, run one task in Valkyrie, and inspect its result. Verify current resources with the CLI before running: team members can change shared settings.

## Current setup

- Valkyrie organization: `team-94`.
- Modal workspace and environment: `team-94` / `main`.
- Valkyrie sandbox provider: `modal`, mapped to the `modal-credentials` secret.
- Model credential: Valkyrie secret `modal-model-key`, passed to an agent as `OPENAI_API_KEY`.
- Model: `nvidia/GLM-5.3-Flash-NVFP4`.
- OpenAI-compatible base URL: `https://team-94--ep-glm-5-3-flash-nvfp4-server.us-west.modal.direct/v1`.
- On December 5, 2026, the organization had agent `mini_swe_agent` and dataset `tb/tb2`. The model API was live. No end-to-end run or agent-to-model connection had been verified.

The Modal workspace has a separate $250 hackathon credit grant. Its applicability to Model API calls has not been confirmed. Modal states that monthly plan credits do not cover Model API usage; check grant terms and billing before assuming model calls are covered.

## 1. Check access and resources

```sh
valk login                       # if not already signed in
valk org list                    # team-94 should have a star
valk org use team-94             # if another organization is active
valk provider list               # modal should map to modal-credentials
valk agent list
valk benchmark list
valk dataset list tb
```

Teammates who were invited must sign in with the invited email address and run `valk org accept team-94`. The CLI is installed with `uv tool install valkyrie-cli`. The local repository's Python environment can be activated with `source .venv/bin/activate` after creating it with `uv venv`.

## 2. Prepare an agent and dataset

An agent must have a Valkyrie `contract.yaml` and an entry point that handles a task. Configure its model name and base URL **inside the task sandbox**; a variable set only in the local shell is not automatically passed to a remote run. Map its API key to `modal-model-key` with the run command below. Never put credential values in repository files.

For the existing `mini_swe_agent`, check its contract and LiteLLM configuration for the correct model-name format and how to supply the base URL. Its connection to the Modal endpoint has not been tested.

Use the existing `tb/tb2` dataset, or publish your own agent and task folders:

```sh
valk agent push ./AGENT_FOLDER
valk dataset push BENCHMARK/DATASET ./TASK_FOLDER
```

Replace the placeholders with real paths and names. See the [agent packaging guide](https://docs.valkyrie.vals.ai/agents/package-an-agent) and [dataset guide](https://docs.valkyrie.vals.ai/benchmarks/datasets) for the required formats.

## 3. Run one task

After configuring and publishing an agent, replace `AGENT_MODEL_NAME` with the model identifier in the format that agent expects:

```sh
valk run start \
  --agent mini_swe_agent \
  --dataset tb/tb2 \
  --model AGENT_MODEL_NAME \
  --provider modal \
  --task-range 0:1 \
  --concurrency 1 \
  -s OPENAI_API_KEY modal-model-key \
  --follow
```

`0:1` selects the first task. Use the actual published agent and dataset names if different. Record the run ID printed by the CLI.

## 4. Inspect the result

```sh
valk run show RUN_ID
valk run download RUN_ID --output ./run-output
```

Confirm the task finished, then compare the saved agent output or trajectory with the grader's result. If it fails, inspect `valk run errors RUN_ID` and `valk run logs RUN_ID`. Expand the task range and concurrency only after the one-task run works.

#!/usr/bin/env bash
# Run one Valkyrie task locally in Docker, the way the Modal sandbox runs it:
#   scripts/run_task_local.sh queue-redirect [policy] [model] [base_url]
# Uses the same task image, agent run.sh and tests/test.sh. Outputs land in run-output/local-<variant>/.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VARIANT="${1:?usage: run_task_local.sh pre-task-move|queue-redirect [policy] [model] [base_url]}"
POLICY="${2:-llm}"
MODEL="${3:-nvidia/GLM-5.3-Flash-NVFP4}"
BASE_URL="${4:-https://team-94--ep-glm-5-3-flash-nvfp4-server.us-west.modal.direct/v1}"
TASK="$ROOT/build/valkyrie/tasks/$VARIANT"
OUT="$ROOT/run-output/local-$VARIANT"

cd "$ROOT"
"$ROOT/scripts/build_valkyrie.sh" >/dev/null
docker build -q -t "frontierevals-task:$VARIANT" "$TASK/environment" >/dev/null
rm -rf "$OUT"
mkdir -p "$OUT"
docker run --rm --tmpfs /var/run -e OPENAI_API_KEY -e MODAL_KEY -e MODAL_SECRET \
  -v "$ROOT/valkyrie/agent/relay-queue-harness:/bundle/relay-queue-harness:ro" \
  -v "$TASK/tests:/tests:ro" -v "$OUT:/logs" \
  "frontierevals-task:$VARIANT" bash -c "
    bash /bundle/relay-queue-harness/run.sh /app/instruction.md '$VARIANT' '$MODEL' '$BASE_URL' '$POLICY'; status=\$?
    [ -f /logs/relay-queue-harness/trial.json ] && bash /tests/test.sh
    chown -R $(id -u):$(id -g) /logs
    exit \$status"
echo "outputs: $OUT (relay-queue-harness/trial.json, trial.html; verifier/reward.json)"

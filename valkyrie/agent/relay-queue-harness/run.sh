#!/usr/bin/env bash
# run.sh PROBLEM_STATEMENT_PATH TASK_ID MODEL BASE_URL POLICY
set -uo pipefail
TASK_ID="$2"; MODEL="$3"; BASE_URL="$4"; POLICY="$5"
OUT=/logs/relay-queue-harness
mkdir -p "$OUT"
VARIANT="$(cat /opt/eval/task_variant 2>/dev/null || true)"
if [ -z "$VARIANT" ]; then
  case "$TASK_ID" in *queue-redirect*) VARIANT=queue-redirect ;; *pre-task-move*) VARIANT=pre-task-move ;; esac
fi
if [ -z "$VARIANT" ]; then
  echo "TaskError: cannot determine variant for task $TASK_ID" > "${VALKYRIE_ERROR_PATH:-/dev/stderr}"; exit 1
fi
echo "task=$TASK_ID variant=$VARIANT policy=$POLICY model=$MODEL base_url=$BASE_URL" | tee "$OUT/run.log"
bash /opt/eval/valkyrie/entrypoint.sh "$VARIANT" "$POLICY" "$MODEL" "$BASE_URL" "$OUT" 2>&1 | tee -a "$OUT/run.log"
status=${PIPESTATUS[0]}
if [ "$status" -ne 0 ]; then
  echo "HarnessError: trial exited with status $status (see run.log)" > "${VALKYRIE_ERROR_PATH:-/dev/stderr}"
fi
exit "$status"

#!/usr/bin/env bash
# entrypoint.sh VARIANT POLICY MODEL BASE_URL OUT_DIR
# Starts Postgres + relay, runs one trial, grades it, writes trial.json and scores.json.
set -uo pipefail
VARIANT="$1"; POLICY="$2"; MODEL="$3"; BASE_URL="$4"; OUT="$5"
mkdir -p "$OUT"
export LOG_DIR="$OUT/services"
bash /opt/eval/valkyrie/start_services.sh || { echo "service startup failed" >&2; exit 1; }
cd /opt/eval
RELAY_ARGS=(--relay-url http://127.0.0.1:3001 --db-url postgresql://whiteboard:whiteboard@127.0.0.1:5432/whiteboard)
case "$VARIANT" in
  read-*|edit-*|repair-*|layout-*|collab-*|nuance-*)
    /opt/eval/.venv/bin/python -m evalenv.run_task --task "$VARIANT" --policy "$POLICY" --model "$MODEL" \
      --base-url "$BASE_URL" "${RELAY_ARGS[@]}" --out "$OUT/trial.json" ;;
  *)
    /opt/eval/.venv/bin/python -m evalenv.run_trial --variant "$VARIANT" --policy "$POLICY" --model "$MODEL" \
      --base-url "$BASE_URL" "${RELAY_ARGS[@]}" --out "$OUT/trial.json" ;;
esac
status=$?
if [ -f "$OUT/trial.json" ]; then
  /opt/eval/.venv/bin/python -m evalenv.verify "$OUT/trial.json" --scores "$OUT/scores.json" --quiet
fi
exit $status

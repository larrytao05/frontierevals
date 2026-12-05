#!/usr/bin/env bash
# One-command local reproduction: start relay, run N trials per variant for each policy,
# then print the report. Usage: N=5 POLICIES="blind reread llm" VARIANTS="pre-task-move queue-redirect" scripts/run_all.sh
# (blind only has routes for pre-task-move and queue-redirect)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
N="${N:-3}"
POLICIES="${POLICIES:-blind reread llm}"
VARIANTS="${VARIANTS:-pre-task-move queue-redirect}"
OUT="${OUT:-results/$(date +%Y%m%dT%H%M%S)}"
PY="${PYTHON:-$ROOT/.venv/bin/python}"

if [ ! -x "$PY" ]; then
  python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt
fi
"$ROOT/scripts/up.sh"
mkdir -p "$OUT"

if [[ " $POLICIES " =~ " llm " || " $POLICIES " =~ " reread " || " $POLICIES " =~ " context " ]] && [ -z "${OPENAI_API_KEY:-}" ]; then
  echo "warning: OPENAI_API_KEY is not set; llm/reread/context trials will record model_error" >&2
fi

for policy in $POLICIES; do
  for variant in $VARIANTS; do
    for i in $(seq 1 "$N"); do
      echo "== $policy / $variant / $i"
      "$PY" -m evalenv.run_trial --variant "$variant" --policy "$policy" --out "$OUT/$policy" \
        || echo "trial failed: $policy $variant $i" >&2
    done
  done
done

"$PY" -m evalenv.report "$OUT" --json "$OUT/report.json" | tee "$OUT/report.md"

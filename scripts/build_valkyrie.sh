#!/usr/bin/env bash
# Assemble Valkyrie task folders (one per variant) under build/valkyrie/tasks.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT/build/valkyrie/tasks}"
mkdir -p "$OUT"
git -C "$ROOT" submodule update --init vendor/relay

# SUITE=1 builds the 20-task board suite (read/edit/repair/layout/collab) instead of the queue variants.
# OFFICIAL=1 builds the 10-task official suite (OFFICIAL_TASK_IDS).
if [ "${OFFICIAL:-0}" = 1 ]; then
  VARIANTS="${VARIANTS:-$("$ROOT/.venv/bin/python" -c "from evalenv.suite import OFFICIAL_TASK_IDS; print(' '.join(OFFICIAL_TASK_IDS))")}"
elif [ "${SUITE:-0}" = 1 ]; then
  VARIANTS="${VARIANTS:-$("$ROOT/.venv/bin/python" -c "from evalenv.suite import TASK_IDS; print(' '.join(TASK_IDS))")}"
else
  VARIANTS="${VARIANTS:-$("$ROOT/.venv/bin/python" -c "from evalenv.scenario import VARIANTS; print(' '.join(VARIANTS))")}"
fi
for VARIANT in $VARIANTS; do
  case "$VARIANT" in
    pre-task-move) TIMING="(moves CHECK-IN) before the agent connects (control)" ;;
    queue-redirect) TIMING="(moves CHECK-IN) right after the agent's first booth-anchored line" ;;
    read-*|edit-*|repair-*|layout-*|collab-*|nuance-*) TIMING="" ;;
    *) TIMING="per the variant's steps in scenarios/queue_redirect.yaml" ;;
  esac
  T="$OUT/$VARIANT"
  rm -rf "$T"
  mkdir -p "$T/environment/relay-server" "$T/environment/harness/valkyrie" "$T/tests"
  if [ -z "$TIMING" ]; then
    CAT="${VARIANT%%-*}"
    sed -e "s|@VARIANT@|$VARIANT|g" -e "s|@CATEGORY@|$CAT|g" "$ROOT/valkyrie/task/suite_task.toml.in" > "$T/task.toml"
    "$ROOT/.venv/bin/python" -c "
from evalenv.board import RULES_TEXT
from evalenv.suite import QUEUE_TASKS, load_task
from evalenv.scenario import load_scenario
t = '$VARIANT'
print(load_scenario().prompt_for(QUEUE_TASKS[t]['variant']) if t in QUEUE_TASKS else load_task(t)['prompt'] + '\\n\\n' + RULES_TEXT)" > "$T/instruction.md"
  else
    sed -e "s|@VARIANT@|$VARIANT|g" -e "s|@TIMING@|$TIMING|g" "$ROOT/valkyrie/task/task.toml.in" > "$T/task.toml"
    "$ROOT/.venv/bin/python" -c "from evalenv.scenario import load_scenario; print(load_scenario().prompt_for('$VARIANT'))" > "$T/instruction.md"
  fi
  cp "$ROOT/valkyrie/task/tests/test.sh" "$T/tests/test.sh"
  cp "$ROOT/valkyrie/environment/Dockerfile" "$T/environment/Dockerfile"
  (cd "$ROOT/vendor/relay/server" && tar --exclude=.venv --exclude=__pycache__ --exclude=tests -cf - .) | tar -xf - -C "$T/environment/relay-server"
  cp -r "$ROOT/evalenv" "$ROOT/scenarios" "$ROOT/requirements.txt" "$T/environment/harness/"
  find "$T/environment/harness" -name __pycache__ -prune -exec rm -rf {} +
  cp "$ROOT/valkyrie/environment/"*.sh "$T/environment/harness/valkyrie/"
  echo "$VARIANT" > "$T/environment/harness/task_variant"
done
echo "built $(ls "$OUT" | wc -l) task(s) in $OUT"

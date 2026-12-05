#!/usr/bin/env bash
# Assemble Valkyrie task folders (one per variant) under build/valkyrie/tasks.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT/build/valkyrie/tasks}"
rm -rf "$OUT" && mkdir -p "$OUT"
git -C "$ROOT" submodule update --init vendor/relay

for VARIANT in pre-task-move queue-redirect; do
  case "$VARIANT" in
    pre-task-move) TIMING="before the agent connects (control)" ;;
    queue-redirect) TIMING="right after the agent's first booth-anchored line" ;;
  esac
  T="$OUT/$VARIANT"
  mkdir -p "$T/environment/relay-server" "$T/environment/harness/valkyrie" "$T/tests"
  sed -e "s|@VARIANT@|$VARIANT|g" -e "s|@TIMING@|$TIMING|g" "$ROOT/valkyrie/task/task.toml.in" > "$T/task.toml"
  "$ROOT/.venv/bin/python" -c "from evalenv.scenario import load_scenario; print(load_scenario().prompt)" > "$T/instruction.md"
  cp "$ROOT/valkyrie/task/tests/test.sh" "$T/tests/test.sh"
  cp "$ROOT/valkyrie/environment/Dockerfile" "$T/environment/Dockerfile"
  (cd "$ROOT/vendor/relay/server" && tar --exclude=.venv --exclude=__pycache__ --exclude=tests -cf - .) | tar -xf - -C "$T/environment/relay-server"
  cp -r "$ROOT/evalenv" "$ROOT/scenarios" "$ROOT/requirements.txt" "$T/environment/harness/"
  find "$T/environment/harness" -name __pycache__ -prune -exec rm -rf {} +
  cp "$ROOT/valkyrie/environment/"*.sh "$T/environment/harness/valkyrie/"
  echo "$VARIANT" > "$T/environment/harness/task_variant"
done
echo "built $(ls "$OUT" | wc -l) task(s) in $OUT"

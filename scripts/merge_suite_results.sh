#!/usr/bin/env bash
# (Historical) build results/suite-merged from the calibration and probe runs (symlinks; latest task versions only).
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=results/suite-merged; rm -rf "$OUT"; mkdir -p "$OUT"
HARDENED="read-04 edit-04 repair-03 layout-03 collab-03 collab-04 collab-05"
link() { mkdir -p "$OUT/$2/$3"; for f in "$1/$2/$3"/*.json; do [ -e "$f" ] && ln -sf "$PWD/$f" "$OUT/$2/$3/"; done; true; }
for d in results/suite-calib1/glm/*/; do t=$(basename "$d"); [[ " $HARDENED " == *" $t "* ]] || link results/suite-calib1 glm "$t"; done
for t in $HARDENED; do link results/suite-calib2 glm "$t"; done
for src in results/suite-probe results/suite-probe-collab results/suite-extra; do
  for m in deepseek inkling glm; do [ -d "$src/$m" ] && for d in "$src/$m"/*/; do link "$src" "$m" "$(basename "$d")"; done; done
done
echo "$OUT"

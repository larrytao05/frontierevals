#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
docker compose -p frontierevals-relay \
  -f "$ROOT/vendor/relay/docker-compose.yml" \
  -f "$ROOT/infra/compose.override.yml" \
  down "$@"

#!/usr/bin/env bash
# Start Postgres, apply relay's schema and migrations, and start the relay server on :3001.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export WEBSOCKET_ALLOWED_ORIGINS="${WEBSOCKET_ALLOWED_ORIGINS:-http://localhost:5173}"
RELAY_URL="${RELAY_URL:-http://localhost:3001}"

git -C "$ROOT" submodule update --init vendor/relay
docker compose -p frontierevals-relay \
  -f "$ROOT/vendor/relay/docker-compose.yml" \
  -f "$ROOT/infra/compose.override.yml" \
  up -d --build db db-init server

for _ in $(seq 1 90); do
  if curl -fsS "$RELAY_URL/health" >/dev/null 2>&1; then
    echo "relay healthy at $RELAY_URL (WEBSOCKET_ALLOWED_ORIGINS=$WEBSOCKET_ALLOWED_ORIGINS)"
    exit 0
  fi
  sleep 1
done
echo "relay did not become healthy at $RELAY_URL" >&2
exit 1

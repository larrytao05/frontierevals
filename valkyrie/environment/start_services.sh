#!/usr/bin/env bash
# Start Postgres 16 and the relay server (single uvicorn worker, port 3001). Idempotent.
set -euo pipefail
PGBIN=/usr/lib/postgresql/16/bin
LOG_DIR="${LOG_DIR:-/tmp/eval-services}"
mkdir -p "$LOG_DIR" && chmod 777 "$LOG_DIR"
export WEBSOCKET_ALLOWED_ORIGINS="${WEBSOCKET_ALLOWED_ORIGINS:-http://localhost:5173}"
export DATABASE_URL="${DATABASE_URL:-postgresql://whiteboard:whiteboard@127.0.0.1:5432/whiteboard}"

# Sandboxes may mount a fresh /var/run, so keep the socket in /tmp and talk TCP.
mkdir -p /opt/pgdata && chown -R postgres:postgres /opt/pgdata
if ! su postgres -c "$PGBIN/pg_ctl -D /opt/pgdata status" >/dev/null 2>&1; then
  su postgres -c "$PGBIN/pg_ctl -D /opt/pgdata -l $LOG_DIR/postgres.log -o '-c listen_addresses=127.0.0.1 -c unix_socket_directories=/tmp' -w start" \
    || { tail -20 "$LOG_DIR/postgres.log" >&2; exit 1; }
fi
ADMIN="psql -h 127.0.0.1 -U postgres -v ON_ERROR_STOP=1"
$ADMIN -tc "SELECT 1 FROM pg_roles WHERE rolname='whiteboard'" | grep -q 1 \
  || $ADMIN -c "CREATE ROLE whiteboard LOGIN PASSWORD 'whiteboard'" -c "CREATE DATABASE whiteboard OWNER whiteboard"
psql "$DATABASE_URL" -q -v ON_ERROR_STOP=1 -f /opt/relay/server/schema.sql
for migration in /opt/relay/server/migrations/*.sql; do
  psql "$DATABASE_URL" -q -v ON_ERROR_STOP=1 -f "$migration"
done

if ! curl -fsS http://127.0.0.1:3001/health >/dev/null 2>&1; then
  # Detach fully: no inherited stdout/stderr, or callers piping our output (run.sh | tee) never see EOF.
  (cd /opt/relay/server && exec setsid /opt/eval/.venv/bin/uvicorn app.main:app \
     --host 127.0.0.1 --port 3001 --workers 1) >"$LOG_DIR/relay.log" 2>&1 </dev/null &
fi
for _ in $(seq 1 60); do
  curl -fsS http://127.0.0.1:3001/health >/dev/null 2>&1 && { echo "relay healthy"; exit 0; }
  sleep 1
done
echo "relay failed to start" >&2
tail -50 "$LOG_DIR/relay.log" >&2 || true
exit 1

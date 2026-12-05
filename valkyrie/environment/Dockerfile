# Sandbox image for one queue-redirect eval task: Postgres 16 + relay server + harness.
# Docker-in-sandbox is not assumed; Postgres runs directly in this image.
FROM python:3.12-slim-bookworm

ENV DEBIAN_FRONTEND=noninteractive PIP_NO_CACHE_DIR=1 PYTHONUNBUFFERED=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl gnupg postgresql-common procps \
 && /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y \
 && apt-get install -y --no-install-recommends postgresql-16 \
 && rm -rf /var/lib/apt/lists/*

# Relay server (vendor/relay/server at c64a7de, unmodified) and the harness.
COPY relay-server /opt/relay/server
COPY harness /opt/eval
# Install relay's dependencies the way relay's own Dockerfile does (pyproject only).
RUN python -m venv /opt/eval/.venv \
 && mkdir -p /tmp/relay-deps && cp /opt/relay/server/pyproject.toml /tmp/relay-deps/ \
 && /opt/eval/.venv/bin/pip install /tmp/relay-deps -r /opt/eval/requirements.txt \
 && rm -rf /tmp/relay-deps

# Fresh cluster with relay's credentials; schema + migrations are applied at start.
RUN mkdir -p /opt/pgdata && chown postgres:postgres /opt/pgdata \
 && su postgres -c "/usr/lib/postgresql/16/bin/initdb -D /opt/pgdata -U postgres --auth=trust" \
 && chmod +x /opt/eval/valkyrie/*.sh

WORKDIR /app

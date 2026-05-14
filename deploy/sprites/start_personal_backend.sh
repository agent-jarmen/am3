#!/usr/bin/env bash
# Start the personal Sprite backend stack.
#
# The stack uses the repo's production Compose file with bundled Neo4j enabled.
# The env file lives outside the repo so secrets do not end up in git.

set -euo pipefail

REPO_DIR="${AGENTIC_MEMORY_REPO_DIR:-/srv/agentic-memory}"
ENV_FILE="${AGENTIC_MEMORY_ENV_FILE:-/etc/agentic-memory/am-server.env}"

if [ ! -f "$ENV_FILE" ]; then
  echo "Missing env file: $ENV_FILE" >&2
  exit 2
fi

set -a
# shellcheck disable=SC1090
. "$ENV_FILE"
set +a

if [ -z "${STDB_URI:-}" ] || [ -z "${STDB_BINDINGS_MODULE:-}" ]; then
  echo "STDB_URI and STDB_BINDINGS_MODULE are required for the Sprite backend." >&2
  echo "SpacetimeDB is a first-class Agentic Memory dependency, not an optional pilot service." >&2
  exit 3
fi

cd "$REPO_DIR"

if ! docker info >/dev/null 2>&1; then
  echo "[sprites-start] Starting Docker daemon"
  sudo mkdir -p /var/log/agentic-memory
  sudo nohup dockerd --host=unix:///var/run/docker.sock \
    >/var/log/agentic-memory/dockerd.log 2>&1 &
  for _ in $(seq 1 30); do
    if docker info >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
fi

if ! docker info >/dev/null 2>&1; then
  echo "[sprites-start] Docker daemon is not available" >&2
  sudo tail -80 /var/log/agentic-memory/dockerd.log >&2 || true
  exit 20
fi

if ! command -v spacetime >/dev/null 2>&1; then
  echo "[sprites-start] SpacetimeDB CLI is missing" >&2
  echo "[sprites-start] Run bootstrap again or install with: curl -sSf https://install.spacetimedb.com | sh -s -- --yes" >&2
  exit 21
fi

if ! pgrep -f "spacetime start.*127.0.0.1:3001" >/dev/null 2>&1; then
  echo "[sprites-start] Starting SpacetimeDB on 127.0.0.1:3001"
  sudo mkdir -p /var/log/agentic-memory
  nohup spacetime start --listen-addr 127.0.0.1:3001 \
    >/var/log/agentic-memory/spacetimedb.log 2>&1 &
  sleep 5
fi

if [ ! -f "packages/am-temporal-kg/generated-bindings/index.ts" ]; then
  echo "[sprites-start] Temporal bindings are missing; publish and generate the SpacetimeDB module first." >&2
  echo "[sprites-start] See docs/hosting/SPRITES_PILOT_RUNBOOK.md." >&2
  exit 22
fi

docker compose \
  -f docker-compose.prod.yml \
  --env-file "$ENV_FILE" \
  --profile bundled-neo4j \
  up -d --build

echo "[sprites-start] Waiting for backend health"
for _ in $(seq 1 40); do
  if curl -fsS http://127.0.0.1:8765/health >/dev/null; then
    echo "[sprites-start] Backend is healthy"
    break
  fi
  sleep 3
done

if ! curl -fsS http://127.0.0.1:8765/health >/dev/null; then
  echo "[sprites-start] Backend did not become healthy in time" >&2
  docker compose -f docker-compose.prod.yml --env-file "$ENV_FILE" ps
  exit 10
fi

echo "[sprites-start] Service supervisor is active"
while true; do
  if ! curl -fsS http://127.0.0.1:8765/health >/dev/null; then
    echo "[sprites-start] Backend health check failed; exiting so Sprites can restart the service" >&2
    docker compose -f docker-compose.prod.yml --env-file "$ENV_FILE" ps >&2 || true
    exit 11
  fi
  sleep 30
done

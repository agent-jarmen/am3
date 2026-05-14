#!/usr/bin/env bash
# Validate the personal Sprite backend from inside the Sprite.

set -euo pipefail

ENV_FILE="${AGENTIC_MEMORY_ENV_FILE:-/etc/agentic-memory/am-server.env}"
BASE_URL="${AGENTIC_MEMORY_LOCAL_BASE_URL:-http://127.0.0.1:8765}"

if [ ! -f "$ENV_FILE" ]; then
  echo "Missing env file: $ENV_FILE" >&2
  exit 2
fi

set -a
# shellcheck disable=SC1090
. "$ENV_FILE"
set +a

if [ -z "${AM_SERVER_API_KEYS:-}" ]; then
  echo "AM_SERVER_API_KEYS is empty in $ENV_FILE" >&2
  exit 3
fi

API_KEY="${AM_SERVER_API_KEYS%%,*}"

echo "[sprites-validate] GET /health"
curl -fsS "$BASE_URL/health" | jq .

echo "[sprites-validate] GET /health/onboarding"
curl -fsS "$BASE_URL/health/onboarding" | jq .

echo "[sprites-validate] GET /openclaw/health/detailed"
curl -fsS -H "Authorization: Bearer $API_KEY" "$BASE_URL/openclaw/health/detailed" | jq .

echo "[sprites-validate] GET /metrics"
curl -fsS -H "Authorization: Bearer $API_KEY" "$BASE_URL/metrics" >/dev/null
echo "[sprites-validate] Metrics endpoint is reachable"

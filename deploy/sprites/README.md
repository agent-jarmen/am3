# Sprites Personal Backend Pilot

This directory contains the Sprite-side files for the first Agentic Memory
personal backend pilot.

The pilot is intentionally parallel-first:

- `backend.agentmemorylabs.com` stays on the current GCP VM.
- `personal-backend.agentmemorylabs.com` points at the Sprite-backed backend.
- current Neo4j, SpacetimeDB temporal state, and product-state data are
  migrated into the Sprite before clients are pointed at it.

## Files

- `am-server.env.sprite.example` — environment template for the Sprite runtime.
- `bootstrap_personal_backend.sh` — idempotent host setup inside the Sprite.
- `start_personal_backend.sh` — starts the backend stack.
- `validate_personal_backend.sh` — local loopback health checks from inside the Sprite.

## Runtime Layout

The scripts use these paths inside the Sprite:

- repo checkout: `/srv/agentic-memory`
- runtime env: `/etc/agentic-memory/am-server.env`
- app state: `/var/lib/agentic-memory`
- Neo4j data: Docker volume when Docker is available
- SpacetimeDB: required temporal service on `127.0.0.1:3001`

The first implementation prefers Docker Compose because the repo already has a
production scaffold for `am-server` plus bundled Neo4j. SpacetimeDB is not an
optional add-on in this product; the Sprite pilot must run it and publish the
temporal module before the backend is considered ready.

If Docker is not available in the Sprite, stop and decide whether to use native
packages or a different runtime provider before continuing.

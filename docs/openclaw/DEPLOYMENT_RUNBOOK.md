# OpenClaw Deployment Runbook

This runbook explains how to stand up the Agentic Memory backend that the
OpenClaw plugin uses during the controlled beta phase.

Phase 17 introduces two explicit modes:

- managed hosted beta
  - this runbook's primary path
  - the current GCP VM is the first real target
- self-hosted full stack
  - still supported, but covered by `D:\code\agentic-memory\docs\SETUP_FULL_STACK.md`

The Sprites pilot is a parallel managed-hosted variant for the operator's
personal backend. It uses `personal-backend.agentmemorylabs.com` and keeps
`backend.agentmemorylabs.com` on the current GCP VM until the pilot passes.
See `D:\code\agentic-memory\docs\hosting\SPRITES_PILOT_RUNBOOK.md`.

The managed deployment shape in this phase is intentionally simple:

- one `am-server` instance
- one Neo4j instance
- one shared hosted data plane with strict workspace scoping
- optional hosted-MCP keys
- required SpacetimeDB temporal bridge configuration

This is a bootstrap-stage managed beta scaffold, not a hosted multi-tenant GA architecture.

## Current production shape

Verified on 2026-04-14:

- VM
  - existing GCP VM (`m26-vm`)
- `am-server`
  - direct VM process under `systemd`
- local backend
  - `http://127.0.0.1:8765`
- Neo4j
  - public/shared graph for hosted public MCP: `bolt://127.0.0.1:7687`
  - operator/private graph for allowlisted personal workspaces:
    `bolt://127.0.0.1:7667`
  - from another host on Tailscale (Browser, CLI) for the private graph, use
    `bolt://<vm-tailscale-ip>:7667` — do **not** use that for `NEO4J_URI` when
    `am-server` runs on the same machine
- Cloudflare Tunnel backend hostname
  - `https://backend.agentmemorylabs.com`
- reviewer/public MCP hostname
  - `https://mcp.agentmemorylabs.com`

Use the Docker path below only if Neo4j is reachable from Docker on the VM.

## What This Stack Serves

The OpenClaw plugin talks to `am-server` over the `/openclaw/*` routes that
were built in Phases 12 and 13.

That backend handles:

- session registration
- memory search
- turn ingest
- context resolution
- per-session project activation/deactivation
- authenticated health and metrics

## Files Used In This Runbook

- `D:\code\agentic-memory\docker-compose.prod.yml`
- `D:\code\agentic-memory\.github\workflows\release.yml`

## Prerequisites

- Docker with Compose support
- a checked-out repo revision you intend to run for beta
- at least one valid embedding/extraction provider configuration
- a real operator/admin `AM_SERVER_API_KEYS` value
- an explicit deployment mode env value for the hosted backend

## 1. Create A Production Environment File

Create a local file such as `.env.production` next to the repo checkout.

Minimum example:

```dotenv
NEO4J_USER=neo4j
NEO4J_PASSWORD=replace-with-real-password
NEO4J_URI=bolt://127.0.0.1:7687
NEO4J_OPERATOR_URI=bolt://127.0.0.1:7667
AM_OPERATOR_ACCOUNT_IDS=your-personal-account-id

AM_SERVER_API_KEYS=replace-with-real-rest-key
AGENTIC_MEMORY_DEPLOYMENT_MODE=managed
AGENTIC_MEMORY_HOSTED_BASE_URL=https://backend.agentmemorylabs.com
AM_PUBLIC_BASE_URL=https://mcp.agentmemorylabs.com

# Use at least one provider path that matches the workloads you want.
GOOGLE_API_KEY=replace-with-real-key
# OPENAI_API_KEY=
# GEMINI_API_KEY=

# Optional hosted-MCP surface keys
AM_SERVER_PUBLIC_MCP_API_KEYS=
# Required if you use static public MCP keys instead of OAuth.
# Reviewer/demo users should map to demo accounts, not operator account ids.
AM_SERVER_PUBLIC_MCP_KEY_ACCOUNT_IDS=
AM_SERVER_INTERNAL_MCP_API_KEYS=

# SpacetimeDB temporal bridge wiring is required for managed-hosted readiness.
STDB_URI=http://127.0.0.1:3001
STDB_MODULE_NAME=agentic-memory-temporal
STDB_BINDINGS_MODULE=/srv/agentic-memory/packages/am-temporal-kg/generated-bindings/index.ts

# Optional bind overrides
AM_SERVER_EXTERNAL_PORT=8765
AM_SERVER_BIND_ADDRESS=0.0.0.0
NEO4J_HTTP_BIND_ADDRESS=127.0.0.1
NEO4J_BOLT_BIND_ADDRESS=127.0.0.1
```

Why these values matter:

- `AM_SERVER_API_KEYS`
  - operator/admin bearer key surface for the managed backend
- `AGENTIC_MEMORY_DEPLOYMENT_MODE=managed`
  - makes `/health/onboarding` and auth surfaces identify this backend as the hosted path
- `AGENTIC_MEMORY_HOSTED_BASE_URL`
  - gives setup/doctor/docs one canonical hosted URL to point at
- `AM_PUBLIC_BASE_URL`
  - gives the publication pages and marketplace-facing MCP surfaces one
    canonical public hostname
- provider keys
  - search, ingest, and context resolution can depend on them
- Neo4j credentials
  - `am-server` will not warm its pipelines without a working graph connection
- `NEO4J_URI`
  - for the current direct-VM path with Neo4j on the same VM, use the
    public/shared graph: `bolt://127.0.0.1:7687`
  - only switch to `bolt://host.docker.internal:7687` if `am-server` runs in
    Docker and public/shared Neo4j listens on the host on that port
  - `bolt://<vm-tailscale-ip>:7667` is for **remote** clients on the tailnet
    connecting to your operator/private Neo4j; colocated public `am-server`
    should still use the public/shared loopback target
- `NEO4J_OPERATOR_URI`
  - use `bolt://127.0.0.1:7667` for the private/operator graph
  - only account ids listed in `AM_OPERATOR_ACCOUNT_IDS` route here
  - do not include reviewer/demo OAuth accounts in `AM_OPERATOR_ACCOUNT_IDS`

## 2. Render The Compose File Before You Deploy

Run this first so environment interpolation mistakes are visible before
containers start:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production config
```

If this output looks correct, continue.

Treat that rendered output as sensitive material. `docker compose config`
expands the actual environment values that Compose sees, so API keys and
passwords can appear in the rendered file or terminal output.

## 3. Start The Backend Stack

Current production path on the GCP VM:

```bash
sudo cp deploy/systemd/am-server.env.example /etc/agentic-memory/am-server.env
sudo cp deploy/systemd/am-server.service.example /etc/systemd/system/am-server.service
sudo editor /etc/agentic-memory/am-server.env
sudo editor /etc/systemd/system/am-server.service
sudo systemctl daemon-reload
sudo systemctl enable --now am-server
```

Docker alternative:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build am-server
```

Expected services:

- `am-server`

This managed-hosted path assumes Neo4j is already running on the VM.

If that Neo4j instance is loopback-only on `127.0.0.1` with a custom Bolt port,
do not use the
container path. Run `am-server` directly on the VM process instead so the
backend can use `bolt://127.0.0.1:<bolt-port>`.

For persistent runtime on the current GCP VM, use the checked-in `systemd`
templates after the first manual bring-up succeeds:

- `deploy/systemd/am-server.service.example`
- `deploy/systemd/am-server.env.example`

If you ever need the compose file to provision its own graph too, use the
bundled profile instead:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production --profile bundled-neo4j up -d --build
```

That bundled path should switch `NEO4J_URI` to `bolt://neo4j:7687`.

## 4. Check Health

Basic backend health:

```bash
curl http://127.0.0.1:8765/health
```

Tenant-routing environment check:

```bash
pid=$(systemctl show -p MainPID --value am-server)
sudo tr '\0' '\n' < /proc/$pid/environ \
  | grep -E '^(NEO4J_URI|NEO4J_OPERATOR_URI|AM_OPERATOR_ACCOUNT_IDS)='
```

Expected hosted/public shape:

```text
NEO4J_URI=bolt://127.0.0.1:7687
NEO4J_OPERATOR_URI=bolt://127.0.0.1:7667
AM_OPERATOR_ACCOUNT_IDS=your-personal-account-id
```

Container/listener check:

```bash
docker ps --format '{{.Names}} {{.Ports}}' | grep -E 'agent-memory-labs-public|agentic-memory-neo4j'
sudo ss -ltnp | grep -E ':(7687|7667)\b'
```

Public MCP isolation smoke:

```bash
# Reviewer/demo OAuth account should not see private/operator terms.
# Replace the token with a real reviewer/demo OAuth token.
curl -sS https://mcp.agentmemorylabs.com/mcp-openai/ \
  -H "Authorization: Bearer reviewer-demo-oauth-token" \
  -H "Accept: application/json, text/event-stream" \
  -H "Content-Type: application/json" \
  --data '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search_all_memory","arguments":{"query":"known-private-term","limit":5}}}'

# Your personal/operator OAuth account should route to NEO4J_OPERATOR_URI only
# when its account id is listed in AM_OPERATOR_ACCOUNT_IDS.
curl -sS https://mcp.agentmemorylabs.com/mcp-openai/ \
  -H "Authorization: Bearer personal-oauth-token" \
  -H "Accept: application/json, text/event-stream" \
  -H "Content-Type: application/json" \
  --data '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"search_all_memory","arguments":{"query":"known-private-term","limit":5}}}'
```

Detailed OpenClaw-facing health:

```bash
curl \
  -H "Authorization: Bearer replace-with-real-rest-key" \
  http://127.0.0.1:8765/openclaw/health/detailed
```

Authenticated metrics:

```bash
curl \
  -H "Authorization: Bearer replace-with-real-rest-key" \
  http://127.0.0.1:8765/metrics
```

Whole-stack onboarding contract:

```bash
curl http://127.0.0.1:8765/health/onboarding
```

Current managed-hosted target shape:

- local VM backend
  - `http://127.0.0.1:8765`
- Cloudflare Tunnel backend hostname
  - `https://backend.agentmemorylabs.com`
- reviewer/public MCP hostname
  - `https://mcp.agentmemorylabs.com`

What to look for:

- `server`, `mcp`, `openclaw_memory`, and `openclaw_context_engine` components
  should report sane statuses
- request-id-bearing errors should come back in the shared error envelope if a
  dependency is missing
- `/health/onboarding` should truthfully distinguish:
  - backend merely reachable
  - setup-ready
  - capture-only-ready
  - augment-context-ready

## 5. Install The OpenClaw Plugin

The operator install flow is:

```bash
openclaw plugin install agentic-memory-openclaw
```

Then configure it against the deployed backend:

```bash
openclaw agentic-memory doctor --hosted --backend-url https://backend.agentmemorylabs.com
openclaw agentic-memory setup --hosted --backend-url https://backend.agentmemorylabs.com
```

`doctor` should pass before `setup` is considered the supported path. `setup`
now validates the backend onboarding contract before it writes config.

The setup command should then record:

- backend URL
- API key template or literal value
- workspace identity
- device identity
- agent identity
- selected mode (`capture_only` or `augment_context`)

## 6. Smoke Test The OpenClaw Flow

After setup, validate the operator path from OpenClaw:

```bash
openclaw agentic-memory project status
```

Then exercise the integration with a short session and confirm:

- `/openclaw/session/register` is hit
- `/openclaw/memory/search` returns results
- `/openclaw/memory/ingest-turn` records new turns
- `/openclaw/context/resolve` works when context augmentation is enabled

## 7. Roll Back Safely

To stop the stack:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production down
```

To keep data but restart containers later, keep the named Docker volumes.

To fully reset beta data, remove the named volumes only when you explicitly
intend to wipe:

- `neo4j_data`
- `neo4j_logs`
- `neo4j_plugins`
- `agentic_memory_state`

## Operational Notes

- This compose file keeps Neo4j bound to loopback by default so the graph is
  not exposed broadly unless the operator opts in.
- Hosted-MCP surface keys are optional in this beta scaffold. The OpenClaw REST
  key path is the required one.
- SpacetimeDB temporal settings are required environment variables. A backend
  without a working temporal bridge is not ready for hosted/public retrieval.

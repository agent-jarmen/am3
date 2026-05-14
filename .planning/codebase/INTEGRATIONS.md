# External Integrations

**Verified:** 2026-05-07 for `D:\code\agentic-memory\agentic-memory-obsidian-clone`

## Runtime Services

- **Neo4j**
  - Primary graph store for code, research, conversation, product, and hosted
    memory surfaces.
  - Config is resolved through `src/agentic_memory/config.py` and server
    dependency helpers.
  - Hosted/operator routing also uses `src/am_server/neo4j_routing.py`.

- **SpacetimeDB / temporal graph**
  - Temporal graph package: `packages/am-temporal-kg/`.
  - Runtime bridge: `src/agentic_memory/temporal/bridge.py`.
  - Temporal readiness is reflected in `/health/onboarding` and public MCP
    publication readiness fields.

- **SQLite product state**
  - Product/control-plane state lives behind `src/agentic_memory/product/state.py`.
  - `am-server` publishes component status during startup warm-up.

## AI Providers

- Embedding and extraction providers are configurable through the core config and
  runtime embedding/extraction services.
- The original OpenAI-only code-memory assumptions are historical. Current code
  includes provider abstraction and runtime diagnostics; verify the active env
  before claiming a specific provider is in use.

## HTTP And MCP Surfaces

- **FastAPI backend**
  - Composition root: `src/am_server/app.py`.
  - Public liveness: `GET /health`.
  - Onboarding/readiness truth: `GET /health/onboarding`.
  - Metrics: `GET /metrics` with auth.

- **MCP**
  - Internal MCP app: `src/agentic_memory/server/app.py`.
  - Public MCP app: `src/agentic_memory/server/public_mcp.py`.
  - Mount profiles/auth surfaces: `src/am_server/mcp_profiles.py`.

- **OpenClaw**
  - Plugin package: `packages/am-openclaw/`.
  - Backend routes: `src/am_server/routes/openclaw.py`.
  - Key backend paths include `/openclaw/session/register`,
    `/openclaw/memory/ingest-turn`, `/openclaw/memory/search`,
    `/openclaw/memory/read`, `/openclaw/context/resolve`, and
    `/openclaw/tools/*`.

- **Dashboard / workspace**
  - Frontend package: `packages/am-dashboard/`.
  - Local browser proxy/static shell: `desktop_shell/app.py`.
  - Workspace route module: `src/am_server/routes/workspace.py`.
  - Frontend calls `/api/workspace/*`; do not bypass the desktop shell from the
    browser unless intentionally testing backend auth failures.

## Deployment Assets

- GitHub workflows currently exist for CI, backend release, package release,
  public MCP Cloudflare deployment, and workspace staging.
- Cloudflare public edge assets live under `deploy/cloudflare-public-edge/`.
- Systemd examples live under `deploy/systemd/`.
- Personal backend sprite scripts live under `deploy/sprites/`.

## Configuration Notes

- Python package entrypoints in `pyproject.toml`:
  - `agent-memory = agentic_memory.cli:main`
  - `codememory = agentic_memory.cli:main`
- Coverage is configured for `src/agentic_memory` and `src/am_server`, not only
  legacy `src/codememory`.
- npm root workspace scripts focus on temporal, sync, and OpenClaw packages;
  dashboard-specific checks should be run with `--workspace packages/am-dashboard`.

## Historical Note

Older integration notes that say there is no hosting, no CI, no HTTP auth, or no
dashboard are stale. The repo now has hosted/public MCP work, OpenClaw routes,
OAuth/publication routes, GitHub workflows, and a React dashboard/workspace app.

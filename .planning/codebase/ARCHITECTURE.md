# Architecture

**Verified:** 2026-05-07 for `D:\code\agentic-memory\agentic-memory-obsidian-clone`

Agentic Memory is now a multi-surface memory product, not just the original
`codememory` CLI/MCP package. The core architecture is still graph-backed
retrieval, but the live product surfaces are split across Python MCP tools,
FastAPI HTTP routes, OpenClaw plugin integration, a React dashboard/workspace UI,
and temporal graph packages.

## Current Layers

- **Core memory package**
  - Location: `src/agentic_memory/`
  - Role: CLI, config, ingestion, graph search, research/conversation pipelines,
    temporal bridge, MCP server, public MCP wrapper, and workspace persistence.

- **FastAPI backend / control plane**
  - Location: `src/am_server/`
  - Role: hosted/self-hosted HTTP API, onboarding/health truth surface, public
    publication pages, OAuth/public MCP auth, OpenClaw REST contract, dashboard
    reads, product state, and workspace routes.
  - Composition root: `src/am_server/app.py`.

- **MCP surfaces**
  - Internal/full MCP app: `src/agentic_memory/server/app.py`.
  - Public MCP app: `src/agentic_memory/server/public_mcp.py`.
  - Mounted by `src/am_server/app.py` using profiles from
    `src/am_server/mcp_profiles.py`.

- **Dashboard and workspace shell**
  - React/Vite app: `packages/am-dashboard/`.
  - Local shell/proxy/static host: `desktop_shell/app.py`.
  - Browser UI calls `/api/*`; the desktop shell proxies to backend routes and
    injects backend auth.

- **OpenClaw plugin**
  - Location: `packages/am-openclaw/`.
  - Role: setup/doctor UX, runtime registration, shared-memory capture/search
    tools, and backend client calls.

- **Temporal graph packages**
  - `packages/am-temporal-kg/`: SpacetimeDB schema/reducers/procedures.
  - `packages/am-sync-neo4j/`: sync path between SpacetimeDB and Neo4j.

## Backend Route Shape

`src/am_server/app.py` currently includes these routers:

- `health`: `/health`, `/health/onboarding`, `/metrics`,
  `/health/mcp-surfaces`.
- `research`: research ingest/search REST API.
- `conversation`: conversation ingest/search REST API.
- `search`: cross-module search API.
- `ext`: extension selector payload.
- `openclaw`: OpenClaw session, project, memory, context, and tool routes.
- `dashboard`: dashboard read APIs.
- `product`: product-state and component-status APIs.
- `publication`: public publication/legal/reviewer pages.
- `oauth`: public OAuth metadata, authorize, token, and registration routes.
- `workspace`: workspace notes, boards, graph picker, canvas ingest, and agent
  chat routes.

## Workspace Canvas Flow

1. The browser opens `packages/am-dashboard` directly in Vite dev mode or via
   built static assets served by `desktop_shell/static`.
2. `App.tsx` resolves `?view=workspace&canvas=1` into the workspace canvas
   surface.
3. Workspace UI calls `workspace-api.ts`, which always uses `/api/workspace/*`.
4. `desktop_shell/app.py` proxies those calls to `am-server` route paths such as
   `/workspace/bootstrap`, `/workspace/notes`, and `/workspace/boards`.
5. `src/am_server/routes/workspace.py` calls the workspace store in
   `src/agentic_memory/workspace/store.py`.

## Public / Publication Flow

1. Public MCP traffic reaches `am-server` mounted MCP profiles.
2. `src/am_server/auth.py` resolves bearer/OAuth context by auth surface.
3. `src/am_server/public_mcp_tenant.py` and backend dependencies enforce
   account/workspace routing before public reads/writes.
4. Public publication/legal/reviewer pages are served from
   `src/am_server/routes/publication.py`.
5. `/health/onboarding` remains the practical readiness contract for hosted and
   plugin-facing status; plain `/health` is liveness only.

## Compatibility Boundary

`src/codememory/` still exists and the `codememory` script still points at
`agentic_memory.cli:main`. Treat it as compatibility unless a task explicitly
targets the legacy import path. Current source-of-truth modules are under
`src/agentic_memory/` and `src/am_server/`.

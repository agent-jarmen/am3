# Codebase Structure

**Verified:** 2026-05-07 for `D:\code\agentic-memory\agentic-memory-obsidian-clone`

This map reflects the current checkout. Older phase docs may still mention
`src/codememory` as the primary package; that package still exists as a
compatibility mirror, but current implementation work should start from
`src/agentic_memory`, `src/am_server`, `packages/am-dashboard`, and
`packages/am-openclaw`.

## Runtime Layout

```text
agentic-memory-obsidian-clone/
├── src/
│   ├── agentic_memory/          # Primary Python memory package and MCP tools
│   ├── am_server/               # FastAPI backend / hosted control plane
│   └── codememory/              # Compatibility package retained in build config
├── packages/
│   ├── am-dashboard/            # React/Vite dashboard and workspace canvas UI
│   ├── am-openclaw/             # OpenClaw plugin package
│   ├── am-ext/                  # Browser extension
│   ├── am-proxy/                # Agent conversation capture proxy
│   ├── am-temporal-kg/          # SpacetimeDB temporal graph package
│   ├── am-sync-neo4j/           # Temporal-to-Neo4j sync package
│   └── am-codex-watch/          # Codex rollout watcher package
├── desktop_shell/               # Local shell, dashboard static assets, API proxy
├── deploy/                      # Cloudflare, systemd, and sprite deployment assets
├── tests/                       # Python backend/core test suite
├── .github/workflows/           # CI, releases, public MCP, workspace staging
└── .planning/                   # Active and historical execution/planning docs
```

## Primary Areas

- `src/agentic_memory/cli.py`
  - Current Python CLI entrypoint behind `agent-memory` and legacy `codememory`.
- `src/agentic_memory/server/`
  - MCP server, public MCP wrapper, code/research/conversation/unified search,
    temporal contract handling, reranking, and repo identity helpers.
- `src/agentic_memory/workspace/store.py`
  - Workspace notes, boards, graphable items, history, and canvas persistence.
- `src/am_server/app.py`
  - FastAPI composition root. Mounts internal/public FastMCP surfaces, middleware,
    metrics, OAuth/public auth, and REST routers.
- `src/am_server/routes/`
  - Active REST route modules: `health`, `research`, `conversation`, `search`,
    `ext`, `openclaw`, `dashboard`, `product`, `publication`, `oauth`, and
    `workspace`.
- `desktop_shell/app.py`
  - Local browser shell. Serves built dashboard assets and proxies `/api/*` to
    `am-server`, injecting backend auth where needed.
- `packages/am-dashboard/src/`
  - React dashboard. `App.tsx` resolves dashboard/workspace routes; workspace UI
    lives under `features/workspace/`; shell variants live under `shells/`.
- `packages/am-openclaw/src/`
  - OpenClaw plugin runtime, setup, doctor, backend client, and tool bridge.

## Current Workspace Canvas Files

- `packages/am-dashboard/src/features/workspace/WorkspacePane.tsx`
- `packages/am-dashboard/src/features/workspace/canvas/WorkspaceInfiniteCanvas.tsx`
- `packages/am-dashboard/src/features/workspace/canvas/canvas-document.ts`
- `packages/am-dashboard/src/features/workspace/MarkdownNoteEditor.tsx`
- `packages/am-dashboard/src/features/workspace/workspace-api.ts`
- `packages/am-dashboard/src/features/workspace/workspace-agent.ts`
- `packages/am-dashboard/src/features/workspace/workspace-types.ts`
- `packages/am-dashboard/src/features/workspace/WorkspaceGraphVisualizer.tsx`
- `src/am_server/routes/workspace.py`
- `src/agentic_memory/workspace/store.py`

## Package And Command Reality

- Python distribution name: `agent-memory-labs`.
- Python console scripts:
  - `agent-memory = agentic_memory.cli:main`
  - `codememory = agentic_memory.cli:main` for compatibility.
- npm workspace root: `agentic-memory-workspace`.
- npm workspaces in `package.json`:
  - `packages/am-temporal-kg`
  - `packages/am-sync-neo4j`
  - `packages/am-dashboard`
  - `packages/am-openclaw`
- Additional package directories exist but are not root npm workspaces:
  - `packages/am-ext`
  - `packages/am-proxy`
  - `packages/am-codex-watch`

## Where To Add New Work

- Core memory/search/MCP behavior: start in `src/agentic_memory/`.
- Hosted/backend REST behavior: start in `src/am_server/routes/` and
  `src/am_server/dependencies.py`.
- OpenClaw plugin behavior: start in `packages/am-openclaw/src/`.
- Dashboard or workspace UI behavior: start in `packages/am-dashboard/src/`.
- Local browser shell/proxy behavior: start in `desktop_shell/app.py`.
- Workspace note/board persistence: start in `src/agentic_memory/workspace/`.

## Historical Note

The original 2026-03 codebase map treated `src/codememory` as the main package
and described a smaller CLI/MCP-only product. That is now historical context.
Do not use those old paths as the first edit target unless intentionally
maintaining compatibility.

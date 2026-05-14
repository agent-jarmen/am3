# Workspace Canvas TODO

Date: 2026-04-24
Last audited: 2026-05-07
Repo: `D:\code\agentic-memory\agentic-memory-obsidian-clone`
Branch: `agentic-memory-obsidian-clone`

## Purpose

This TODO is the shared iteration list for turning the current workspace canvas
prototype into a deployable Agentic Memory Workspace surface.

The working product thesis is:

- the workspace is a document-first memory product, not a dashboard widget
- the canvas is a primary working surface, not a card inside an operator panel
- canvas objects must be backed by stable notes, assets, agents, or graph
  references
- graph ingest should be manual and intentional until connector semantics are
  trustworthy

## Current Baseline

### Implemented

- Workspace backend routes for notes, boards, graph views, and manual ingest
- Desktop shell proxy routes under `/api/workspace/*`
- Dashboard `Workspace` view for managing notes, boards, graph lookup, and
  manual ingest
- Dedicated canvas mode opened with URL params:
  `?app=workspace&view=workspace&canvas=1&board=<board_id>`
- First-party `WorkspaceInfiniteCanvas` mount for the selected board
- Manual board snapshot save
- Basic placement of the selected note as a first-party note-card object
- Old-worktree delta audit documented at
  `docs/plans/workspace-canvas-old-worktree-audit.md`
- Canvas-focused routes now bypass the control-plane dashboard shell and render
  the workspace as a full-page canvas app.
- The workspace custom domain can default into canvas mode without requiring
  `?view=workspace&canvas=1`.
- Canvas mode now uses compact chrome, a board/note drawer, and a viewport-owned
  first-party canvas stage instead of a dashboard panel.
- The saved board document uses `engine: "agentic_canvas"` inside the existing
  backend `tldraw_document` compatibility field.
- `workspace-agent.ts` binds the same workspace surface to Agentic Memory or
  OpenClaw agent labels without making `WorkspacePane` vendor-specific.
- Focused verification gates currently pass:
  - `npm run typecheck --workspace packages/am-dashboard`
  - `npm run build --workspace packages/am-dashboard`
  - `npm run test --workspace packages/am-dashboard`
  - `python -m pytest tests/test_workspace_routes.py -q -p no:cacheprovider`
- Pull request:
  `https://github.com/jarmen423/agent-memory-hosted/pull/8`
- Staging deployment is running on `m26-vm` with the dashboard shell and
  backend API in the same compose stack.
- Staging connects to the existing private Neo4j listener on the VM:
  `bolt://host.docker.internal:7667`
- The temporary bundled staging Neo4j container has been stopped and removed.

### Not Production-Ready Yet

- Note cards are first-party rendered cards, but the canvas still needs a
  canvas-native note picker and stronger preview refresh for edited notes.
- Connectors are persisted first-party records, but relation intent editing and
  graph-publish review are still minimal.
- Canvas save is manual; there is no dirty/saved state.
- Manual ingest writes receipts and metadata, but does not yet project curated
  workspace objects into Neo4j.
- The staging URL is now exposed through the Cloudflare Tunnel-backed custom
  domain `https://workspace.agentmemorylabs.com`.
- CI/CD deploy automation exists, but production-quality secret configuration
  and rollback documentation still need to be completed before treating it as a
  hands-off deployment path.

## Next Milestone: Workspace v0

Goal: prove one complete product loop before expanding the feature surface.

The v0 loop is:

1. Create or select a workspace note.
2. Place it as a rich note-backed card on the canvas.
3. Connect it to another note-backed card with an intentional labeled
   connector.
4. Save automatically or with clear dirty/saved feedback.
5. Reopen the board and see the same cards and connectors.
6. Manually publish the board into memory graph records.
7. View the resulting graph neighborhood from the same workspace UI.

## TODO

### 1. Deployment And CI/CD Gate

Do this before further product iteration.

- [x] Rebase or reconstruct the workspace branch from the current `main`
  backend before deploying.
  - The staging app must use the up-to-date `am-server`, auth, product-state,
    Neo4j routing, temporal contract, runtime diagnostics, and database wiring
    from `main`.
  - Do not deploy the older canvas branch backend as the source of truth just
    because it contains the workspace prototype.
  - Treat the workspace/canvas changes as the feature patch that lands on top
    of current `main`, not as an alternate backend fork.
- [x] Choose the staging deployment target for the workspace branch.
  - Preferred shape: one staging URL for the desktop/dashboard shell and API
    path, backed by the same deployable app artifact.
  - Avoid deploying only the static bundle unless the workspace API routes are
    also available from the same environment.
- [x] Decide whether staging should use:
  - hosted `am-server` plus deployed static shell proxy, or
  - a single container/process serving backend plus static dashboard bundle.
- [x] Add CI checks for this branch:
  - `npm ci`
  - `npm run typecheck --workspace packages/am-dashboard`
  - `npm run build --workspace packages/am-dashboard`
  - `npm run test --workspace packages/am-dashboard`
  - `python -m pytest tests/test_workspace_routes.py -q`
- [x] Add a deploy workflow that runs only after the checks pass.
- [x] Add a smoke check against the deployed URL:
  - shell root returns HTML
  - `/api/bootstrap` returns JSON
  - `/api/workspace/bootstrap` returns JSON for `workspace_id=default`
  - dashboard bundle contains the workspace route
- [x] Document required secrets by name only.
  - `WORKSPACE_STAGING_SSH_HOST`
  - `WORKSPACE_STAGING_SSH_USER`
  - `WORKSPACE_STAGING_SSH_PORT`
  - `WORKSPACE_STAGING_SSH_KEY`
  - `WORKSPACE_STAGING_API_KEY`
  - `WORKSPACE_STAGING_NEO4J_URI`
  - `WORKSPACE_STAGING_NEO4J_USER`
  - `WORKSPACE_STAGING_NEO4J_PASSWORD`
  - `WORKSPACE_STAGING_PUBLIC_BASE_URL`
  - `WORKSPACE_STAGING_OPENROUTER_API_KEY`
  - `WORKSPACE_STAGING_OPENROUTER_MODEL`
- [ ] Document rollback procedure.
- [x] Finish GitHub environment secret setup for automatic staging deploys.
- [x] Decide whether to expose staging through a stable private/public hostname
  or keep it SSH-tunnel only while product shape is still changing.
  - Current answer: use the Cloudflare Tunnel-backed custom domain
    `https://workspace.agentmemorylabs.com`.
  - Host port mapping: desktop shell on `127.0.0.1:13030`, backend on
    `127.0.0.1:18765`; the workflow smoke checks the desktop shell port because
    that is what the Cloudflare Tunnel fronts.

Current implementation files:

- `.github/workflows/workspace-staging.yml`
- `Dockerfile.workspace-staging`
- `docker-compose.workspace-staging.yml`

### 2. Canvas-First UI Pass

- [x] Make dedicated canvas mode the dominant surface.
- [x] Replace the large canvas-mode header with compact chrome.
- [x] Move note/board controls into a drawer or floating inspector.
- [x] Show an empty canvas state when no board is selected.
- [x] Show loading and error states inside the canvas surface.
- [ ] Keep workspace dashboard mode for note/board management, not active
  canvas work.

### 3. Note-Backed Canvas Cards

- [x] Add a custom note-card shape or stable card rendering layer.
- [x] Store these fields directly on the canvas object:
  - workspace id
  - project id
  - note id
  - title
  - summary/body preview
  - tags
  - source metadata
- [ ] Support placing any note from a canvas-side picker.
- [x] Support opening the backing note from the card.
- [x] Preserve card identity across save/load.

### 4. Intentional Connectors

- [x] Map canvas arrows into first-class connector records.
- [ ] Require or prompt for connector intent before graph ingest.
- [ ] Store connector fields:
  - source object id
  - target object id
  - relationship label
  - optional rationale
  - maturity or confidence
- [x] Ignore ambiguous drawing artifacts during graph projection.
- [x] Add tests for connector extraction from saved board state.

### 5. Reliable Persistence

- [ ] Add autosave or debounced save.
- [ ] Add dirty/saved/error save indicators.
- [ ] Prevent board switching from silently dropping unsaved changes.
- [x] Add migration guards around saved `tldraw` snapshots.
- [x] Add tests for board save/load round trips.

### 6. Manual Graph Publish

- [ ] Replace the current simple ingest action with a publish dialog.
- [ ] Show which cards and connectors will be published.
- [ ] Let the user exclude draft or ambiguous objects.
- [ ] Project curated note cards and connectors into Neo4j.
- [ ] Refresh the graph neighborhood after publish.
- [ ] Add tests that prove published board objects become queryable graph
  records.

### 7. Multimodal Workspace Objects

Defer until the note-card and connector loop is solid.

- [ ] URL/bookmark cards
- [ ] File/asset cards
- [ ] Agent artifact cards
- [ ] Graph reference cards
- [ ] Image/PDF/audio-backed cards

## Working Rules

- Do not continue broad feature work until the deployment and CI/CD gate exists.
- Keep healthcare experiment dashboards separate from this workspace product.
- Keep durable product notes in this file or neighboring `docs/plans/*` files,
  not only in chat.
- Prefer small vertical slices that prove save/load, graph semantics, and UI
  behavior together.

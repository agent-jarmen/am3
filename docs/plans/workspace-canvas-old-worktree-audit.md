# Workspace Canvas Old Worktree Audit

Date: 2026-04-24
Last audited: 2026-05-07
Status: historical old-worktree audit; do not treat tldraw-specific findings as current implementation truth

Current implementation note:

- this audit captures the older `e21d0d8` tldraw prototype delta
- the live workspace implementation now uses the first-party
  `WorkspaceInfiniteCanvas` and `agentic_canvas` document shape
- keep this file as evidence for why the branch was reconstructed, but use
  `docs/plans/workspace-canvas-implementation-status.md` for current status

Current branch under review:

- Repo: `D:\code\agentic-memory-workspace-canvas-v0`
- Branch: `feature/workspace-canvas-v0`
- Head: `a13b7cb770660830e5056d48990936928474a3cf`

Historical worktree used as source evidence:

- Repo: `D:\code\agentic-memory\agentic-memory-obsidian-clone`
- Branch: `agentic-memory-obsidian-clone`
- Head: `e21d0d86f0a1cf47c0e1c0770eca1dd9a44ffd37`
- Commit: `e21d0d8 add workspace canvas foundation and tldraw board prototype`

## Purpose

This audit records what the older Obsidian-style workspace worktree actually
implemented, how much of that work is already present in the current deployed
workspace branch, and what still needs to be treated as unfinished product work.

The main goal is to avoid two common mistakes:

- treating old planning docs as if they are already shipped behavior
- overwriting current `main` backend work with an older workspace prototype

## Executive Summary

The old worktree is not a separate missing implementation that needs to be
copied wholesale into the current branch. Its core workspace commit has already
been brought forward into `feature/workspace-canvas-v0`.

The current branch differs from the old workspace commit mainly in three ways:

1. It adds deployment/CI staging work for the workspace branch.
2. It carries newer `main` backend changes around OpenClaw, public MCP,
   publication, operator Neo4j routing, diagnostics, and healthcare work.
3. It still exposes the canvas as a constrained dashboard surface rather than
   the primary full-page infinite canvas product.

The next implementation work should therefore build on the current branch, not
return to the old worktree.

## Old Worktree Commit Inventory

The old commit `e21d0d8` added or changed these workspace-related areas.

### Planning And Product Docs

Added:

- `.planning/execution/workspace-canvas-foundation/README.md`
- `.planning/execution/workspace-canvas-foundation/tasks.json`
- `.planning/execution/handoffs/w-workspace-canvas-foundation/WCF-00.md`
- `.planning/execution/handoffs/w-workspace-canvas-foundation/WCF-01.md`
- `.planning/execution/handoffs/w-workspace-canvas-foundation/WCF-02.md`
- `docs/plans/blocksuite-tldraw-spike-plan.md`
- `docs/plans/canvas-vs-whiteboard-decision-memo.md`
- `docs/plans/obsidian-dashboard-agent-plan.md`
- `docs/plans/tldraw-memory-graph-workspace-plan.md`
- `docs/plans/workspace-canvas-api-data-model-spec.md`
- `docs/plans/workspace-canvas-implementation-status.md`

These docs establish the product direction:

- `tldraw` is the primary v1 infinite canvas engine.
- The canvas is a workspace product surface, not a dashboard widget.
- Graph view and canvas are separate modes.
- Draft board state belongs in the workspace asset store.
- Neo4j projection should happen through intentional/manual ingest.
- Connectors must be stable object-to-object relationships before becoming
  graph truth.

### Backend Workspace Store And Routes

Added:

- `src/agentic_memory/workspace/__init__.py`
- `src/agentic_memory/workspace/store.py`
- `src/am_server/routes/workspace.py`
- `tests/test_workspace_routes.py`

Modified:

- `src/am_server/app.py`
- `src/am_server/dependencies.py`
- `src/am_server/models.py`

Implemented capabilities:

- workspace bootstrap
- note create/read/update/list
- note picker for canvas placement
- board create/read/save/list
- graph picker
- board neighborhood route
- note neighborhood route
- lightweight entity neighborhood route
- manual full-board ingest receipt
- manual selection-ingest receipt with object and connector validation

Important limitation:

- manual ingest records receipts and metadata in the workspace store; it does
  not yet project curated board objects into Neo4j.

### Desktop Shell Proxy

Modified:

- `desktop_shell/app.py`
- `desktop_shell/static/index.html`
- bundled files under `desktop_shell/static/assets`

Implemented capabilities:

- proxy coverage for `/api/workspace/bootstrap`
- proxy coverage for workspace notes and boards
- proxy coverage for graph and manual ingest workspace routes
- bundled dashboard shell assets that included the workspace UI at that time

### Dashboard Workspace UI

Added:

- `packages/am-dashboard/src/features/workspace/WorkspacePane.tsx`
- `packages/am-dashboard/src/features/workspace/workspace-api.ts`
- `packages/am-dashboard/src/features/workspace/workspace-types.ts`

Modified:

- `packages/am-dashboard/src/App.tsx`
- `packages/am-dashboard/src/styles.css`
- `packages/am-dashboard/package.json`
- `package-lock.json`

Implemented capabilities:

- workspace studio navigation
- note creation and selection
- board creation and selection
- graph picker search
- graph neighborhood display
- live `tldraw` mount for the selected board
- manual board snapshot save
- selected-note placement onto the canvas
- dedicated canvas URL mode using query params

Known limitations from the old status doc:

- note cards are still generic `tldraw` notes with metadata
- connector mapping is conservative and incomplete
- placement depends on the selected note from the rail
- there is no autosave or dirty/saved indicator
- there are no multimodal board objects yet
- graph ingest does not yet project workspace objects into Neo4j

## Current Branch Comparison

Scoped comparison from old commit `e21d0d8` to current branch head shows:

- `docs/plans/workspace-canvas-todo.md` is newly added in the current branch.
- `package-lock.json` changed only because `packages/am-openclaw` version moved
  from `0.1.1` to `0.1.5`.
- Workspace UI files, workspace store files, workspace route tests, workspace
  route files, planning docs, and handoff docs are otherwise unchanged in the
  scoped workspace comparison.

This means the important old workspace files are already present in the current
workspace branch.

## Main-Branch Drift That Must Be Preserved

The broad full-repo diff is large because `main` moved substantially after the
old workspace commit. That drift includes:

- public MCP and publication work
- OAuth routes and reviewer surface work
- OpenClaw package/runtime changes
- operator Neo4j routing
- temporal retrieval contract changes
- healthcare experiment and dashboard work
- project-scope MCP tooling
- runtime diagnostics and server model additions

Do not treat those files as old-worktree deltas to revert. They are current
backend reality that the workspace app must run on top of.

Workspace-sensitive backend files changed by newer main work include:

- `src/am_server/app.py`
- `src/am_server/dependencies.py`
- `src/am_server/models.py`

The current branch should preserve those newer backend changes while continuing
to mount `workspace.router` and expose the workspace models needed by the
canvas feature.

## Port Status

### Already Ported

- Old workspace planning docs
- Old workspace handoff docs
- Workspace local asset store
- Workspace backend routes
- Workspace API models
- Desktop shell workspace proxy routes
- Dashboard workspace feature files
- `tldraw` dependency and canvas mount
- Workspace route tests

### Ported But Still Prototype-Quality

- Dedicated canvas mode exists, but it is not yet a true full-page product
  surface.
- Board save/load exists, but save is manual and lacks dirty-state feedback.
- Note placement exists, but note-backed card rendering is not first-class.
- Connector persistence depends on raw `tldraw` board state and still needs an
  intentional graph mapping layer.
- Manual ingest exists, but does not yet project curated workspace graph records
  into Neo4j.

### Added After Old Worktree

- `docs/plans/workspace-canvas-todo.md`
- workspace staging workflow and deployment scaffold
- workspace staging Dockerfile and compose file
- private Neo4j staging connection shape
- newer main-branch backend/runtime features

### Missing From The Intended Product

- full-page infinite canvas default route
- compact canvas chrome
- collapsible note/board/graph drawers
- autosave or guarded board switching
- intentional connector editor
- Neo4j projection for curated board objects
- multimodal canvas cards
- production-quality rollback documentation

### Superseded Or Background Context

- `blocksuite-tldraw-spike-plan.md` is comparison/background. Its tldraw-first
  direction has been superseded by the first-party `agentic_canvas`
  implementation.
- Old dashboard framing should not define the final workspace surface. The user
  explicitly wants the canvas to be the product surface, not a small panel.

## Implementation Implications

The safe path is:

1. Keep working in `D:\code\agentic-memory-workspace-canvas-v0`.
2. Do not copy files wholesale from
   `D:\code\agentic-memory\agentic-memory-obsidian-clone`.
3. Preserve current `main` backend changes.
4. Refactor the workspace UI from the current branch into a full-page canvas
   shell.
5. Validate against the live backend/API behavior instead of treating the UI as
   a static-only frontend.

## Next Actions

Immediate next implementation target:

- make dedicated canvas mode the dominant, viewport-filling surface at
  `workspace.agentmemorylabs.com`

After that:

- add clear save state
- strengthen note-backed card identity
- map connector intent deliberately
- project curated board objects into Neo4j through manual publish

## Evidence Commands

Commands used to build this audit:

```powershell
git show --name-status --stat --oneline --find-renames e21d0d8
git diff --name-status e21d0d8..HEAD -- docs/plans .planning/execution/workspace-canvas-foundation .planning/execution/handoffs/w-workspace-canvas-foundation packages/am-dashboard/src src/agentic_memory/workspace src/am_server/routes/workspace.py desktop_shell/app.py desktop_shell/static tests/test_workspace_routes.py package-lock.json packages/am-dashboard/package.json requirements.txt
git diff --stat e21d0d8..db9e12b -- docs/plans .planning/execution/workspace-canvas-foundation .planning/execution/handoffs/w-workspace-canvas-foundation packages/am-dashboard/src src/agentic_memory/workspace src/am_server/routes/workspace.py src/am_server/models.py src/am_server/dependencies.py src/am_server/app.py desktop_shell/app.py tests/test_workspace_routes.py
git log --oneline --decorate --ancestry-path db9e12b..HEAD
```

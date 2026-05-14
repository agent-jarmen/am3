# Workspace Canvas Development Handoff - 2026-04-28

## 2026-05-07 Verification Note

- This handoff is historical. It is still useful for product direction and
  startup commands, but the repo was not clean when W-DOC-04 inspected it.
- Current branch observed: `agentic-memory-obsidian-clone`, ahead of
  `origin/agentic-memory-obsidian-clone` by 5 commits.
- Recent commits observed:
  - `7ce6222 Add workspace graph visualizer widget`
  - `64899eb Add workspace canvas handoff`
  - `b79cf06 Add canvas undo and delete controls`
  - `9d8c8a4 Fix workspace connectors and note editor flow`
  - `91c7753 Replace workspace canvas with owned engine`
- The current dirty tree includes dashboard/source/static asset changes outside
  this documentation task's write scope. Preserve those edits.
- Current workspace files include `workspace-agent.ts` and
  `WorkspaceGraphVisualizer.tsx`, which were not listed in the original handoff.

## Repo And Branch

- Working tree: `D:\code\agentic-memory\agentic-memory-obsidian-clone`
- Branch: `agentic-memory-obsidian-clone`
- Current git state at handoff: clean on 2026-04-28; no longer current as of the
  2026-05-07 verification note above
- Branch position at handoff: ahead of `origin/agentic-memory-obsidian-clone` by
  3 commits on 2026-04-28; no longer current as of the 2026-05-07 verification
  note above

Recent local commits:

```text
b79cf06 Add canvas undo and delete controls
9d8c8a4 Fix workspace connectors and note editor flow
91c7753 Replace workspace canvas with owned engine
```

## Product Direction

This branch is for the Obsidian-style workspace app, not the healthcare
dashboard. The canvas should feel like a real full-page infinite canvas app:
the canvas is the primary surface, with notes, connectors, markdown editing,
and agent interaction layered around it.

Important product decisions already made:

- Do not return to `tldraw` for production canvas behavior until licensing is
  deliberately resolved.
- The current implementation uses a first-party owned canvas engine in React.
- Keep the graph-paper infinite canvas look; avoid the generic whiteboard feel.
- Markdown notes should be first-class documents, not stock sticky notes.
- Any canvas edit users can add should also be undoable and removable.
- The assistant should eventually reason over the live canvas, then later over
  rendered canvas imagery or visual snapshots.

## Current Runtime Shape

The local app has three runtime pieces:

- `am-server`: real backend API on `http://127.0.0.1:8765`
- `desktop_shell`: browser-facing proxy/static shell on `http://127.0.0.1:3030`
- Vite dashboard dev server on `http://127.0.0.1:5173`

Current local dev URL:

```text
http://127.0.0.1:5173/?view=workspace&canvas=1
```

The Vite server proxies `/api/*` to the desktop shell, and the desktop shell
injects backend auth before calling `am-server`. This matters because calling
the backend directly from the browser can fail with missing API key errors.

## Dev Server State At Handoff

At the time this handoff was written, the dev stack was running:

```text
am-server backend:  PID 21652, listening on 0.0.0.0:8765
desktop_shell:      PID 32472, listening on 127.0.0.1:3030
Vite/node:          PID 30412, listening on 127.0.0.1:5173
launcher pwsh PIDs: 31072, 30908, 16968
```

Logs:

```text
D:\code\agentic-memory\agentic-memory-obsidian-clone\.logs\workspace-dev\am-server.log
D:\code\agentic-memory\agentic-memory-obsidian-clone\.logs\workspace-dev\desktop-shell.log
D:\code\agentic-memory\agentic-memory-obsidian-clone\.logs\workspace-dev\vite.log
```

Stop command:

```powershell
Stop-Process -Id 31072,21652,30908,32472,16968,30412
```

If any PID is already gone, rerun with `-ErrorAction SilentlyContinue`.

## Restart Commands

Run from:

```powershell
cd D:\code\agentic-memory\agentic-memory-obsidian-clone
```

Use the parent repo venv and parent `.env`:

```powershell
$repo = "D:\code\agentic-memory\agentic-memory-obsidian-clone"
$root = "D:\code\agentic-memory"
$python = Join-Path $root ".venv-agentic-memory\Scripts\python.exe"
$dotenv = Join-Path $root ".venv-agentic-memory\Scripts\dotenv.exe"
$envFile = Join-Path $root ".env"
$logDir = Join-Path $repo ".logs\workspace-dev"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
```

Start backend:

```powershell
$backendCmd = @"
`$env:PYTHONPATH='$repo\src';
& '$dotenv' -f '$envFile' run -- '$python' -m am_server.server *> '$logDir\am-server.log'
"@
Start-Process -FilePath "pwsh" -ArgumentList "-NoProfile","-ExecutionPolicy","Bypass","-Command",$backendCmd -WorkingDirectory $repo -WindowStyle Hidden
```

Start desktop shell:

```powershell
$desktopCmd = @"
`$env:PYTHONPATH='$repo';
& '$dotenv' -f '$envFile' run -- '$python' -m desktop_shell --backend-url http://127.0.0.1:8765 *> '$logDir\desktop-shell.log'
"@
Start-Process -FilePath "pwsh" -ArgumentList "-NoProfile","-ExecutionPolicy","Bypass","-Command",$desktopCmd -WorkingDirectory $repo -WindowStyle Hidden
```

Start Vite:

```powershell
$viteCmd = @"
npm run dev --workspace packages/am-dashboard *> '$logDir\vite.log'
"@
Start-Process -FilePath "pwsh" -ArgumentList "-NoProfile","-ExecutionPolicy","Bypass","-Command",$viteCmd -WorkingDirectory $repo -WindowStyle Hidden
```

Health checks:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/health
Invoke-RestMethod "http://127.0.0.1:3030/api/workspace/bootstrap?workspace_id=default"
Invoke-WebRequest http://127.0.0.1:5173/
```

## Main Files

Canvas UI:

```text
packages/am-dashboard/src/features/workspace/WorkspacePane.tsx
packages/am-dashboard/src/features/workspace/canvas/WorkspaceInfiniteCanvas.tsx
packages/am-dashboard/src/features/workspace/canvas/canvas-document.ts
packages/am-dashboard/src/styles.css
```

Markdown editor:

```text
packages/am-dashboard/src/features/workspace/MarkdownNoteEditor.tsx
```

Workspace API/client:

```text
packages/am-dashboard/src/features/workspace/workspace-api.ts
desktop_shell/app.py
src/am_server/routes/workspace.py
src/agentic_memory/workspace/store.py
```

Tests:

```text
packages/am-dashboard/src/features/workspace/WorkspacePane.test.tsx
packages/am-dashboard/src/App.test.tsx
```

Durable planning/status docs:

```text
docs/plans/workspace-canvas-implementation-status.md
docs/plans/workspace-canvas-api-data-model-spec.md
docs/plans/tldraw-memory-graph-workspace-plan.md
docs/plans/blocksuite-tldraw-spike-plan.md
.planning/execution/workspace-canvas-foundation/README.md
```

## What Was Just Implemented

### Commit `91c7753`

Replaced the production tldraw dependency with an owned first-party canvas
engine.

Implemented:

- graph-paper infinite canvas surface
- pan/zoom behavior
- custom note-card rendering
- full-page canvas mode
- Vite dev proxy through desktop shell
- static dashboard build into `desktop_shell/static`

### Commit `9d8c8a4`

Fixed core workspace editing flow.

Implemented:

- working connector creation by dragging from one card to another in `Connect`
  mode
- connector persistence into the existing board save contract
- markdown editor flow improvements
- note title derived from first Markdown H1, falling back to `Untitled`
- summary and tags moved out of the dominant editor path

### Commit `b79cf06`

Added undo and deletion support.

Implemented:

- undo stack for canvas content edits
- `Undo` toolbar button
- `Ctrl/Cmd+Z` keyboard shortcut
- selected card deletion
- selected connector deletion
- `Delete` / `Backspace` keyboard shortcuts
- connector selection and selected styling
- card deletion removes attached connectors to avoid dangling saved edges
- regression tests for undo, card delete, connector delete, and save behavior

## Verification Already Run

All of these passed after `b79cf06`:

```powershell
npm run typecheck --workspace packages/am-dashboard
npm run test --workspace packages/am-dashboard
npm run build --workspace packages/am-dashboard
git diff --check
```

Notes:

- `npm run build --workspace packages/am-dashboard` updates
  `desktop_shell/static`.
- Vite reports a large chunk warning for the Markdown editor bundle. This is
  expected right now and not a build failure.

## Current Known Gaps

### 1. Blank Canvas Creation UX

The app can create/select boards, but the first-run flow still needs to feel
more like a native canvas app. The next agent should test the empty state and
make "new blank canvas" obvious and low-friction from the full-page canvas.

### 2. Note Placement Flow

The current `Note` tool places the currently selected or picker-provided note.
This is useful for smoke tests, but the product needs a canvas-native picker or
command palette for adding existing notes and creating new Markdown notes in
place.

### 3. Inline Card Editing

Cards are previews. Double-click/open routes into the full Markdown editor.
The next step is to decide whether the card itself should support lightweight
inline editing, or whether all editing should happen in a side/editor overlay.

### 4. Connector Editing

Connectors can now be created, selected, deleted, saved, and undone. They still
need:

- visible handles
- optional labels
- relation intent editing
- graph-publish review before writing semantic edges

### 5. Autosave / Dirty State

Canvas save is still manual. Add an explicit dirty indicator before autosave,
then consider debounced autosave after the save-state model is visible.

### 6. Agent Canvas Awareness

The agent panel currently sends a structured text summary of the canvas. It
does not send rendered pixels yet. Later work should add screenshot/export
input so a vision-capable model can inspect the actual layout.

### 7. Visual Polish

The owned canvas is functional, but should continue moving toward a polished
infinite-canvas feel:

- better hover/selection affordances
- smoother handles and connector feedback
- more compact tool controls
- less dashboard chrome in the dedicated canvas route
- stronger empty-state affordances

## Suggested Next Task

Start with a UX pass on the full-page canvas empty state and note creation
workflow:

1. Open `http://127.0.0.1:5173/?view=workspace&canvas=1`.
2. Verify the blank/empty-board path.
3. Make the default action obvious: create blank canvas, then add a Markdown
   note directly onto the canvas.
4. Ensure the added note can be undone, selected, deleted, saved, and reopened
   in the Markdown editor.
5. Add/adjust tests in `WorkspacePane.test.tsx`.
6. Run the standard dashboard checks.

## Guardrails For The Next Agent

- Do not work in `D:\code\agentic-memory` for this UI branch unless changing
  shared backend code intentionally.
- Use `D:\code\agentic-memory\agentic-memory-obsidian-clone`.
- Do not reintroduce tldraw into production canvas behavior without resolving
  its production licensing.
- Preserve the desktop shell proxy path. Browser UI should call `/api/*`, not
  the backend directly.
- Use the parent `.env` and `.venv-agentic-memory` for local backend startup.
- Keep durable status updates in repo docs or `.planning`, not only in chat.
- Keep edits beginner-readable with structured docstrings/comments for
  non-trivial code.

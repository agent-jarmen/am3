# Workspace Canvas Implementation Status

Date: 2026-04-28
Repo: `D:\code\agentic-memory\agentic-memory-obsidian-clone`

Last updated: 2026-05-07

## Purpose

This document captures the current implementation plan and status for the
Obsidian-style workspace feature so the project direction is preserved outside
chat history.

The target product shape remains:

- document-first knowledge workspace
- first-party infinite canvas as the primary production canvas engine
- note-backed canvas objects
- manually dragged connectors between stable objects
- manual-first graph ingest into the memory graph system
- separate graph projection / graph view rather than a second editing canvas

## What Is Implemented

### Backend foundation

Files:

- `src/agentic_memory/workspace/store.py`
- `src/am_server/routes/workspace.py`
- `src/am_server/models.py`
- `src/am_server/dependencies.py`
- `src/am_server/app.py`
- `tests/test_workspace_routes.py`

Capabilities:

- workspace bootstrap
- note create/read/update/list
- note picker for "add page to canvas"
- board create/read/save/list
- manual full-board ingest receipt
- manual selection ingest with object and connector validation
- graph picker
- board graph route
- note graph route
- lightweight entity graph route

### Desktop shell proxy

File:

- `desktop_shell/app.py`

Capabilities:

- `/api/workspace/bootstrap`
- `/api/workspace/notes*`
- `/api/workspace/boards*`
- `/api/workspace/graph/*`
- manual ingest proxy routes
- `/api/workspace/canvas/chat` with server-side OpenRouter proxy and local
  fallback

### Dashboard workspace UI

Files:

- `packages/am-dashboard/src/features/workspace/WorkspacePane.tsx`
- `packages/am-dashboard/src/features/workspace/canvas/canvas-document.ts`
- `packages/am-dashboard/src/features/workspace/canvas/WorkspaceInfiniteCanvas.tsx`
- `packages/am-dashboard/src/features/workspace/workspace-agent.ts`
- `packages/am-dashboard/src/features/workspace/workspace-api.ts`
- `packages/am-dashboard/src/features/workspace/workspace-types.ts`
- `packages/am-dashboard/src/App.tsx`
- `packages/am-dashboard/src/styles.css`
- `packages/am-dashboard/package.json`

Capabilities:

- workspace studio view
- shell routing for OpenClaw mode vs first-party workspace mode
- note creation and note selection
- board creation and board selection
- graph picker search
- graph neighborhood display
- live first-party infinite canvas mount for the selected board
- graph-paper canvas surface with custom note-card objects
- space + drag pan behavior and ctrl/cmd + wheel zoom behavior
- first-party `agentic_canvas` document parsing, normalization, serialization,
  and legacy tldraw note-card snapshot conversion
- save current canvas document back into board storage
- place the currently selected note on the canvas as a Markdown-backed card
- undoable canvas content edits for added cards, moved cards, and connectors
- selected card / connector deletion with toolbar and keyboard support
- open selected board in a dedicated canvas-focused tab
- full-viewport canvas mode with floating asset drawer and AI panel
- canvas chat prompt that sends a live text summary of the canvas document to the
  desktop shell
- first-run empty canvas action that creates a persisted board, creates a
  starter Markdown note, places that note on the canvas, and saves the board
  snapshot immediately
- rich Markdown note editor, loaded on demand, backed by the existing note CRUD
  contract
- review-before-apply AI note edit proposals through the desktop shell
- workspace-agent binding metadata that lets the same workspace guts run under
  the Agentic Memory shell or the OpenClaw shell without hard-coding one agent
  identity into `WorkspacePane`

### Git-backed Markdown vault

Files:

- `src/agentic_memory/workspace/store.py`
- `src/am_server/routes/workspace.py`
- `desktop_shell/app.py`

Capabilities:

- notes are mirrored into an Obsidian-style Markdown vault under
  `AM_WORKSPACE_VAULT_ROOT` / `AGENTIC_MEMORY_WORKSPACE_VAULT_ROOT`
- each workspace vault is initialized as its own local git repository
- note create/update/revert writes Markdown and commits the change
- note history and revert routes expose the git-backed safety model to the UI

## Current Product Shape

The current UI is intentionally split into two modes:

### 1. Workspace dashboard mode

Purpose:

- manage notes
- manage boards
- inspect graph state
- perform manual ingest

### 2. Canvas-focused tab

Purpose:

- make the infinite canvas the dominant surface
- reduce dashboard chrome
- keep board-specific actions accessible without forcing the canvas into a card

Current entry point:

- visit the workspace host directly; the custom domain is forced into canvas
  mode
- or open `?app=workspace&view=workspace&canvas=1&board=<board_id>` from the
  dashboard shell
- create a blank canvas or select an existing canvas from the `Assets` drawer

Current implementation note:

- the production editing surface is `WorkspaceInfiniteCanvas`, not tldraw
- persisted board JSON uses `engine: "agentic_canvas"` and `version: 1`
- the backend field is still named `tldraw_document` for compatibility with
  earlier board rows and route models

### 3. Canvas AI panel

Purpose:

- let the assistant reason over the current canvas instead of only the stored
  backend board row
- keep provider keys out of the browser bundle
- keep the canvas usable if the free model router is rate-limited or unavailable

Current model path:

- browser builds a text summary from the live first-party canvas document
- browser posts prompt + summary to `/api/workspace/canvas/chat`
- `desktop_shell` calls OpenRouter with `openrouter/free` when
  `OPENROUTER_API_KEY` is configured
- `desktop_shell` returns a deterministic local fallback when the key is absent
  or OpenRouter fails

Important limitation:

- this is a text decoder over the canvas snapshot, not true image perception yet
- OpenRouter's free router can filter to vision-capable free models when the
  request includes image content, but this implementation is not sending a
  screenshot or visual input yet

## Known Gaps

These are the main gaps between the current prototype and the intended
Obsidian-style experience:

1. Inline editing inside note cards is not implemented yet.
   Current state:
   note cards are canvas previews that open the full Markdown editor in a
   panel/modal.

2. Connector editing is still minimal.
   Current state:
   the first-party canvas now creates and persists directed card-to-card
   connectors by dragging from one card and releasing over another card in
   `Connect` mode. Connectors can be selected, deleted, and restored through
   undo. The next pass should add visible connector handles, labels, relation
   intent editing, and graph-publish review.

3. The Markdown editor still needs a more document-native metadata flow.
   Current state:
   the editor now derives the note title from the first Markdown H1, falls back
   to `Untitled`, removes the separate title field, and moves summary/tags into
   a lower-priority metadata panel. The next pass should decide whether summary
   and tags should become frontmatter, an inspector drawer, or fully inferred
   metadata.

4. No dedicated note picker placement flow inside the canvas.
   Current state:
   placement uses the currently selected note from the side rail. The empty
   state can now create a starter note and canvas together, but choosing from a
   larger document store still needs a canvas-native picker or command palette.

5. No autosave or save-state indicator.
   Current state:
   save is manual through `Save`. Camera movement can update local canvas state,
   but the board is not persisted until the user explicitly saves.

6. No multimodal board objects yet.
   Current state:
   the contract supports them, but the UI only proves note placement and board
   snapshot persistence.

7. No Neo4j projection from manual ingest yet.
   Current state:
   ingest writes receipts and graph-oriented metadata in the workspace store,
   and the local graph routes render from workspace-store note/board metadata,
   but ingest does not yet project curated board slices into Neo4j.

8. Canvas AI does not send rendered canvas pixels yet.
   Current state:
   the assistant sees a structured text summary of the live canvas document.
   A later visual pass should add screenshot capture or exported canvas imagery
   when we need spatial/visual interpretation beyond shape text and counts.

## Next Implementation Order

### Phase A: make the canvas feel like the real product

- keep the separate canvas tab
- collapse the canvas rail further into a drawer or floating inspector
- improve selected-board loading and empty-state transitions

### Phase B: note-backed object model

- keep expanding the first-party note-card object
- add a dedicated canvas note picker / command palette
- add stronger preview refresh when a note is edited after it is already placed

### Phase C: intentional connectors

- map dragged arrows to first-class connector records
- preserve connector intent and user-authored labels
- avoid saving ambiguous connector artifacts

### Phase D: reliable persistence

- add autosave or debounced save
- add "dirty" state indicator
- rename the backend `tldraw_document` compatibility field when the API can
  migrate cleanly

### Phase E: graph integration

- manual ingest dialog with stronger metadata capture
- project curated note cards and connectors into Neo4j
- add graph neighborhood refresh based on published board state

### Phase F: multimodal workspace objects

- asset cards
- bookmarks / URLs
- agent artifacts
- graph references
- PDF/image/audio-backed cards

### Phase G: visual canvas assistant

- add an explicit screenshot/export path for the visible canvas or selected
  region
- send visual input only when the user asks for visual/layout critique or when
  the prompt requires non-textual perception
- keep `openrouter/free` as the default router, but expose model override for
  pinned free VLMs when routing quality is unstable
- store the current text snapshot summary alongside any image input so the
  model has both deterministic board metadata and visual context

## Review Notes

The current branch is directionally correct, but it should still be treated as a
prototype slice rather than a finished feature.

Audit note from 2026-05-07:

- the old React Flow and tldraw-first planning language is historical; current
  code uses a first-party infinite canvas and only keeps tldraw compatibility at
  the persisted API field / legacy snapshot boundary
- `WorkspacePane` is now the shared workspace product surface, while
  `App.tsx` chooses the surrounding OpenClaw or first-party workspace shell
- `workspace-agent.ts` is binding metadata only; it does not create an
  autonomous local agent runtime by itself

The most important technical review concern today is:

- connector persistence now exists in the owned canvas document, but it still
  needs a stronger intentional mapping layer before it should be trusted as
  graph truth

The most important product review concern today is:

- the dashboard and canvas split is now correct, but the dedicated canvas mode
  should become even more canvas-first and less inspector-heavy

## Verification Status

Known manual checks run by the user:

- backend and desktop shell can start locally
- workspace tab can load
- board selection and canvas mount can render
- custom domain is deployed through Cloudflare Tunnel to the staging VM

Latest agent checks run on 2026-05-07:

- `npm run typecheck --workspace packages/am-dashboard`
- `npm run test --workspace packages/am-dashboard`
- `npm run build --workspace packages/am-dashboard`
- `D:\code\agentic-memory\.venv-agentic-memory\Scripts\python.exe -m pytest tests/test_workspace_routes.py -q`
- `git diff --check`

Known blocked or incomplete checks:

- browser/UAT check should be rerun after any layout or hosted routing change
- the Python workspace-route test passed, but pytest emitted a Windows temp
  cleanup `PermissionError` after completion on this machine

Suggested verification commands:

```powershell
cd D:\code\agentic-memory\agentic-memory-obsidian-clone
npm run typecheck --workspace packages/am-dashboard
npm run test --workspace packages/am-dashboard
npm run build --workspace packages/am-dashboard
D:\code\agentic-memory\.venv-agentic-memory\Scripts\python.exe -m pytest desktop_shell/tests/test_app.py -q
```

For backend import correctness in this clone:

```powershell
cd D:\code\agentic-memory\agentic-memory-obsidian-clone
$env:PYTHONPATH="D:\code\agentic-memory\agentic-memory-obsidian-clone\src"
python -c "import am_server; print(am_server.__file__)"
```

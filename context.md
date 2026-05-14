# Agentic Memory — Session Context

> This file captures the current active work stream and important state that future agents should know. It is not a substitute for `AGENTS.md` files — read those first for project conventions.

## Current Active Work Stream

**Canvas UX improvements for the workspace dashboard.** The user is building an Obsidian-style canvas experience inside the Agentic Memory workspace. This is a first-party product surface (not OpenClaw).

### What's been done (latest session)

1. **Floating toggle button fix** — Agent panel toggle was overlapping the "Send message" button. Moved to `top: 48px` and hidden when panel is open.
2. **Inline note editing** — Double-click any note card to edit raw markdown directly on the canvas. Saves via `updateWorkspaceNote` API.
3. **Connector edge dots** — 4 edge dots (top/right/bottom/left) appear on selected/hovered cards. Drag from any dot to another card to create a connection.
4. **Curved bezier connections** — Connections render as cubic bezier curves that land on card edges (not centers), with arrowheads.

### What still needs work

- [ ] Connection creation via edge dots needs real-world testing with actual pointer drag (hard to test via Playwright since it uses PointerEvents, not HTML5 drag).
- [ ] Inline editing title derivation from markdown H1 — verify the `deriveTitleFromMarkdown` flow updates the card title immediately after save.
- [ ] Excalidraw React 19 incompatibility — Draw mode is hidden. If the user wants drawing, either downgrade React, find a compatible Excalidraw version, or replace with a different drawing library.
- [ ] The canvas should support more card types (images, embeds) — currently only `note_card`.
- [ ] Snap-to-grid and multi-select (marquee) are not implemented.

## Architecture Reminders

### Canvas engine is custom DOM, not a library

- `WorkspaceInfiniteCanvas.tsx` — refs + rAF for camera/drag, React for cards/SVG
- Do NOT replace with tldraw, Excalidraw, or similar — the native canvas is intentionally custom
- Excalidraw exists only in Draw mode (`mode="draw"`) as a separate plugin surface

### Two shells, one workspace pane

- `AgenticMemoryWorkspaceShell.tsx` — first-party workspace (what the user is looking at)
- `OpenClawShell.tsx` — OpenClaw companion dashboard
- `WorkspacePane.tsx` — shared guts; canvas mode returns early and ignores `activeTab`

### Data flow for canvas notes

1. Note content lives in `WorkspaceNoteDocument` (fetched via `fetchWorkspaceNotes`)
2. Canvas objects (`CanvasObject`) hold position/size and reference `noteId`
3. `refreshCanvasNoteObject()` syncs title/summary/tags from the note document into the canvas object
4. Inline edits call `updateWorkspaceNote` → updates `data.notes` → re-renders cards with new content

### CSS is global

- `packages/am-dashboard/src/styles.css` is the single source of truth
- Canvas styles are all in this file — no CSS modules
- Palette is locked: cool dark only, violet/teal/amber accents

## Environment State

- **Desktop shell**: `http://127.0.0.1:3030` (serves built assets from `desktop_shell/static/`)
- **Backend**: `https://ladybug-binjk.sprites.app` (proxied via desktop shell)
- **Build**: `cd packages/am-dashboard && npm run build` outputs to `desktop_shell/static/`
- **Vite**: React 19 + Vite 6.4.2
- **Graph**: `react-force-graph-2d` for explore graph view
- **Python venv**: `D:\code\agentic-memory\.venv-agentic-memory`

## Important Files For Canvas Work

```
packages/am-dashboard/src/
  features/workspace/
    WorkspacePane.tsx                          # Hosts canvas, manages tool/selection state
    workspace-api.ts                           # updateWorkspaceNote, createWorkspaceNote
    workspace-types.ts                         # WorkspaceNoteDocument, types
    canvas/
      WorkspaceInfiniteCanvas.tsx              # Canvas engine (the big one)
      canvas-document.ts                       # Document types, refresh helper
    WorkspaceGraphVisualizer.tsx               # Force graph for explore view
  shells/
    AgenticMemoryWorkspaceShell.tsx            # Floating toggles, sidebar, agent panel
  styles.css                                   # All canvas CSS
  App.tsx                                      # Route resolution
```

## Verification Commands

```powershell
# Type check, test, build
cd packages/am-dashboard
npm run typecheck
npm run test
npm run build

# Start backend (from repo root)
$env:PYTHONPATH="D:\code\agentic-memory\agentic-memory-obsidian-clone\src"
.\.venv-agentic-memory\Scripts\dotenv.exe -f .env run -- .\.venv-agentic-memory\Scripts\python.exe -m am_server.server

# Start desktop shell (from repo root)
$env:PYTHONPATH="D:\code\agentic-memory\agentic-memory-obsidian-clone"
.\.venv-agentic-memory\Scripts\dotenv.exe -f .env run -- .\.venv-agentic-memory\Scripts\python.exe -m desktop_shell --backend-url http://127.0.0.1:8765

# Smoke test URLs
http://127.0.0.1:3030/?app=workspace
http://127.0.0.1:3030/?app=workspace&canvas=1
```

## Decisions To Remember

- **Canvas is full-screen only** — the default workspace dashboard shows a locked preview with a "Launch full canvas" CTA. The interactive infinite canvas only renders in `mode="canvas"`.
- **Native canvas ≠ Excalidraw** — do not mix them. Excalidraw is a separate optional plugin.
- **Tool dock uses icon buttons** — text labels were replaced with SVG icons to avoid cutoff in the narrow dock.
- **Drawer is hidden by default** — board drawer opens as an overlay via the "Assets" button, not as a persistent sidebar.
- **Graph view link distance increased** — from 90 → 140 for better label spacing.

## Related Resources

- `packages/am-dashboard/AGENTS.md` — Package-level agent guide (governs this directory)
- `AGENTS.md` (root) — Repo-wide agent guide (cross-cutting concerns)
- `.claude/handoffs/2026-05-06-135023-workspace-ui-refactor.md` — Prior handoff with shell split / UI refactor context
- `docs/WORKSPACE_PRODUCT_GUIDE.md` — Full workspace feature inventory

# Agentic Memory Workspace — Product Guide

## What this is

This workspace is an **Obsidian-inspired** local-first knowledge environment. Like Obsidian, it is built around:

- **Markdown notes** as the atomic unit of knowledge
- **Bidirectional linking** between notes (coming soon)
- **Graph view** to visualize note relationships
- **Infinite canvas** for spatial brainstorming and diagramming
- **Local vault storage** with git-backed history

Unlike Obsidian, this workspace is also a **living memory system** for AI agents. Your notes, canvas diagrams, and graph connections can be ingested into LadybugDB and retrieved by agents during conversations.

---

## Current Feature Inventory

### ✅ Working today

| Feature | How to use it |
|---|---|
| **Explore graph** | Open Workspace view. See a random, colorful sample of your LadybugDB graph. Click repos/projects in the sidebar to scope the view. |
| **Infinite canvas** | Click "Canvas mode" in the explore view, or open any board. Pan (Space+drag or middle-click), zoom (Ctrl+wheel), drag cards. |
| **Note cards on canvas** | Click the "Note" tool in the canvas dock, or double-click empty space. Creates a Markdown-backed note card. |
| **Connect cards** | Select the "Connect" tool, drag from one card to another. Creates a directed edge. |
| **Markdown editor** | Double-click any note card. Full rich-text editor with headings, lists, tables, code blocks. |
| **Agent edit** | In the note editor, type an instruction (e.g. "rewrite this to be shorter") and click "Propose edit". Uses OpenRouter or local fallback. |
| **Git history** | Every note save creates a git commit. In the note editor, see last 6 commits and click "Revert" to restore. |
| **Board save/load** | Canvas state persists as a "board". Click "Save" in the top bar. Boards appear in the Assets drawer. |
| **Scope filtering** | The sidebar shows Repos and Projects from LadybugDB. Click one to filter the explore graph to that boundary. |
| **Canvas shortcuts** | `Delete` / `Backspace` removes selected card/connector. `Ctrl/Cmd+Z` undoes. `Space+drag` pans. |

### ❌ Removed in recent simplification

These features existed but were stripped out when the workspace was refactored from a cluttered studio UI to a graph-first landing page. The code still exists in git history and can be restored:

| Feature | Why it was removed | Restoration path |
|---|---|---|
| **Canvas AI chat panel** | Side chat that answered questions about canvas state | `workspace-api.ts` still has `sendWorkspaceCanvasChat()`; UI was removed from `WorkspacePane.tsx` |
| **Inline note creation form** | A form in the default view to create notes without entering canvas mode | Code exists in `WorkspacePane.tsx` history (~line 580 area); needs to be re-added to explore layout |
| **Inline board creation form** | A form to create boards from the default view | Same as above |
| **Studio rail sidebar** | A left panel showing note list + board list + creation forms | Was the main UI before graph-first redesign. Can be restored as a toggleable drawer |
| **Graph picker search** | A dedicated panel to search graph entities and add them to canvas | `fetchWorkspaceGraphPicker()` still works; UI panel was removed |
| **Manual ingest button** | "Publish" button that ingested a board into the graph | `handleManualIngest()` still exists in `WorkspacePane.tsx`; button was removed from canvas top bar |
| **Board preview viewport** | A decorative preview of board contents before opening full canvas | Removed during simplification |

### 🔧 Missing for full Obsidian parity

These are architectural gaps — they were never built, not removed:

| Feature | Priority | Notes |
|---|---|---|
| **Text cards** (not note-backed) | High | Canvas can only place note cards. Plain text cards (`text_card` kind exists in `canvas-document.ts` but no tool creates them) |
| **Graph reference cards** | High | Cards that reference a graph entity by name (`graph_reference` kind exists but no tool creates them) |
| **Connector labels** | Medium | Connectors have `relationIntent` and `label` fields, but creation always sets empty label. No editing UI. |
| **Multi-select** | Medium | Only single card/connector selection. No box-select or Ctrl+click multi-select. |
| **Card resize** | Medium | Cards are fixed at 340×220. No drag-to-resize handles. |
| **Copy/paste/duplicate cards** | Medium | No clipboard operations for canvas objects. |
| **Zoom buttons** | Low | Only mouse wheel zoom. No +/- buttons. |
| **Backlinks panel** | Medium | No "notes that link to this note" panel. Obsidian's killer feature. |
| **Wiki link syntax `[[Note]]`** | High | No autocomplete when typing `[[` to link to another note. |
| **File explorer sidebar** | Medium | No tree view of notes/boards. Only the Assets drawer in canvas mode. |
| **Tag system** | Medium | Tags are stored on notes but no tag browser, no tag search, no nested tags. |
| **Daily notes** | Low | No automatic daily note creation. |
| **Templates** | Low | No template system for new notes. |

---

## Architecture

### Frontend
- `packages/am-dashboard/src/features/workspace/WorkspacePane.tsx` — main workspace component
- `packages/am-dashboard/src/features/workspace/WorkspaceInfiniteCanvas.tsx` — first-party infinite canvas engine
- `packages/am-dashboard/src/features/workspace/canvas/canvas-document.ts` — canvas data model
- `packages/am-dashboard/src/features/workspace/WorkspaceGraphVisualizer.tsx` — force-directed graph renderer
- `packages/am-dashboard/src/features/workspace/MarkdownNoteEditor.tsx` — rich Markdown editor

### Backend (local)
- `desktop_shell/workspace_routes.py` — FastAPI routes for notes, boards, graph
- `src/agentic_memory/workspace/store.py` — `WorkspaceStore` with local file persistence + LadybugDB enrichment

### Data flow
```
User writes note → Markdown editor → PUT /workspace/notes/{id}
                                → WorkspaceStore saves to JSON
                                → Git commit in workspace vault

User places card on canvas → Canvas engine → board document
                        → PUT /workspace/boards/{id}
                        → WorkspaceStore saves canvas state

User views graph → GET /workspace/graph/explore
              → WorkspaceStore queries LadybugDB
              → Returns nodes + edges
```

---

## How to restore removed features

The simplification commit removed UI but left the backend intact. To restore a feature:

1. **Canvas AI chat**: Re-import `sendWorkspaceCanvasChat` in `WorkspacePane.tsx`. Add a chat toggle button to the canvas top bar. Re-add `canvasChatMessages`, `canvasChatInput` state. The AI panel JSX was ~80 lines.

2. **Inline note/board creation**: The forms were ~60 lines each. They can be added back as a "New note" / "New board" button in the explore view top bar, opening a modal overlay.

3. **Studio rail**: This was the largest removal (~400 lines). It showed note list, board list, creation forms, and selected note details. Can be restored as a toggleable left drawer in the explore view.

4. **Manual ingest button**: Add a "Publish to graph" button in the canvas top bar that calls `handleManualIngest()`.

---

## Obsidian comparison matrix

| Obsidian feature | Our status | Gap |
|---|---|---|
| Markdown editor | ✅ Rich text + source mode | Comparable |
| Vault (local files) | ✅ Git-backed JSON storage | Comparable |
| Graph view | ✅ Force-directed, colored, interactive | Missing local-graph filter, backlinks |
| Canvas | ✅ Pan, zoom, cards, connectors | Missing text cards, labels, multi-select, resize |
| Internal links `[[ ]]` | ❌ Not implemented | Major gap |
| Backlinks panel | ❌ Not implemented | Major gap |
| Tags | ⚠️ Stored but no UI | Medium gap |
| File explorer | ⚠️ Assets drawer only | Medium gap |
| Daily notes | ❌ Not implemented | Low priority |
| Templates | ❌ Not implemented | Low priority |
| Plugins | ❌ Not implemented | Out of scope for now |
| Publish | ❌ Not implemented | Out of scope for now |
| Sync | ❌ Not implemented | Out of scope for now |

---

## Recommended next steps

1. **Text cards** — Add a "Text" tool to the canvas dock that creates plain text cards without a backing note.
2. **Connector labels** — When creating a connection, show a prompt to type a label. Render labels on the SVG line.
3. **Backlinks panel** — Query LadybugDB for `DESCRIBES` / `DEFINES` relationships to the current note and show them in the note editor sidebar.
4. **Wiki links** — In the Markdown editor, add `[[` autocomplete that searches `fetchWorkspaceGraphPicker()`.
5. **Multi-select** — Implement box selection (drag on empty canvas) and Ctrl+click additive selection.

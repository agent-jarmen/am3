# Agent Guide — am-dashboard

## Scope

This file governs `packages/am-dashboard` and all subdirectories. Parent repo guidance from `D:\code\agentic-memory\agentic-memory-obsidian-clone\AGENTS.md` still applies for cross-cutting concerns (backend startup, deployment, publication).

## Architecture at a glance

```
App.tsx → resolves shell by URL → OpenClawShell or AgenticMemoryWorkspaceShell
                                    ↓
                              WorkspacePane (shared guts)
                                    ↓
               notes | boards | canvas | graph picker | graph view
```

- **Two shells, one pane**: `OpenClawShell` and `AgenticMemoryWorkspaceShell` are thin containers. `WorkspacePane` holds the actual workspace logic (~1800 lines). Keep it that way — do not duplicate pane logic into shells.
- **Agent binding**: `workspace-agent.ts` keeps agent identity separate. OpenClaw uses `OPENCLAW_AGENT_BINDING`; the workspace shell uses `AGENTIC_MEMORY_AGENT_BINDING`. If you add chat or agent-facing UI, respect the binding prop.
- **Canvas is a separate mode**: `mode="canvas"` triggers a full-screen render path in `WorkspacePane`. It ignores `activeTab`. All canvas tests use this mode.
- **Draw mode**: `mode="draw"` renders the Excalidraw plugin (`WorkspaceExcalidrawPlugin`). This is an optional drawing surface, not a replacement for the native canvas.

## Design system rules

- **Palette is locked**: cool dark only. `#0c0c10` bg, `#16161c` surface, `#e2e4ea` primary text. Accents: violet `#7b6ba8`, teal `#5eb3a8`, amber `#c9a227`.
- **No browns, no beige, no warm grays**: the old industrial theme was intentionally replaced. Do not reintroduce `#f4b544`, `#f6f3ea`, tan, or brown tones.
- **Paper texture**: `body` has an SVG noise background. Do not add additional background images or gradients.
- **Use CSS custom properties**: all new styles should reference `:root` tokens (`--bg`, `--surface`, `--ink-primary`, `--accent-violet`, etc.). Avoid hardcoding hex values.
- **Graph node colors**: if you change node colors in `WorkspaceGraphVisualizer.tsx`, also update the CSS custom properties in `styles.css` (`--node-board`, `--node-note`, etc.).

## Making changes safely

### WorkspacePane is high-risk

- It is ~1800 lines and contains 12 canvas interaction tests.
- **All tests use `mode="canvas"`**, which hits an early return. This means the non-canvas default mode has **no test coverage**.
- If you modify the canvas mode render path, run `npm run test --workspace am-dashboard`.
- If you modify the non-canvas default mode, smoke-test manually in the browser at `http://127.0.0.1:3030/?app=workspace`.

### Tab system

- `AgenticMemoryWorkspaceShell` passes `activeTab` to `WorkspacePane`.
- `WorkspacePane` default is `activeTab = "all"` — this shows everything and preserves backward compatibility for OpenClaw embedding.
- Valid tab values: `"all"`, `"graph"`, `"notes"`, `"canvas"`, `"boards"`, `"settings"`.
- If you add a new tab, add it to:
  1. `AgenticMemoryWorkspaceShell.tsx` nav items
  2. `WorkspacePane.tsx` `show*` flags and conditional rendering

### CSS changes

- `styles.css` is the single source of truth. Do not add component-level CSS modules.
- The old workspace classes (`workspace-pane`, `workspace-rail`, `workspace-canvas-panel`, etc.) are styled in `styles.css`. If you add new DOM classes in `WorkspacePane`, add corresponding rules in `styles.css`.
- `composes:` does not work in standard CSS — it is a CSS Modules feature. The current rules using `composes: btn;` happen to be ignored by the browser and rely on class ordering. Prefer adding multiple classes in JSX rather than `composes`.

## Build & test checklist

Before claiming a change is done:

```powershell
npm run typecheck --workspace am-dashboard
npm run test --workspace am-dashboard
npm run build --workspace am-dashboard
```

Then smoke-test the built bundle (not just Vite dev):

```powershell
# Restart desktop_shell if needed, then open:
http://127.0.0.1:3030/?app=openclaw
http://127.0.0.1:3030/?app=workspace
http://127.0.0.1:3030/?app=workspace&canvas=1&board=example
http://127.0.0.1:3030/?app=workspace&draw=1
```

## Common pitfalls

- **Do not assume `activeTab` filtering exists for canvas mode**: canvas mode returns early and never checks `activeTab`.
- **Do not break the `all` default**: OpenClawShell embeds `WorkspacePane` without `activeTab`. If you change the default, you will break the OpenClaw workspace view.
- **Do not add tldraw**: the native canvas is custom DOM-based. Excalidraw is available as an optional npm-package plugin (`@excalidraw/excalidraw`) in Draw mode only — do not integrate it into the native canvas engine.
- **Do not edit `desktop_shell/static/assets` directly**: these are build artifacts from `vite build`.
- **Be careful with `window.location` mutations in canvas mode**: the full-canvas exit button and "Launch full canvas" links manipulate query params. Test these manually.

## File responsibilities

| File | Role | Change frequency |
|------|------|-----------------|
| `App.tsx` | Route resolution, shell selection | Rare |
| `OpenClawShell.tsx` | OpenClaw dashboard container | Medium |
| `AgenticMemoryWorkspaceShell.tsx` | Workspace tab bar + agent panel | Medium |
| `WorkspacePane.tsx` | All workspace data + canvas logic | High |
| `WorkspaceGraphVisualizer.tsx` | Force graph rendering | Low |
| `styles.css` | Global design system | Medium |
| `workspace-api.ts` | REST API contracts | Low |
| `workspace-types.ts` | Domain types | Low |

## Canvas Engine (WorkspaceInfiniteCanvas)

The native canvas is a **custom DOM-based infinite canvas**, not Excalidraw or tldraw. React renders cards and an SVG layer; camera transforms and drag interactions are driven by refs + `requestAnimationFrame` for smooth 60fps performance.

### Key files

| File | Role |
|------|------|
| `features/workspace/canvas/WorkspaceInfiniteCanvas.tsx` | Main canvas component — viewport, world, camera, drag state, tools, cards, connectors |
| `features/workspace/canvas/canvas-document.ts` | Canvas document type (`WorkspaceCanvasDocument`), object/connector types, `refreshCanvasNoteObject`, document mutations |
| `features/workspace/WorkspacePane.tsx` | Hosts `WorkspaceInfiniteCanvas` in canvas mode, manages `workspaceCanvasTool`, `selectedCanvasObjectId`, `selectedCanvasConnectorId`, document commit |
| `shells/AgenticMemoryWorkspaceShell.tsx` | Floating toggle buttons for sidebar/agent panel in canvas fullscreen mode |
| `styles.css` | All canvas CSS: `.workspace-canvas-app`, `.workspace-canvas-world`, `.workspace-canvas-card`, `.workspace-canvas-connectors`, `.workspace-canvas-tool-dock`, resize handles, edge dots |

### Tools

Four tools in the left tool dock (icon buttons):

1. **Select** (`"select"`) — click to select cards, drag to move, drag resize handles to resize
2. **Pan** (`"pan"`) — drag to pan the camera; also activated by holding Space
3. **Connect** (`"connect"`) — click a card and drag to another card to create a connector
4. **Note** (`"workspace-note"`) — click on empty canvas to place a new note card

Tool state is `workspaceCanvasTool` in `WorkspacePane`. The canvas receives it as `activeTool` prop.

### Card features

- **Position/Size**: `x, y, w, h` stored on `CanvasObject`. Default size ~260×180. Min size 160×100.
- **Drag**: Pointer capture on card → delta applied via ref transform during drag → committed to document on pointerup.
- **Resize**: 4 corner handles (NW, NE, SW, SE) appear when card is selected and tool is "select". Resize uses `startW/startH/startX/startY` + pointer delta, committed on pointerup.
- **Edge connector dots**: 4 dots (top/right/bottom/left midpoints) appear on hover/selection. Dragging a dot starts a `connect` drag regardless of active tool. Dots are `.workspace-canvas-edge-dot-*`.
- **Inline editing**: Double-clicking a note card enters edit mode — a `<textarea>` overlays the card with the note's raw `body_markdown`. On blur, `onUpdateNote(noteId, body)` is called, which hits `updateWorkspaceNote` API and refreshes `data.notes`. Press Escape to cancel.
- **Content display**: Cards show `title`, `summary`, `markdownPreview` (first lines of body), and `tags`.

### Connections

- Stored in `document.connectors` as `{ id, fromObjectId, toObjectId, relationIntent, label }`.
- **Bezier curves**: Connections render as SVG `<path>` with cubic bezier control points. The `bezierPath()` helper chooses horizontal or vertical dominant direction and offsets control points by `min(dist*0.5, 120)`.
- **Edge-based routing**: `edgePoint()` computes the intersection of a ray from the source center toward the target center with the target card's rectangle boundary. This means arrows land on card edges, not centers.
- **Arrowhead**: SVG marker `url(#workspace-arrow-head)` at the end of each connector path.
- **Selection**: Click a connector path to select it (violet stroke, width 3).
- **Preview**: While dragging a connection, a dashed teal preview path follows the cursor.

### Camera system

- `cameraRef` holds `{ x, y, zoom }`.
- `wheel` handler: Ctrl/Cmd+wheel zooms toward cursor; plain wheel pans.
- `scheduleWorldTransform()` uses `requestAnimationFrame` to apply `translate3d(x, y, 0) scale(zoom)` to `.workspace-canvas-world`.
- `commitCamera()` saves camera to document state (not undoable).

### CSS architecture for canvas

```css
.workspace-canvas-app          /* grid: topbar + stage */
.workspace-canvas-stage        /* relative, contains world + tool dock */
.workspace-canvas-world        /* absolute, transformed by camera */
.workspace-canvas-connectors   /* SVG overlay inside world */
.workspace-canvas-card         /* absolute inside world, transformed by x/y */
.workspace-canvas-tool-dock    /* absolute left, vertically centered */
.workspace-canvas-resize-handle/* 10px purple dots at corners */
.workspace-canvas-edge-dot     /* 12px teal dots at edge midpoints */
.workspace-canvas-card-editor  /* textarea overlay for inline editing */
```

### Known issues

- **Excalidraw React 19 incompatibility**: `@excalidraw/excalidraw` renders blank with React 19. Draw mode (`mode="draw"`) is hidden from the nav but the files (`WorkspaceExcalidrawPlugin.tsx`, `excalidraw-adapter.ts`) still exist. Do not attempt to re-enable without testing against the installed React version.
- **Backend 503s**: `ladybug-binjk.sprites.app` intermittently returns 503 — this is external and does not affect local canvas functionality.
- **Agent panel toggle overlap**: Fixed by moving the floating toggle to `top: 48px` and hiding it when the agent panel is open (CSS sibling selector `.agent-panel:not(.is-collapsed) ~ .canvas-floating-toggle-agent`). The toggle button is now rendered AFTER the agent panel in DOM order so the selector works.

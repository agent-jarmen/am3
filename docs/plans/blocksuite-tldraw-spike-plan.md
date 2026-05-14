# BlockSuite + tldraw Technical Spike Plan

Date: 2026-04-17
Last audited: 2026-05-07
Status: historical spike plan, not the current implementation source of truth
Scope: repo-specific plan for a knowledge-workspace spike that treats `knowledge canvas` and `whiteboard` as different product surfaces

Important update:

- the current implementation direction is the first-party `agentic_canvas`
  workspace documented in:
  - `D:\code\agentic-memory\agentic-memory-obsidian-clone\docs\plans\workspace-canvas-implementation-status.md`

This document remains useful for comparing `BlockSuite` against `tldraw`, but it
is no longer the primary source for the graph-integrated workspace direction or
the live canvas runtime.

## 1. Working product stance

This spike should assume:

- the product is a **knowledge workspace first**
- the product is **multimodal by nature**
- a **whiteboard should ship built-in**
- but **whiteboard and knowledge canvas are not the same thing**

That means the architecture should not force one canvas system to own every content type.

## 2. Proposed product model

The workspace should expose **three primary asset types**:

### A. Note

- document-like content
- likely markdown-compatible or markdown-exportable
- source material for agents, references, and vault search

### B. Knowledge canvas

- Obsidian-style spatial arrangement of real workspace objects
- cards are notes, embeds, saved searches, media, links, or agent artifacts
- semantics matter:
  - open note
  - inspect backlinks
  - pin search results
  - show agent context

### C. Whiteboard

- tldraw-powered freeform canvas
- drawing, ideation, diagramming, annotation, image markup
- built-in by default
- but not the canonical store for note semantics

## 3. Core architectural recommendation

### Core workspace direction

Use **BlockSuite as the main spike candidate** for:

- page editor
- edgeless / knowledge canvas
- multimodal doc + canvas fusion

### Built-in whiteboard direction

Use **tldraw as the built-in whiteboard mode** from the start of the spike.

### Important boundary

Do **not** try to make tldraw the system of record for notes.

Instead:

- notes/documents remain workspace-native
- knowledge canvas remains workspace-native
- tldraw whiteboards are a specialized asset type with strong import/embed hooks

This keeps the buttery-smooth whiteboard while avoiding a canvas-first data model for the entire product.

## 4. Why tldraw likely feels so smooth

Based on the official tldraw docs, the likely reasons are:

- viewport culling
- reactive signals instead of broad React re-render patterns
- batched store updates
- debounced zoom for large documents
- geometry caching
- level-of-detail rendering for small or zoomed-out content

These are exactly the kinds of things that make pan/zoom/select feel “buttery” in practice.

This is a strong reason to include tldraw by default for whiteboard work.

## 4.1. Important alternative: a single-canvas tldraw-first product

We should explicitly test the possibility that **tldraw alone is enough** for
the first major version of the workspace.

That path becomes viable if “document integration” means:

- note cards on the canvas
- live note previews
- semantic links to real notes
- side-panel or popover editing for notes
- custom shapes for workspace objects
- embeds for rich external/internal content

That path becomes much less viable if we require:

- deep block-level editing directly inside the canvas surface
- page mode and canvas mode as two views over the same exact document object
- AFFiNE-style content transclusion and structural editing inside spatial cards

So the real question is not:

- “Can tldraw do documents?”

The real question is:

- “How deep do we need document integration to be in v1?”

## 4.2. What tldraw already gives us for a tldraw-first path

From the official docs, tldraw already supports or exposes:

- custom shapes
- built-in `note`, `text`, `bookmark`, `embed`, `image`, `video`, `frame`, and `arrow` shapes
- custom embed definitions
- runtime canvas control through the editor API
- multi-page documents
- agent starter kit support
- lockable but still interactive shapes

That means a tldraw-first workspace could plausibly support:

- note-card shapes
- search-result shapes
- agent-artifact shapes
- embedded note previews
- workspace bookmarks and media cards
- locked reference cards that still allow content interaction

## 4.3. Practical interpretation

If we make document integration sophisticated enough, we may **not** need a
second canvas product in v1.

A realistic tldraw-first product could look like:

- tldraw as the only canvas runtime
- note/document editing happens in:
  - a right-side inspector
  - a center modal / popover
  - or specialized custom shapes for lighter inline editing
- the vault and note model stay outside tldraw as canonical workspace data
- tldraw shapes reference those real workspace objects

This would preserve:

- tldraw smoothness
- one canvas mental model
- built-in whiteboard capability

while avoiding:

- two separate canvas systems too early

## 4.4. Where the tldraw-only path breaks down

We should expect to need BlockSuite or another doc-native layer later if any of
these become must-haves:

- real page-mode / canvas-mode duality over the same document
- embedded rich block editing inside canvas objects
- structurally editable multimodal documents that behave like AFFiNE docs
- robust markdown round-tripping from a richer block model inside the canvas

In other words:

- tldraw can probably cover **knowledge canvas + whiteboard**
- it is less clearly the long-term answer for **document system + knowledge canvas + whiteboard** if document editing becomes structurally rich

## 5. Repo-specific integration points

The spike should fit the current repo architecture, not route around it.

### Existing host surfaces

- frontend source:
  - `D:\code\agentic-memory\agentic-memory-obsidian-clone\packages\am-dashboard`
- shell serving static assets:
  - `D:\code\agentic-memory\agentic-memory-obsidian-clone\desktop_shell\app.py`
- backend API surface:
  - `D:\code\agentic-memory\agentic-memory-obsidian-clone\src\am_server`

### Existing build behavior

Important detail:

- `packages/am-dashboard/vite.config.ts` already builds directly into:
  - `D:\code\agentic-memory\agentic-memory-obsidian-clone\desktop_shell\static`

Important wrinkle:

- root `package.json` currently does **not** include `am-dashboard` in the top-level `build`, `typecheck`, or `lint` scripts

The spike should fix that early so the dashboard remains a first-class part of the workspace.

## 6. Spike goals

The spike should answer four questions:

### Q1. Can BlockSuite be the core editor/canvas layer without breaking the Obsidian-style product direction?

Meaning:

- can we keep note portability reasonable
- can we support note cards and embedded content naturally
- can page mode and canvas mode actually share useful structure

### Q2. Can tldraw live beside the workspace cleanly as a built-in whiteboard asset?

Meaning:

- separate persistence
- separate route/view
- tight linking back to notes and canvases

### Q3. What should be canonical storage for notes?

Candidate answers:

- markdown as source of truth
- BlockSuite doc state as source of truth with markdown export
- dual persistence with one authoritative side

This spike must reduce that uncertainty.

### Q4. What object model should agents see?

Meaning:

- what the built-in agent can read and write
- what external agents access through REST or MCP

## 7. Spike deliverables

At the end of the spike, we should have:

### Deliverable 1: Workspace shell inside the current dashboard

- nav separation between:
  - operator control plane
  - knowledge workspace

### Deliverable 2: BlockSuite page-editor prototype

- one note can open in a real editor
- content persists
- note metadata is inspectable

### Deliverable 3: BlockSuite knowledge-canvas prototype

- spatial cards / embedded note blocks
- selectable and editable content on canvas
- at least one example of page and edgeless views over related content

### Deliverable 4: tldraw whiteboard prototype

- standalone whiteboard asset
- persisted whiteboard document
- links from whiteboard back to notes or workspace objects

### Deliverable 5: Storage decision memo

- note persistence recommendation
- knowledge canvas persistence recommendation
- whiteboard persistence recommendation

### Deliverable 6: Agent contract draft

- note read/write actions
- canvas read/write actions
- whiteboard read/write or export actions

## 8. Proposed asset model for the spike

Use a deliberately explicit domain model.

### Canonical workspace entities

- `Workspace`
- `Note`
- `KnowledgeCanvas`
- `Whiteboard`
- `Attachment`
- `SavedSearch`
- `AgentArtifact`
- `AgentRun`

### Relationships

- `KnowledgeCanvas` contains references to:
  - notes
  - attachments
  - saved searches
  - agent artifacts
- `Whiteboard` may link to:
  - notes
  - attachments
  - canvases
  - agent artifacts

### Important rule

- a `KnowledgeCanvas` is semantic
- a `Whiteboard` is freeform

They can link to each other, but they should not be treated as one undifferentiated object type.

## 9. Proposed file and module layout

### Frontend

Add new feature modules under:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\packages\am-dashboard\src\features\workspace\`

Suggested structure:

- `shell/`
- `notes/`
- `knowledge-canvas/`
- `whiteboard/`
- `agents/`
- `lib/`
- `types/`

Suggested main files:

- `features/workspace/WorkspaceApp.tsx`
- `features/workspace/notes/NoteEditorPane.tsx`
- `features/workspace/knowledge-canvas/KnowledgeCanvasPane.tsx`
- `features/workspace/whiteboard/TldrawWhiteboardPane.tsx`
- `features/workspace/agents/WorkspaceAgentPane.tsx`
- `features/workspace/lib/api.ts`
- `features/workspace/types/workspace-types.ts`

### Backend

Add a dedicated workspace route module:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\src\am_server\routes\workspace.py`

Add a dedicated service area:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\src\agentic_memory\workspace\`

Suggested service modules:

- `store.py`
- `notes.py`
- `knowledge_canvas.py`
- `whiteboards.py`
- `search.py`
- `agents.py`

### Shell proxy

Extend:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\desktop_shell\app.py`

with:

- `/api/workspace/bootstrap`
- `/api/workspace/notes/*`
- `/api/workspace/canvases/*`
- `/api/workspace/whiteboards/*`
- `/api/workspace/search/*`
- `/api/workspace/agents/*`

## 10. Proposed API surface for the spike

Keep it small and clean.

### Bootstrap

- `GET /api/workspace/bootstrap`

Returns:

- workspace root
- enabled features
- storage mode
- experimental flags

### Notes

- `GET /api/workspace/notes`
- `GET /api/workspace/notes/{note_id}`
- `PUT /api/workspace/notes/{note_id}`
- `POST /api/workspace/notes`

### Knowledge canvases

- `GET /api/workspace/canvases`
- `GET /api/workspace/canvases/{canvas_id}`
- `PUT /api/workspace/canvases/{canvas_id}`
- `POST /api/workspace/canvases`

### Whiteboards

- `GET /api/workspace/whiteboards`
- `GET /api/workspace/whiteboards/{whiteboard_id}`
- `PUT /api/workspace/whiteboards/{whiteboard_id}`
- `POST /api/workspace/whiteboards`

### Search

- `GET /api/workspace/search?q=...`

### Agent

- `POST /api/workspace/agents/draft-note`
- `POST /api/workspace/agents/canvas-suggest`
- `POST /api/workspace/agents/whiteboard-summarize`

## 11. Storage experiments the spike must run

This is the highest-risk design area.

### Experiment A: markdown-first notes

Approach:

- store note bodies as `.md`
- keep metadata in frontmatter or sidecar metadata
- use BlockSuite as an editor/view layer or import/export boundary

What we learn:

- whether BlockSuite can round-trip without too much friction
- whether markdown remains durable and understandable

### Experiment B: BlockSuite-native notes

Approach:

- store canonical BlockSuite document state
- export markdown for portability

What we learn:

- whether the richer editor experience is worth the storage shift
- whether markdown export is good enough for the “Obsidian-style” promise

### Experiment C: tldraw whiteboard persistence

Approach:

- store whiteboards as their own JSON asset records
- keep them separate from notes and knowledge canvases

What we learn:

- how easily they can be versioned, indexed, and linked

### Required output

At spike end, choose one of:

- markdown-first notes + BlockSuite render layer
- BlockSuite-native notes + markdown export
- hybrid with clearly documented canonical authority

## 12. Frontend spike sequence

### Step 1: make the dashboard package first-class

Edit:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\package.json`

Add:

- `build:dashboard`
- `typecheck:dashboard`
- `test:dashboard`

Decide whether root `build` should include dashboard now or remain explicit during the spike.

### Step 2: split the current monolithic app

Edit:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\packages\am-dashboard\src\App.tsx`

Goal:

- move the current operator dashboard into its own module
- create a clean workspace entry path

### Step 3: add workspace feature flag and bootstrap route

Add:

- workspace shell route/view
- one placeholder note pane
- one placeholder knowledge canvas pane
- one placeholder whiteboard pane

### Step 4: BlockSuite page editor wrapper

Goal:

- render one editable note
- persist changes through the new workspace API

### Step 5: BlockSuite knowledge-canvas wrapper

Goal:

- create a spatial canvas using the editor stack
- test note/embed cards and real editing behavior

### Step 6: tldraw whiteboard wrapper

Goal:

- render one whiteboard asset
- persist whiteboard state
- link back to at least one note

## 13. Backend spike sequence

### Step 1: add minimal workspace bootstrap

Add:

- `workspace.py`
- bootstrap route
- in-memory or local-file-backed experiment store

### Step 2: add note CRUD

Keep it simple:

- local workspace root
- note list
- note load/save

### Step 3: add canvas and whiteboard CRUD

Persist each asset type separately.

### Step 4: add search stubs

For spike purposes:

- file name search
- body text search
- simple backlinks/index extraction

### Step 5: add agent-facing stubs

Even if mocked:

- current note context
- current canvas context
- current whiteboard context

## 14. Recommended technical rules for the spike

### Rule 1

- tldraw ships built-in, but as a **whiteboard asset**, not as the only canvas abstraction

### Rule 2

- the spike must preserve the distinction between:
  - note
  - knowledge canvas
  - whiteboard

### Rule 3

- do not commit to canonical storage until the spike answers the markdown vs BlockSuite-native question

### Rule 4

- built-in and external agents should target stable workspace objects, not raw UI state

### Rule 5

- keep all frontend experimentation inside `am-dashboard` so the shell remains one coherent app

## 15. Decision gates

The spike is successful only if it answers these clearly.

### Gate 1: BlockSuite core viability

Pass if:

- page editing works
- knowledge-canvas behavior feels coherent
- note/content embedding feels natural

### Gate 2: note portability viability

Pass if:

- we can tell a truthful story for markdown compatibility or markdown export

### Gate 3: tldraw coexistence viability

Pass if:

- tldraw whiteboards can live cleanly as first-class workspace assets
- links back to notes/canvases are straightforward

### Gate 4: agent contract clarity

Pass if:

- we can define stable object-level actions for notes, knowledge canvases, and whiteboards

## 16. Suggested end-state if the spike goes well

### Built-in by default

- notes
- knowledge canvas
- tldraw whiteboard
- first-party workspace agent

### Alternative built-in-by-default end-state

If the tldraw-first track succeeds, a simpler v1 end-state is:

- notes
- one tldraw-powered canvas system
- first-party workspace agent

Where that one canvas system supports both:

- knowledge-canvas usage
- whiteboard usage

through custom shapes, embeds, agent artifacts, and note-linked cards

### Likely architecture

- BlockSuite-centered workspace core
- tldraw whiteboard module
- shared workspace API
- shared agent layer over stable workspace objects

## 17. Immediate next implementation tasks

1. Add dashboard workspace scripts to root `package.json`
2. Refactor `packages/am-dashboard/src/App.tsx` so operator dashboard and workspace are separate modules
3. Add `workspace.py` backend route scaffold
4. Add frontend workspace bootstrap view
5. Implement one persisted note
6. Implement one tldraw-first canvas prototype with:
   - note-card shape
   - note inspector/editor
   - bookmark/embed shape
   - agent-artifact shape
7. Decide whether BlockSuite is still needed after that prototype
8. If needed, implement one BlockSuite editor/canvas comparison prototype
9. Write the storage decision memo from the spike results

## 18. Source notes

- Official BlockSuite repo:
  - `https://github.com/toeverything/blocksuite`
- Official BlockSuite Edgeless docs:
  - `https://blocksuite.io/components/editors/edgeless-editor.html`
- Archived / forked BlockSuite-like repo referenced by the user:
  - `https://github.com/domartisan/artisan-block-editor`
- Official tldraw site:
  - `https://tldraw.dev/`
- Official tldraw performance docs:
  - `https://tldraw.dev/sdk-features/performance`

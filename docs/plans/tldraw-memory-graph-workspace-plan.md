# tldraw + Memory Graph Workspace Plan

Date: 2026-04-17
Last audited: 2026-05-07
Status: historical tldraw-first architecture, superseded for the live editing canvas
Scope: repo-specific plan for a `tldraw-first` workspace that projects notes, canvas material, and agent artifacts into the existing memory graph system

Current implementation note:

- the live implementation no longer uses tldraw as the editing runtime
- `packages/am-dashboard/src/features/workspace/canvas/WorkspaceInfiniteCanvas.tsx`
  is the production canvas surface
- persisted first-party board documents use `engine: "agentic_canvas"` inside
  the still-named `tldraw_document` backend compatibility field
- the graph projection principles in this document still apply, but references
  to "tldraw owns canvas interaction" should be read as historical planning
  language

Implementation companion:

- the concrete API and object contract for this plan lives in:
  - `D:\code\agentic-memory\agentic-memory-obsidian-clone\docs\plans\workspace-canvas-api-data-model-spec.md`

## 1. Core recommendation

- use `tldraw` as the **only editing canvas**
- do **not** add a second canvas system just to get graph behavior
- add a **graph projection layer** and a **graph view**
- make canvas-to-graph ingest **intentional by default**, not automatic

That gives us three distinct layers:

### A. Workspace asset layer

- real notes
- real `tldraw` board documents
- real attachments / multimodal assets
- real agent artifacts

This is the source of truth for user-facing content.

### B. Memory graph projection layer

- Neo4j nodes and edges derived from notes, boards, objects, and artifacts
- semantic entity extraction
- explicit cross-object relationships
- optional temporal shadow writes for time-aware retrieval

This is the source of truth for retrieval, graph traversal, and graph view.

### C. Graph view layer

- a dedicated visualization pane
- not a second editor
- not a second whiteboard

This is a read/query/explore surface over the projected graph.

## 2. Important product distinction

We should stop treating these as the same thing:

- `canvas`
- `graph view`

They are related, but they solve different problems.

### Canvas

- spatial arrangement
- note cards
- whiteboarding
- embeds
- visual grouping
- agent work surfaces

### Graph view

- neighborhood exploration
- relation inspection
- backlink / entity traversal
- “why is this connected?”
- search-driven graph expansion

So the plan should be:

- `tldraw` owns canvas interaction
- Neo4j owns graph relationships
- graph view renders Neo4j projections, not raw `tldraw` JSON

## 3. What should be canonical

### Canonical user content

- note bodies
- note metadata
- `tldraw` board JSON
- asset metadata
- agent artifact payloads

### Canonical graph state

- stable object nodes
- stable object-to-object edges
- extracted semantic entities
- semantic relations and retrieval indexes

### Not canonical anywhere outside the board file

- camera position
- transient selection state
- hover state
- incomplete drag state
- high-frequency x/y movement history

Those do not belong in the memory graph.

## 3.1. Intentional ingest by default

Canvas material should **not** automatically flow into the memory graph just
because it exists on a board.

That would create exactly the wrong graph shape:

- half-baked sketches
- temporary clustering
- rough idea dumps
- abandoned drafts
- visual scratch work the user never meant to keep

### Default behavior

- boards save normally as workspace assets
- graph ingest happens only when the user explicitly chooses to ingest

### Recommended default UX

- an `Ingest to Graph` action at the board level
- optional `Ingest Selection` action for a subset of objects

### Required ingest form fields

- `title`
- `ingest type`
  - board snapshot
  - concept map
  - research board
  - decision board
  - agent artifact set
- `summary`
- `project / workspace scope`
- `tags`
- `confidence / maturity`
  - rough draft
  - working
  - finalized

### Optional fields that improve graph quality

- relation hints
- key entities
- source notes
- source artifacts
- ingest intent
  - preserve as reference
  - connect ideas
  - publish to graph

### Why this is the right default

Those user-entered fields give the graph better semantic structure than raw
canvas geometry alone.

They also let us build graph nodes from:

- the user’s explicit title
- the user’s summary
- selected note references
- selected connector relationships
- explicit tags / scopes

instead of guessing too much from messy drafts.

## 3.2. Optional auto-ingest later

Auto-ingest should be a later, opt-in feature.

### Recommended future modes

- manual only
- suggest ingest after meaningful edits
- auto-ingest finalized boards only
- auto-ingest notes and connectors, but not freeform objects

### Good future trigger signals

- board has a title
- board has at least N referenced notes
- board has explicit connectors
- board marked finalized
- user has enabled auto-ingest in settings

## 3.3. Draft policy

The system should distinguish:

- saved board
- published board
- ingested board

A board can exist and be useful without being graph-worthy yet.

## 4. Source-of-truth split

This repo already has a useful separation:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\desktop_shell`
  - local shell and API proxy
- `D:\code\agentic-memory\agentic-memory-obsidian-clone\src\am_server`
  - backend HTTP contract
- `D:\code\agentic-memory\agentic-memory-obsidian-clone\src\agentic_memory`
  - memory/graph/ingestion systems

We should preserve that split.

### Recommended storage rule

- do **not** store full board payloads in `ProductStateStore`
- do **not** use product events as the main persistence layer

Why:

- `ProductStateStore` is clearly a control-plane store for repos, integrations, projects, counters, and bounded events
- it is not the right home for large board JSON or note bodies

Recommended use instead:

- workspace asset store for notes + boards + artifacts
- product state only for:
  - audit events
  - counters
  - high-level workspace/session status

## 5. Recommended new backend areas

Add a dedicated workspace service area:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\src\agentic_memory\workspace`

Suggested modules:

- `store.py`
- `notes.py`
- `boards.py`
- `artifacts.py`
- `canvas_ingestion.py`
- `graph_projection.py`
- `graph_queries.py`

Add a dedicated route module:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\src\am_server\routes\workspace.py`

Extend the shell proxy:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\desktop_shell\app.py`

## 6. Recommended asset model

Use explicit first-class objects.

### Workspace objects

- `WorkspaceNote`
- `WorkspaceBoard`
- `WorkspaceBoardObject`
- `WorkspaceConnector`
- `WorkspaceAsset`
- `AgentArtifact`
- `ExternalAgentConnection`

### Why this matters

If we skip these and store only raw `tldraw` JSON plus generic graph nodes, the
system will become difficult to query, explain, and keep stable for agents.

## 7. Recommended graph model

Project workspace objects into Neo4j as two linked graph layers.

### Layer 1: object graph

This answers:

- what exists?
- what board is it on?
- what does it reference?
- what did the agent create?

Suggested node kinds:

- `Board`
- `Note`
- `CanvasObject`
- `Connector`
- `Asset`
- `AgentArtifact`

Suggested relationships:

- `BOARD_HAS_OBJECT`
- `BOARD_HAS_CONNECTOR`
- `OBJECT_REFERENCES_NOTE`
- `OBJECT_REFERENCES_ASSET`
- `OBJECT_DERIVED_FROM`
- `OBJECT_LINKS_TO`
- `OBJECT_GROUPS`
- `OBJECT_CREATED_BY_AGENT`
- `NOTE_EMBEDDED_ON_BOARD`
- `CONNECTOR_FROM`
- `CONNECTOR_TO`
- `USER_LINKED`

### Layer 2: semantic graph

This answers:

- what concepts are mentioned?
- what topics cluster together?
- what boards and notes talk about the same thing?

Suggested node kind:

- existing `Entity` nodes from extraction

Suggested relationships:

- `MENTIONS`
- `ABOUT`
- `RELATES_TO`
- `SUMMARIZES`
- `SUPPORTS`
- `CONTRADICTS`

### Key rule

- object graph nodes should be stable and inspectable
- semantic graph nodes should be extracted and query-oriented

Do not collapse both layers into one undifferentiated graph.

## 8. Recommended ingestion model

Add a new pipeline modeled after the existing chat and research pipelines:

- `CanvasIngestionPipeline`

Suggested file:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\src\agentic_memory\workspace\canvas_ingestion.py`

### Why a dedicated pipeline

The repo already has this pattern:

- `ConversationIngestionPipeline`
- `ResearchIngestionPipeline`

Canvas material should be treated as another ingestion domain, not as random
frontend state.

## 9. What the canvas pipeline should ingest

### Ingest these

- board metadata
- stable object ids
- object type
- object title / text summary
- note references
- asset references
- explicit connector arrows between stable objects
- frame or group membership
- agent artifact provenance
- extracted entities from:
  - board text
  - note preview text
  - object text
  - agent artifact summaries

### Do not ingest these

- every coordinate change
- every resize delta
- every camera change
- every pointer event
- every temporary object mutation during drag

### Optional ingest later

- coarse layout signals such as:
  - “same frame”
  - “same cluster”
  - “visually linked”

But even then, store only stable inferred relationships, not raw geometry spam.

## 10. Identity and dedup rules

Every graphable object needs a stable id.

### Required ids

- `workspace_id`
- `project_id` when applicable
- `board_id`
- `object_id`
- `note_id`
- `artifact_id`

### Recommended content hashes

- board projection hash:
  - hash of graph-relevant board state only
- object projection hash:
  - hash of graph-relevant object payload only
- note projection hash:
  - hash of note title + relevant body/excerpt + metadata slice

### Why graph-relevant hashing matters

If position-only changes alter the projection hash, the graph will churn for no
knowledge gain.

## 11. Suggested canvas source keys

To match the repo’s current ingestion conventions, use explicit source keys.

Suggested keys:

- `workspace_canvas_board`
- `workspace_canvas_object`
- `workspace_note`
- `workspace_agent_artifact`

These should be easy to recognize in Neo4j and logs.

## 12. Recommended write path

### On board save

1. persist `tldraw` board JSON in the workspace asset store
2. enqueue or trigger graph projection
3. compute graph-relevant delta
4. update projected object graph
5. update semantic entity links
6. write product audit event

### On note save

1. persist note body / metadata
2. reproject the note node
3. update any board objects that reference the note
4. update semantic extraction for the note

### On agent artifact creation

1. persist artifact payload
2. write artifact node
3. link it to:
   - source note
   - source board object
   - agent run
4. extract summary entities when useful

## 13. Recommended relation policy

Not every visible thing should become a semantic edge.

### Good graph edges

- explicit user-made links
- explicit connector arrows between notes / objects
- note reference edges
- board containment edges
- agent provenance edges
- extracted concept mentions
- derived-from edges

### Weak graph edges

- “close together on screen”
- “roughly aligned”
- “same x range”

Only promote weak spatial signals when they become product-meaningful, such as:

- same frame
- same named cluster
- same user-created group

## 14. Temporal bridge recommendation

The repo already supports temporal shadow writes via:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\src\agentic_memory\temporal\bridge.py`

Use that selectively.

### Good temporal writes

- note mentions entity X at time T
- agent artifact derived from note Y at time T
- board object linked to note Z at time T
- user created explicit connection A -> B at time T

### Avoid temporal writes for

- camera moves
- freehand motion noise
- raw drag paths

The temporal system should store **knowledge events**, not UI telemetry exhaust.

## 15. Graph view recommendation

The graph view should be a separate workspace pane, not another canvas mode.

Suggested frontend location:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\packages\am-dashboard\src\features\workspace\graph`

Suggested main file:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\packages\am-dashboard\src\features\workspace\graph\GraphViewPane.tsx`

### Graph view modes

#### Mode A: board graph

- seed from one board
- show:
  - board
  - board objects
  - explicit connectors
  - referenced notes
  - referenced assets
  - agent artifacts
  - semantic entities

#### Mode B: note neighborhood

- seed from one note
- show:
  - boards containing the note
  - artifacts derived from the note
  - linked notes
  - top semantic entities

#### Mode C: concept graph

- seed from an entity or search query
- show:
  - related notes
  - related board objects
  - supporting agent artifacts
  - temporal neighbors when available

## 16. Recommended API surface

Keep the read/write contract explicit.

### Workspace asset routes

- `GET /api/workspace/bootstrap`
- `GET /api/workspace/notes`
- `GET /api/workspace/notes/{note_id}`
- `PUT /api/workspace/notes/{note_id}`
- `GET /api/workspace/boards`
- `GET /api/workspace/boards/{board_id}`
- `PUT /api/workspace/boards/{board_id}`
- `POST /api/workspace/boards/{board_id}/ingest`
- `POST /api/workspace/boards/{board_id}/ingest-selection`

### Graph routes

- `POST /api/workspace/graph/reproject`
- `GET /api/workspace/graph/board/{board_id}`
- `GET /api/workspace/graph/note/{note_id}`
- `GET /api/workspace/graph/entity/{entity_name}`
- `GET /api/workspace/graph/search?q=...`

### Why separate graph routes

The graph view should not need to parse full board JSON client-side just to
reconstruct relationships. The backend already owns graph logic.

## 17. Recommended search integration

The current unified search only normalizes:

- `code`
- `web`
- `conversation`

Eventually add:

- `canvas`

Suggested future file to extend:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\src\agentic_memory\server\unified_search.py`

### Recommended v1 strategy

- do **not** block the workspace spike on full unified-search integration
- first ship dedicated graph and workspace search routes
- then fold canvas hits into unified search once the projection schema is stable

## 18. Recommended frontend spike order

### Phase 1

- add workspace shell in `am-dashboard`
- embed `tldraw`
- persist one board document
- persist one note

### Phase 2

- add note-card custom shape backed by a real document
- add agent-artifact custom shape
- add note inspector / split-pane editor
- add board save/load
- add connector arrow creation between stable objects
- add “add note to canvas” from the document store
- add “add graph node to canvas” from graph search / graph results

### Phase 3

- add canvas ingestion pipeline
- project:
  - board
  - note references
  - connector links
  - artifact provenance
  - extracted entities
- add manual ingest dialog with required metadata

### Phase 4

- add graph routes
- add graph view pane
- support:
  - board graph
  - note neighborhood
  - concept graph

### Phase 5

- add temporal shadow writes for stable knowledge events
- add canvas results into broader search/retrieval

## 19. Recommended backend implementation order

### Step 1

- add `workspace.py` route scaffold
- add workspace asset store abstraction

### Step 2

- implement note CRUD
- implement board CRUD
- implement connector persistence as part of board state
- implement note picker / graph picker support queries

### Step 3

- implement `CanvasIngestionPipeline`
- implement manual ingest request model and validation

### Step 4

- implement graph projection queries

### Step 5

- implement graph view routes

### Step 6

- add audit events and metrics

## 20. Success criteria

This plan is working if all of these become true:

- `tldraw` remains the only editing canvas
- notes remain real first-class documents
- any page from the document store can be placed on the canvas as a note object
- graph results can be placed on the canvas as reference objects
- connector arrows can be manually dragged between stable objects like an Obsidian-style canvas link
- canvas objects become queryable graph objects
- agent artifacts become connected graph objects
- graph view can explain relationships without parsing raw board JSON in the client
- the graph stays useful because we ingest knowledge signals, not UI noise

## 21. Immediate next implementation tasks

1. Scaffold `workspace.py` routes in `src/am_server/routes`
2. Scaffold `src/agentic_memory/workspace`
3. Add board + note persistence contracts
4. Add document-store note picker and graph-result picker for “add to canvas”
5. Add one `tldraw` board with:
   - note-card shape
   - agent-artifact shape
   - explicit connector linking
6. Add manual ingest dialog and metadata schema
7. Add `CanvasIngestionPipeline`
8. Add one graph projection endpoint for a board neighborhood
9. Add one basic graph view pane in `am-dashboard`

## 22. Practical conclusion

Yes, we can keep `tldraw` as the only canvas and still satisfy the memory graph
goal.

But only if we build the right split:

- `tldraw` for interaction
- workspace store for canonical assets
- Neo4j projection for graph semantics
- graph view as a separate exploratory surface

That is the right shape for this repo and for the product you are describing.

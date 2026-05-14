# Workspace Canvas API + Data Model Spec

Date: 2026-04-17
Last audited: 2026-05-07
Status: implemented backend/API foundation with first-party canvas compatibility notes
Scope: concrete data model and API contract for a first-party workspace canvas with note-backed canvas objects, manual connectors, and manual-first graph ingest

## 1. Purpose

This document turns the workspace plan into an implementable contract for:

- backend route design
- frontend type design
- board persistence
- note-backed canvas objects
- connector behavior
- manual graph ingest

This spec is intentionally opinionated so implementation does not drift into:

- raw editor JSON as the only source of meaning
- accidental auto-ingest of sketch noise
- ambiguous connector semantics

Current implementation note:

- the live dashboard editing runtime is `WorkspaceInfiniteCanvas`
- persisted first-party documents use `engine: "agentic_canvas"` and
  `version: 1`
- the backend field remains named `tldraw_document` as a compatibility field
  until the route/model contract can be renamed without breaking saved boards

## 2. Core product rules

### Rule 1

- the first-party `agentic_canvas` document is the production editing canvas
  runtime and storage shape

### Rule 2

- any page from the document store can be placed on the canvas as a note-backed object

### Rule 3

- connectors are first-class stable objects that users drag between canvas objects

### Rule 4

- graph ingest is manual by default

### Rule 5

- the memory graph is built from intentional metadata, stable references, and explicit links

## 3. Storage boundaries

### Canonical workspace storage

These belong in the future workspace store:

- notes
- board documents
- board object records
- connector records
- attachments / multimodal asset metadata
- agent artifact payloads

Suggested future module root:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\src\agentic_memory\workspace`

### Product state storage

These stay in `ProductStateStore`:

- audit events
- counters
- workspace/session/project bindings
- operator-facing control-plane data

### Memory graph storage

These belong in Neo4j:

- board graph projections
- note graph projections
- connector-derived edges
- extracted entities
- provenance edges

## 4. Workspace object model

The workspace should use explicit first-class object types.

## 4.1. WorkspaceNote

Represents a document in the doc store.

Suggested fields:

```ts
type WorkspaceNote = {
  note_id: string;
  workspace_id: string;
  project_id?: string | null;
  slug: string;
  title: string;
  body_markdown: string;
  summary?: string | null;
  tags: string[];
  entity_hints?: string[];
  source: "user" | "agent" | "imported";
  created_at: string;
  updated_at: string;
  archived_at?: string | null;
  graph_status: "not_ingested" | "derived" | "ingested";
};
```

Notes:

- `body_markdown` is the default recommended canonical body format for v1
- `summary` can be user-authored or derived
- `graph_status` is useful for UI badges and later workflows

## 4.2. WorkspaceBoard

Represents one saved workspace board.

Suggested fields:

```ts
type WorkspaceBoard = {
  board_id: string;
  workspace_id: string;
  project_id?: string | null;
  title: string;
  description?: string | null;
  tags: string[];
  board_type: "knowledge_canvas" | "whiteboard" | "mixed";
  board_state: "draft" | "working" | "finalized" | "archived";
  tldraw_document: Record<string, unknown>; // compatibility field for agentic_canvas documents
  object_count: number;
  connector_count: number;
  created_at: string;
  updated_at: string;
  ingested_at?: string | null;
  graph_status: "not_ingested" | "selection_ingested" | "board_ingested";
};
```

Notes:

- `tldraw_document` currently stores the full first-party `agentic_canvas`
  document for editing/runtime restore
- legacy tldraw snapshots may be converted at the frontend boundary when safe
- `graph_status` does not imply automatic sync; it reflects explicit ingest history

## 4.3. WorkspaceBoardObject

Represents one stable object on a board.

Suggested fields:

```ts
type WorkspaceBoardObject = {
  object_id: string;
  board_id: string;
  workspace_id: string;
  project_id?: string | null;
  object_type:
    | "note_card"
    | "graph_reference"
    | "agent_artifact"
    | "bookmark"
    | "asset"
    | "text_card"
    | "frame";
  title?: string | null;
  summary?: string | null;
  note_id?: string | null;
  asset_id?: string | null;
  artifact_id?: string | null;
  graph_entity_name?: string | null;
  graph_source_id?: string | null;
  tags: string[];
  ingest_eligible: boolean;
  locked: boolean;
  created_at: string;
  updated_at: string;
};
```

Notes:

- `note_card` is the main Obsidian-style document object
- `graph_reference` allows graph items to be placed back onto the canvas
- `ingest_eligible` supports future object filtering

## 4.4. WorkspaceConnector

Represents a dragged connector arrow between stable board objects.

This is not freehand drawing.

Suggested fields:

```ts
type WorkspaceConnector = {
  connector_id: string;
  board_id: string;
  workspace_id: string;
  project_id?: string | null;
  from_object_id: string;
  to_object_id: string;
  connector_type: "directed" | "undirected";
  relation_intent:
    | "related_to"
    | "supports"
    | "contradicts"
    | "derived_from"
    | "references"
    | "custom";
  custom_label?: string | null;
  user_authored_summary?: string | null;
  ingest_eligible: boolean;
  created_at: string;
  updated_at: string;
};
```

Notes:

- `relation_intent` is the most important semantic field on the connector
- `custom_label` is optional but useful for richer graph edges

## 4.5. AgentArtifact

Represents output created by an internal or external agent.

Suggested fields:

```ts
type AgentArtifact = {
  artifact_id: string;
  workspace_id: string;
  project_id?: string | null;
  artifact_type:
    | "summary"
    | "outline"
    | "research_result"
    | "plan"
    | "extraction"
    | "generated_note"
    | "generated_graph";
  title: string;
  summary?: string | null;
  content: string;
  source_agent: string;
  source_run_id?: string | null;
  source_note_ids: string[];
  source_board_ids: string[];
  source_object_ids: string[];
  created_at: string;
  updated_at: string;
};
```

## 5. Canvas object semantics

## 5.1. Note card behavior

`note_card` objects should:

- reference a real `note_id`
- show note title
- show a preview / summary / snippet
- open the full note in a split pane or inspector
- support drag placement and resizing
- support connectors to other objects

### Important rule

- editing the note card does not create a separate note copy
- it edits or references the real document

## 5.2. Graph reference behavior

`graph_reference` objects should:

- represent an entity, concept, or prior graph result
- include enough metadata to reopen the graph neighborhood
- be placeable on the canvas as supporting context

This is how the graph and canvas start to reinforce each other without becoming
the same surface.

## 5.3. Connector behavior

Connectors should:

- originate from one stable `object_id`
- terminate at one stable `object_id`
- use dragged connection handles in the UI
- support direction
- support relation intent selection

Connectors should not:

- be raw stroke paths
- be inferred solely from proximity
- be silently rewritten into unrelated graph semantics

## 6. Ingest model

## 6.1. Default ingest modes

Manual-first means we explicitly support these operations:

- `Ingest Board`
- `Ingest Selection`

## 6.2. Board-level ingest

Board-level ingest publishes the whole board as a graph-worthy artifact.

Suggested request shape:

```ts
type WorkspaceBoardIngestRequest = {
  title: string;
  ingest_type:
    | "board_snapshot"
    | "concept_map"
    | "research_board"
    | "decision_board"
    | "artifact_set";
  summary: string;
  workspace_id: string;
  project_id?: string | null;
  tags: string[];
  maturity: "rough_draft" | "working" | "finalized";
  include_note_cards: boolean;
  include_connectors: boolean;
  include_agent_artifacts: boolean;
  include_graph_references: boolean;
  entity_hints?: string[];
};
```

## 6.3. Selection-level ingest

Selection ingest is the safer path for messy boards.

Suggested request shape:

```ts
type WorkspaceBoardSelectionIngestRequest = {
  title: string;
  ingest_type:
    | "selection_snapshot"
    | "concept_cluster"
    | "decision_slice"
    | "artifact_cluster";
  summary: string;
  workspace_id: string;
  project_id?: string | null;
  tags: string[];
  maturity: "rough_draft" | "working" | "finalized";
  object_ids: string[];
  connector_ids: string[];
  entity_hints?: string[];
};
```

### Required validation

- `title` must be non-empty
- `summary` must be non-empty
- selection ingest requires at least one `object_id`
- all selected objects and connectors must belong to the target board

## 6.4. Ingest result shape

Suggested response:

```ts
type WorkspaceIngestResponse = {
  status: "ok";
  ingest_id: string;
  ingest_scope: "board" | "selection";
  board_id: string;
  object_count: number;
  connector_count: number;
  entity_count: number;
  relation_count: number;
  graph_status: "selection_ingested" | "board_ingested";
  ingested_at: string;
};
```

## 7. Graph projection model

The graph projection should preserve both object-level and semantic-level structure.

## 7.1. Object-level nodes

Suggested projected kinds:

- `Board`
- `Note`
- `CanvasObject`
- `Connector`
- `AgentArtifact`
- `Asset`

## 7.2. Object-level relations

Suggested projected relations:

- `BOARD_HAS_OBJECT`
- `BOARD_HAS_CONNECTOR`
- `OBJECT_REFERENCES_NOTE`
- `OBJECT_REFERENCES_ASSET`
- `OBJECT_CREATED_BY_AGENT`
- `CONNECTOR_FROM`
- `CONNECTOR_TO`
- `USER_LINKED`

### Connector projection rule

Every ingested connector should project into:

- one explicit connector node or edge record
- one semantic relation based on `relation_intent`

Examples:

- `supports` -> `SUPPORTS`
- `contradicts` -> `CONTRADICTS`
- `derived_from` -> `DERIVED_FROM`
- `references` -> `REFERENCES`
- `related_to` -> `RELATES_TO`
- `custom` -> normalized custom relation or `USER_LINKED`

## 7.3. Semantic relations

Semantic relations should be derived from:

- board ingest title
- board ingest summary
- note titles and note summaries
- object summaries
- connector intent
- optional entity extraction

The graph should not rely primarily on coordinates.

## 8. Suggested API surface

These are the backend routes the implementation should target first.

Suggested backend route file:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\src\am_server\routes\workspace.py`

Suggested shell proxy extension:

- `D:\code\agentic-memory\agentic-memory-obsidian-clone\desktop_shell\app.py`

## 8.1. Bootstrap

### `GET /api/workspace/bootstrap`

Purpose:

- return workspace-level flags and capabilities

Suggested response:

```ts
type WorkspaceBootstrapResponse = {
  status: "ok";
  workspace: {
    workspace_id: string;
    default_project_id?: string | null;
    features: {
      notes: boolean;
      boards: boolean;
      connectors: boolean;
      graph_view: boolean;
      manual_ingest: boolean;
      auto_ingest: boolean;
    };
  };
};
```

## 8.2. Notes

### `GET /api/workspace/notes`

Purpose:

- list note summaries for the doc picker

### `GET /api/workspace/notes/{note_id}`

Purpose:

- read one full note

### `POST /api/workspace/notes`

Purpose:

- create a note

### `PUT /api/workspace/notes/{note_id}`

Purpose:

- update a note

## 8.3. Boards

### `GET /api/workspace/boards`

Purpose:

- list boards

### `GET /api/workspace/boards/{board_id}`

Purpose:

- return board metadata plus full board document

Suggested response:

```ts
type WorkspaceBoardDocumentResponse = {
  status: "ok";
  board: WorkspaceBoard;
  objects: WorkspaceBoardObject[];
  connectors: WorkspaceConnector[];
};
```

### `POST /api/workspace/boards`

Purpose:

- create a board

### `PUT /api/workspace/boards/{board_id}`

Purpose:

- save full board state

## 8.4. Canvas pickers

### `GET /api/workspace/notes/picker`

Purpose:

- return compact note items for “add page to canvas”

Suggested shape:

```ts
type WorkspaceNotePickerItem = {
  note_id: string;
  title: string;
  summary?: string | null;
  tags: string[];
};
```

### `GET /api/workspace/graph/picker?q=...`

Purpose:

- return graph items that can be placed on the canvas as references

Suggested shape:

```ts
type WorkspaceGraphPickerItem = {
  item_type: "entity" | "note" | "artifact";
  entity_name?: string | null;
  source_id?: string | null;
  title: string;
  summary?: string | null;
  relation_count?: number | null;
};
```

## 8.5. Manual ingest

### `POST /api/workspace/boards/{board_id}/ingest`

Purpose:

- manually ingest the full board

Request body:

- `WorkspaceBoardIngestRequest`

Response body:

- `WorkspaceIngestResponse`

### `POST /api/workspace/boards/{board_id}/ingest-selection`

Purpose:

- manually ingest selected objects and connectors

Request body:

- `WorkspaceBoardSelectionIngestRequest`

Response body:

- `WorkspaceIngestResponse`

## 8.6. Graph view routes

### `GET /api/workspace/graph/board/{board_id}`

Purpose:

- return board neighborhood graph data

### `GET /api/workspace/graph/note/{note_id}`

Purpose:

- return note neighborhood graph data

### `GET /api/workspace/graph/entity/{entity_name}`

Purpose:

- return concept neighborhood graph data

### `GET /api/workspace/graph/search?q=...`

Purpose:

- search graphable items for the graph pane and canvas picker

## 9. Suggested response contract for graph view

Suggested response:

```ts
type WorkspaceGraphResponse = {
  status: "ok";
  seed: {
    seed_type: "board" | "note" | "entity";
    seed_id: string;
    title: string;
  };
  nodes: Array<{
    node_id: string;
    node_type: "board" | "note" | "object" | "connector" | "entity" | "artifact";
    title: string;
    subtitle?: string | null;
    metadata?: Record<string, unknown>;
  }>;
  edges: Array<{
    edge_id: string;
    from_node_id: string;
    to_node_id: string;
    relation_type: string;
    label?: string | null;
    metadata?: Record<string, unknown>;
  }>;
};
```

## 10. Suggested backend model names

These names fit the repo’s existing model style in `src/am_server/models.py`.

Suggested future Pydantic models:

- `WorkspaceNoteSummaryModel`
- `WorkspaceNoteDocumentModel`
- `WorkspaceBoardModel`
- `WorkspaceBoardObjectModel`
- `WorkspaceConnectorModel`
- `WorkspaceBoardIngestRequestModel`
- `WorkspaceBoardSelectionIngestRequestModel`
- `WorkspaceIngestResponseModel`
- `WorkspaceGraphNodeModel`
- `WorkspaceGraphEdgeModel`
- `WorkspaceGraphResponseModel`
- `WorkspaceNotePickerItemModel`
- `WorkspaceGraphPickerItemModel`

## 11. Implementation status and next order

### Implemented foundation

- workspace models in `src/am_server/models.py`
- `workspace.py` routes for bootstrap, notes, boards, graph picker, graph
  neighborhoods, full-board ingest, and selection ingest
- note CRUD with Markdown-vault mirroring and git-backed note history/revert
- board save/load through the compatibility `tldraw_document` field
- first-party note-card and connector artifacts derived from
  `agentic_canvas`
- manual ingest request validation for selected object and connector ids
- local workspace-store graph views for board, note, and entity neighborhoods

### Still pending

- rename the persisted board document field away from `tldraw_document`
- add an explicit `CanvasIngestionPipeline` / Neo4j projection path
- add canvas-native note picker placement and richer graph-reference objects
- add autosave or dirty-state persistence guardrails

### Next practical build step

- keep the first-party canvas runtime, add save-state guardrails, and project
  curated saved board artifacts into Neo4j through a manual publish flow

## 12. Success criteria

This spec is successful if the product can do all of the following cleanly:

- place any document-store page on the canvas as a note-backed card
- drag stable connector arrows between canvas objects
- save messy draft boards without polluting the graph
- manually ingest a whole board or a selected slice
- project connector intent into meaningful graph edges
- reopen graph results on the canvas as reference objects

## 13. Immediate next coding target

The next practical build step should be:

1. add autosave or a visible dirty/saved/error state
2. add a canvas-side note picker / command palette
3. replace simple ingest with a publish review dialog
4. project approved note cards and connectors into Neo4j

That sequence builds on the existing implementation without treating the legacy
field name or local graph view as proof that graph publication is complete.

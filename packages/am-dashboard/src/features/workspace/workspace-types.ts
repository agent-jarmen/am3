/**
 * Workspace-specific API contracts used by the dashboard's note/canvas shell.
 *
 * These types intentionally mirror the backend route payloads. The workspace
 * feature should evolve as a thin client over `desktop_shell` proxy routes,
 * not as a second source of truth for what a note, board, connector, or graph
 * neighborhood means.
 */

export type WorkspaceFeatureFlags = {
  notes: boolean;
  boards: boolean;
  connectors: boolean;
  graph_view: boolean;
  manual_ingest: boolean;
  auto_ingest: boolean;
};

export type WorkspaceBootstrapPayload = {
  status: "ok";
  workspace: {
    workspace_id: string;
    default_project_id?: string | null;
    features: WorkspaceFeatureFlags;
  };
};

export type WorkspaceNoteDocument = {
  note_id: string;
  workspace_id: string;
  project_id?: string | null;
  slug: string;
  title: string;
  body_markdown: string;
  summary?: string | null;
  tags: string[];
  entity_hints: string[];
  source: string;
  created_at: string;
  updated_at: string;
  archived_at?: string | null;
  graph_status: string;
};

export type WorkspaceNotePickerItem = {
  note_id: string;
  title: string;
  summary?: string | null;
  tags: string[];
};

export type WorkspaceNoteHistoryItem = {
  sha: string;
  timestamp: string;
  subject: string;
};

export type WorkspaceNoteAgentEditPayload = {
  status: "ok";
  provider: "openrouter" | "local_fallback";
  model: string;
  fallback: boolean;
  proposed_markdown: string;
  error: string | null;
};

export type WorkspaceBoardObject = {
  object_id: string;
  board_id: string;
  workspace_id: string;
  project_id?: string | null;
  object_type: string;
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

export type WorkspaceConnector = {
  connector_id: string;
  board_id: string;
  workspace_id: string;
  project_id?: string | null;
  from_object_id: string;
  to_object_id: string;
  connector_type: string;
  relation_intent: string;
  custom_label?: string | null;
  user_authored_summary?: string | null;
  ingest_eligible: boolean;
  created_at: string;
  updated_at: string;
};

export type WorkspaceBoard = {
  board_id: string;
  workspace_id: string;
  project_id?: string | null;
  title: string;
  description?: string | null;
  tags: string[];
  board_type: string;
  board_state: string;
  tldraw_document: Record<string, unknown>;
  objects: WorkspaceBoardObject[];
  connectors: WorkspaceConnector[];
  object_count: number;
  connector_count: number;
  created_at: string;
  updated_at: string;
  ingested_at?: string | null;
  graph_status: string;
};

export type WorkspaceBoardSummary = Omit<WorkspaceBoard, "objects" | "connectors">;

export type WorkspaceBoardDocumentPayload = {
  status: "ok";
  board: WorkspaceBoard;
  objects: WorkspaceBoardObject[];
  connectors: WorkspaceConnector[];
};

export type WorkspaceGraphPickerItem = {
  item_type: string;
  entity_name?: string | null;
  source_id?: string | null;
  title: string;
  summary?: string | null;
  relation_count?: number | null;
};

export type WorkspaceGraphNode = {
  node_id: string;
  node_type: string;
  title: string;
  subtitle?: string | null;
  metadata: Record<string, unknown>;
};

export type WorkspaceGraphEdge = {
  edge_id: string;
  from_node_id: string;
  to_node_id: string;
  relation_type: string;
  label?: string | null;
  metadata: Record<string, unknown>;
};

export type WorkspaceGraphSeed = {
  seed_type: string;
  seed_id: string;
  title: string;
};

export type WorkspaceGraphPayload = {
  status: "ok";
  seed: WorkspaceGraphSeed;
  nodes: WorkspaceGraphNode[];
  edges: WorkspaceGraphEdge[];
};

export type WorkspaceIngestPayload = {
  ingest_id: string;
  ingest_scope: string;
  board_id: string;
  workspace_id: string;
  project_id?: string | null;
  title: string;
  summary: string;
  tags: string[];
  maturity: string;
  object_ids: string[];
  connector_ids: string[];
  object_count: number;
  connector_count: number;
  entity_count: number;
  relation_count: number;
  graph_status: string;
  ingested_at: string;
};

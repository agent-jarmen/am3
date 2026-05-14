import type {
  WorkspaceBoardDocumentPayload,
  WorkspaceBoardSummary,
  WorkspaceBootstrapPayload,
  WorkspaceGraphPayload,
  WorkspaceGraphPickerItem,
  WorkspaceIngestPayload,
  WorkspaceNoteAgentEditPayload,
  WorkspaceNoteDocument,
  WorkspaceNoteHistoryItem,
  WorkspaceNotePickerItem,
} from "./workspace-types";

export type WorkspaceCanvasChatPayload = {
  status: "ok";
  provider: "openrouter" | "local_fallback";
  model: string;
  fallback: boolean;
  answer: string;
  error: string | null;
};

/**
 * Small API layer for the workspace feature surface.
 *
 * The dashboard bundle talks only to `desktop_shell` proxy routes under
 * `/api/workspace/*`. That keeps backend authentication and upstream URL
 * selection in Python while React focuses on rendering product state.
 */

async function fetchWorkspaceJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`Workspace request failed for ${path}: ${response.status} ${detail}`);
  }
  return (await response.json()) as T;
}

export async function fetchWorkspaceBootstrap(
  workspaceId = "default",
): Promise<WorkspaceBootstrapPayload> {
  return fetchWorkspaceJson<WorkspaceBootstrapPayload>(
    `/api/workspace/bootstrap?workspace_id=${encodeURIComponent(workspaceId)}`,
  );
}

export async function sendWorkspaceCanvasChat(payload: {
  workspace_id: string;
  board_id?: string | null;
  prompt: string;
  canvas_context: string;
  model?: string;
  agent_mode?: "agentic-memory" | "openclaw";
}): Promise<WorkspaceCanvasChatPayload> {
  return fetchWorkspaceJson<WorkspaceCanvasChatPayload>("/api/workspace/canvas/chat", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchWorkspaceNotes(
  workspaceId = "default",
): Promise<WorkspaceNoteDocument[]> {
  const payload = await fetchWorkspaceJson<{ status: "ok"; notes: WorkspaceNoteDocument[] }>(
    `/api/workspace/notes?workspace_id=${encodeURIComponent(workspaceId)}`,
  );
  return payload.notes;
}

export async function createWorkspaceNote(
  payload: {
    workspace_id: string;
    project_id?: string | null;
    title: string;
    body_markdown: string;
    summary?: string | null;
    tags?: string[];
    entity_hints?: string[];
    source?: string;
  },
): Promise<WorkspaceNoteDocument> {
  const response = await fetchWorkspaceJson<{ status: "ok"; note: WorkspaceNoteDocument }>(
    "/api/workspace/notes",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
  return response.note;
}

export async function updateWorkspaceNote(
  noteId: string,
  payload: {
    workspace_id: string;
    project_id?: string | null;
    title: string;
    body_markdown: string;
    summary?: string | null;
    tags?: string[];
    entity_hints?: string[];
    source?: string;
  },
): Promise<WorkspaceNoteDocument> {
  const response = await fetchWorkspaceJson<{ status: "ok"; note: WorkspaceNoteDocument }>(
    `/api/workspace/notes/${encodeURIComponent(noteId)}`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    },
  );
  return response.note;
}

export async function fetchWorkspaceNoteHistory(
  noteId: string,
  workspaceId = "default",
): Promise<WorkspaceNoteHistoryItem[]> {
  const payload = await fetchWorkspaceJson<{ status: "ok"; items: WorkspaceNoteHistoryItem[] }>(
    `/api/workspace/notes/${encodeURIComponent(noteId)}/history?workspace_id=${encodeURIComponent(workspaceId)}`,
  );
  return payload.items;
}

export async function revertWorkspaceNote(
  noteId: string,
  payload: {
    workspace_id: string;
    revision: string;
  },
): Promise<WorkspaceNoteDocument> {
  const response = await fetchWorkspaceJson<{ status: "ok"; note: WorkspaceNoteDocument }>(
    `/api/workspace/notes/${encodeURIComponent(noteId)}/revert`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
  return response.note;
}

export async function requestWorkspaceNoteAgentEdit(
  noteId: string,
  payload: {
    workspace_id: string;
    instruction: string;
    canvas_context?: string;
    model?: string;
    agent_mode?: "agentic-memory" | "openclaw";
  },
): Promise<WorkspaceNoteAgentEditPayload> {
  return fetchWorkspaceJson<WorkspaceNoteAgentEditPayload>(
    `/api/workspace/notes/${encodeURIComponent(noteId)}/agent-edit`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function fetchWorkspaceNotePicker(
  workspaceId = "default",
): Promise<WorkspaceNotePickerItem[]> {
  const payload = await fetchWorkspaceJson<{ status: "ok"; items: WorkspaceNotePickerItem[] }>(
    `/api/workspace/notes/picker?workspace_id=${encodeURIComponent(workspaceId)}`,
  );
  return payload.items;
}

export async function fetchWorkspaceBoards(
  workspaceId = "default",
): Promise<WorkspaceBoardSummary[]> {
  const payload = await fetchWorkspaceJson<{ status: "ok"; boards: WorkspaceBoardSummary[] }>(
    `/api/workspace/boards?workspace_id=${encodeURIComponent(workspaceId)}`,
  );
  return payload.boards;
}

export async function createWorkspaceBoard(
  payload: {
    workspace_id: string;
    project_id?: string | null;
    title: string;
    description?: string | null;
    tags?: string[];
    board_type?: string;
    board_state?: string;
    tldraw_document?: Record<string, unknown>;
    objects?: Array<Record<string, unknown>>;
    connectors?: Array<Record<string, unknown>>;
  },
): Promise<WorkspaceBoardDocumentPayload["board"]> {
  const response = await fetchWorkspaceJson<{ status: "ok"; board: WorkspaceBoardDocumentPayload["board"] }>(
    "/api/workspace/boards",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
  return response.board;
}

export async function fetchWorkspaceBoard(
  boardId: string,
  workspaceId = "default",
): Promise<WorkspaceBoardDocumentPayload> {
  return fetchWorkspaceJson<WorkspaceBoardDocumentPayload>(
    `/api/workspace/boards/${encodeURIComponent(boardId)}?workspace_id=${encodeURIComponent(workspaceId)}`,
  );
}

export async function saveWorkspaceBoard(
  boardId: string,
  payload: {
    workspace_id: string;
    project_id?: string | null;
    title: string;
    description?: string | null;
    tags?: string[];
    board_type?: string;
    board_state?: string;
    tldraw_document?: Record<string, unknown>;
    objects?: Array<Record<string, unknown>>;
    connectors?: Array<Record<string, unknown>>;
  },
): Promise<WorkspaceBoardDocumentPayload["board"]> {
  const response = await fetchWorkspaceJson<{ status: "ok"; board: WorkspaceBoardDocumentPayload["board"] }>(
    `/api/workspace/boards/${encodeURIComponent(boardId)}`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    },
  );
  return response.board;
}

export async function fetchWorkspaceGraphPicker(
  query: string,
  workspaceId = "default",
): Promise<WorkspaceGraphPickerItem[]> {
  const payload = await fetchWorkspaceJson<{ status: "ok"; items: WorkspaceGraphPickerItem[] }>(
    `/api/workspace/graph/picker?q=${encodeURIComponent(query)}&workspace_id=${encodeURIComponent(workspaceId)}`,
  );
  return payload.items;
}

export async function fetchBoardGraph(
  boardId: string,
  workspaceId = "default",
): Promise<WorkspaceGraphPayload> {
  return fetchWorkspaceJson<WorkspaceGraphPayload>(
    `/api/workspace/graph/board/${encodeURIComponent(boardId)}?workspace_id=${encodeURIComponent(workspaceId)}`,
  );
}

export async function fetchExploreGraph(
  workspaceId = "default",
  limit = 150,
  repoId?: string | null,
  projectId?: string | null,
): Promise<WorkspaceGraphPayload> {
  const params = new URLSearchParams();
  params.set("workspace_id", workspaceId);
  params.set("limit", String(limit));
  if (repoId) params.set("repo_id", repoId);
  if (projectId) params.set("project_id", projectId);
  return fetchWorkspaceJson<WorkspaceGraphPayload>(
    `/api/workspace/graph/explore?${params.toString()}`,
  );
}

export async function fetchWorkspaceRepos(): Promise<Array<{ repo_id: string; count: number }>> {
  const payload = await fetchWorkspaceJson<{ status: "ok"; repos: Array<{ repo_id: string; count: number }> }>(
    "/api/workspace/graph/repos",
  );
  return payload.repos;
}

export async function fetchWorkspaceProjects(): Promise<Array<{ project_id: string; count: number }>> {
  const payload = await fetchWorkspaceJson<{ status: "ok"; projects: Array<{ project_id: string; count: number }> }>(
    "/api/workspace/graph/projects",
  );
  return payload.projects;
}

export async function fetchNoteGraph(
  noteId: string,
  workspaceId = "default",
): Promise<WorkspaceGraphPayload> {
  return fetchWorkspaceJson<WorkspaceGraphPayload>(
    `/api/workspace/graph/note/${encodeURIComponent(noteId)}?workspace_id=${encodeURIComponent(workspaceId)}`,
  );
}

export async function ingestWorkspaceBoard(
  boardId: string,
  payload: {
    title: string;
    ingest_type: string;
    summary: string;
    workspace_id: string;
    project_id?: string | null;
    tags?: string[];
    maturity: string;
    include_note_cards?: boolean;
    include_connectors?: boolean;
    include_agent_artifacts?: boolean;
    include_graph_references?: boolean;
    entity_hints?: string[];
  },
): Promise<WorkspaceIngestPayload> {
  return fetchWorkspaceJson<WorkspaceIngestPayload>(
    `/api/workspace/boards/${encodeURIComponent(boardId)}/ingest`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

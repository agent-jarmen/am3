import { Suspense, lazy, startTransition, useState, useEffect } from "react";
import type { FormEvent, JSX } from "react";
import {
  createWorkspaceBoard,
  createWorkspaceNote,
  fetchBoardGraph,
  fetchExploreGraph,
  fetchNoteGraph,
  fetchWorkspaceBoard,
  fetchWorkspaceBoards,
  fetchWorkspaceBootstrap,
  fetchWorkspaceGraphPicker,
  fetchWorkspaceNoteHistory,
  fetchWorkspaceNotePicker,
  fetchWorkspaceNotes,
  ingestWorkspaceBoard,
  requestWorkspaceNoteAgentEdit,
  revertWorkspaceNote,
  saveWorkspaceBoard,
  updateWorkspaceNote,
} from "./workspace-api";
import type {
  WorkspaceBoardDocumentPayload,
  WorkspaceBoardSummary,
  WorkspaceBootstrapPayload,
  WorkspaceGraphPayload,
  WorkspaceGraphPickerItem,
  WorkspaceNoteDocument,
  WorkspaceNoteHistoryItem,
  WorkspaceNotePickerItem,
} from "./workspace-types";
import {
  WorkspaceInfiniteCanvas,
  type WorkspaceCanvasToolId,
} from "./canvas/WorkspaceInfiniteCanvas";
import { AgentChatPopup } from "./agent-chat/AgentChatPopup";
import { WorkspaceExcalidrawPlugin } from "./excalidraw/WorkspaceExcalidrawPlugin";
import { G6Graph } from "./g6/g6-graph";
import {
  AGENTIC_MEMORY_AGENT_BINDING,
  type WorkspaceAgentBinding,
} from "./workspace-agent";
import {
  addNoteToCanvasDocument,
  createEmptyCanvasDocument,
  deriveWorkspaceArtifactsFromCanvasDocument,
  parseWorkspaceCanvasDocument,
  serializeWorkspaceCanvasDocument,
  summarizeCanvasForChat,
  type WorkspaceCanvasDocument,
} from "./canvas/canvas-document";

const MarkdownNoteEditor = lazy(() =>
  import("./MarkdownNoteEditor").then((module) => ({ default: module.MarkdownNoteEditor })),
);

type WorkspacePaneState = {
  bootstrap: WorkspaceBootstrapPayload;
  notes: WorkspaceNoteDocument[];
  notePicker: WorkspaceNotePickerItem[];
  boards: WorkspaceBoardSummary[];
};

type WorkspacePaneProps = {
  mode?: "default" | "canvas" | "draw";
  initialBoardId?: string | null;
  agentBinding?: WorkspaceAgentBinding;
  showFloatingChat?: boolean;
};

const WORKSPACE_CANVAS_TOOLS: Array<{ id: WorkspaceCanvasToolId; label: string; title: string; icon: JSX.Element }> = [
  { id: "select", label: "Select", title: "Select and move canvas objects", icon: (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M3 2l10 6-4 1-1 4-5-11z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round"/></svg>
  )},
  { id: "pan", label: "Pan", title: "Pan around the infinite canvas", icon: (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M8 2v12M2 8h12" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/><circle cx="8" cy="8" r="1.5" fill="currentColor"/></svg>
  )},
  { id: "connect", label: "Connect", title: "Connect two cards with a graph edge", icon: (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M4 4h3v3M9 9h3v3" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/><path d="M7 7l2 2" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/></svg>
  )},
  { id: "workspace-note", label: "Note", title: "Create or place a Markdown-backed note card", icon: (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M3 2h10v12H3V2z" stroke="currentColor" strokeWidth="1.5"/><path d="M5 5h6M5 8h6M5 11h4" stroke="currentColor" strokeWidth="1" strokeLinecap="round"/></svg>
  )},
];

/**
 * First dashboard workspace pane.
 *
 * This component is intentionally product-oriented rather than canvas-oriented.
 * The current slice proves the end-to-end contract for:
 *
 * - note-backed documents
 * - board-backed canvas assets
 * - graph neighborhoods for notes and boards
 * - manual-first ingest controls
 *
 * The board detail and canvas mode now use the first-party workspace canvas,
 * while the backend still stores the document in the legacy
 * `tldraw_document` field until the API contract is renamed.
 */
export function WorkspacePane({
  mode = "default",
  initialBoardId = null,
  agentBinding = AGENTIC_MEMORY_AGENT_BINDING,
  showFloatingChat = false,
}: WorkspacePaneProps): JSX.Element {
  const [workspaceId, setWorkspaceId] = useState("default");
  const [workspaceIdInput, setWorkspaceIdInput] = useState("default");
  const [projectId, setProjectId] = useState<string>("");
  const [data, setData] = useState<WorkspacePaneState | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [selectedNoteId, setSelectedNoteId] = useState<string | null>(null);
  const [selectedBoardId, setSelectedBoardId] = useState<string | null>(null);
  const [selectedBoardDocument, setSelectedBoardDocument] = useState<WorkspaceBoardDocumentPayload | null>(null);
  const [workspaceCanvasTool, setWorkspaceCanvasTool] = useState<WorkspaceCanvasToolId>("select");
  const [workspaceCanvasDocument, setWorkspaceCanvasDocument] = useState<WorkspaceCanvasDocument | null>(null);
  const [selectedCanvasObjectId, setSelectedCanvasObjectId] = useState<string | null>(null);
  const [selectedCanvasConnectorId, setSelectedCanvasConnectorId] = useState<string | null>(null);
  const [canvasUndoStack, setCanvasUndoStack] = useState<WorkspaceCanvasDocument[]>([]);
  const [isCanvasDrawerOpen, setIsCanvasDrawerOpen] = useState(false);
  const [isCreatingCanvas, setIsCreatingCanvas] = useState(false);
  const [graph, setGraph] = useState<WorkspaceGraphPayload | null>(null);
  const [graphLabel, setGraphLabel] = useState("No graph loaded yet.");
  const [graphSearchQuery, setGraphSearchQuery] = useState("");
  const [graphSearchResults, setGraphSearchResults] = useState<WorkspaceGraphPickerItem[]>([]);
  const [lastIngestMessage, setLastIngestMessage] = useState<string | null>(null);

  const [selectedRepoId, setSelectedRepoId] = useState<string | null>(null);
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null);


  const [newNoteTitle, setNewNoteTitle] = useState("");
  const [newNoteSummary, setNewNoteSummary] = useState("");
  const [newNoteBody, setNewNoteBody] = useState("");
  const [newNoteTags, setNewNoteTags] = useState("");
  const [isNoteEditorOpen, setIsNoteEditorOpen] = useState(false);
  const [noteDraftSummary, setNoteDraftSummary] = useState("");
  const [noteDraftBody, setNoteDraftBody] = useState("");
  const [noteDraftTags, setNoteDraftTags] = useState("");
  const [noteHistory, setNoteHistory] = useState<WorkspaceNoteHistoryItem[]>([]);
  const [isSavingNote, setIsSavingNote] = useState(false);
  const [isLoadingNoteHistory, setIsLoadingNoteHistory] = useState(false);
  const [agentEditInstruction, setAgentEditInstruction] = useState("");
  const [agentEditProposal, setAgentEditProposal] = useState<string | null>(null);
  const [agentEditMessage, setAgentEditMessage] = useState<string | null>(null);
  const [isAgentEditLoading, setIsAgentEditLoading] = useState(false);

  const [newBoardTitle, setNewBoardTitle] = useState("");
  const [newBoardDescription, setNewBoardDescription] = useState("");
  const [newBoardTags, setNewBoardTags] = useState("");

  useEffect(() => {
    if (!data || !selectedNoteId) {
      setNoteDraftSummary("");
      setNoteDraftBody("");
      setNoteDraftTags("");
      setNoteHistory([]);
      return;
    }

    const selected = data.notes.find((note) => note.note_id === selectedNoteId);
    if (!selected) {
      return;
    }
    setNoteDraftSummary(selected.summary ?? "");
    setNoteDraftBody(selected.body_markdown);
    setNoteDraftTags(selected.tags.join(", "));
    setAgentEditProposal(null);
    setAgentEditMessage(null);
  }, [data, selectedNoteId]);

  async function hydrate(currentWorkspaceId: string, preserveSelection = true): Promise<void> {
    const [bootstrap, notes, notePicker, boards] = await Promise.all([
      fetchWorkspaceBootstrap(currentWorkspaceId),
      fetchWorkspaceNotes(currentWorkspaceId),
      fetchWorkspaceNotePicker(currentWorkspaceId),
      fetchWorkspaceBoards(currentWorkspaceId),
    ]);

    startTransition(() => {
      setData({ bootstrap, notes, notePicker, boards });
      setWorkspaceIdInput(currentWorkspaceId);
      setProjectId((current) => current || bootstrap.workspace.default_project_id || "");

      if (!preserveSelection) {
        setSelectedNoteId(notes[0]?.note_id ?? null);
        setSelectedBoardId(
          (initialBoardId && boards.some((board) => board.board_id === initialBoardId) && initialBoardId) ||
            boards[0]?.board_id ||
            null,
        );
        return;
      }

      setSelectedNoteId((current) =>
        current && notes.some((note) => note.note_id === current) ? current : notes[0]?.note_id ?? null,
      );
      setSelectedBoardId((current) =>
        current && boards.some((board) => board.board_id === current) ? current : boards[0]?.board_id ?? null,
      );
    });
  }

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        await hydrate(workspaceId, false);
        if (!cancelled) {
          setError(null);
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(loadError instanceof Error ? loadError.message : String(loadError));
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
          setIsRefreshing(false);
        }
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [workspaceId]);

  useEffect(() => {
    if (!data || mode === "canvas") {
      return;
    }
    // Load the explore graph on first mount — random Ladybug sample every time
    if (!graph) {
      async function seedGraph() {
        try {
          // Read scope filters from URL so the shell sidebar can drive them
          let repoId: string | null = null;
          let projectId: string | null = null;
          if (typeof window !== "undefined") {
            const params = new URLSearchParams(window.location.search);
            repoId = params.get("repo_id") || null;
            projectId = params.get("project_id") || null;
          }
          setSelectedRepoId(repoId);
          setSelectedProjectId(projectId);
          const nextGraph = await fetchExploreGraph(workspaceId, 150, repoId, projectId);
          setGraph(nextGraph);
          setGraphLabel(`Graph view — ${nextGraph.nodes.length} nodes, ${nextGraph.edges.length} edges.`);
          setLastIngestMessage(null);
        } catch (seedError) {
          setError(seedError instanceof Error ? seedError.message : String(seedError));
        }
      }
      void seedGraph();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, mode]);

  // Re-load graph when URL scope params change (driven by shell sidebar)
  useEffect(() => {
    if (!data || mode === "canvas" || !graph) {
      return;
    }
    let repoId: string | null = null;
    let projectId: string | null = null;
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      repoId = params.get("repo_id") || null;
      projectId = params.get("project_id") || null;
    }
    if (repoId !== selectedRepoId || projectId !== selectedProjectId) {
      setSelectedRepoId(repoId);
      setSelectedProjectId(projectId);
      async function reloadGraph() {
        try {
          const nextGraph = await fetchExploreGraph(workspaceId, 150, repoId, projectId);
          setGraph(nextGraph);
          setGraphLabel(`Graph view — ${nextGraph.nodes.length} nodes, ${nextGraph.edges.length} edges.`);
          setLastIngestMessage(null);
        } catch (err) {
          setError(err instanceof Error ? err.message : String(err));
        }
      }
      void reloadGraph();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [typeof window !== "undefined" ? window.location.search : ""]);

  useEffect(() => {
    let cancelled = false;

    async function loadBoardDocument() {
      if (!selectedBoardId) {
        setSelectedBoardDocument(null);
        setWorkspaceCanvasDocument(null);
        setSelectedCanvasObjectId(null);
        setSelectedCanvasConnectorId(null);
        setCanvasUndoStack([]);
        return;
      }

      try {
        setWorkspaceCanvasDocument(null);
        setSelectedCanvasObjectId(null);
        setSelectedCanvasConnectorId(null);
        setCanvasUndoStack([]);
        const nextBoard = await fetchWorkspaceBoard(selectedBoardId, workspaceId);
        if (!cancelled) {
          setSelectedBoardDocument(nextBoard);
          setWorkspaceCanvasDocument(parseWorkspaceCanvasDocument(nextBoard.board.tldraw_document));
        }
      } catch (loadError) {
        if (!cancelled) {
          setSelectedBoardDocument(null);
          setError(loadError instanceof Error ? loadError.message : String(loadError));
        }
      }
    }

    loadBoardDocument();
    return () => {
      cancelled = true;
    };
  }, [selectedBoardId, workspaceId]);

  useEffect(() => {
    function handleCanvasEditKeys(event: KeyboardEvent): void {
      if (isEditableKeyboardTarget(event.target)) {
        return;
      }

      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z") {
        event.preventDefault();
        handleUndoCanvasChange();
        return;
      }

      if (event.key === "Delete" || event.key === "Backspace") {
        if (selectedCanvasObjectId || selectedCanvasConnectorId) {
          event.preventDefault();
          handleDeleteSelectedCanvasElement();
        }
      }
    }

    window.addEventListener("keydown", handleCanvasEditKeys);
    return () => window.removeEventListener("keydown", handleCanvasEditKeys);
  }, [workspaceCanvasDocument, selectedCanvasObjectId, selectedCanvasConnectorId]);

  async function handleRefresh(): Promise<void> {
    setIsRefreshing(true);
    try {
      await hydrate(workspaceId);
      setError(null);
    } catch (refreshError) {
      setError(refreshError instanceof Error ? refreshError.message : String(refreshError));
    } finally {
      setIsRefreshing(false);
    }
  }

  function handleApplyWorkspace(): void {
    const nextWorkspaceId = workspaceIdInput.trim() || "default";
    if (nextWorkspaceId === workspaceId) {
      void handleRefresh();
      return;
    }
    setIsLoading(true);
    setWorkspaceId(nextWorkspaceId);
    setSelectedBoardDocument(null);
    setWorkspaceCanvasDocument(null);
    setSelectedCanvasObjectId(null);
    setSelectedCanvasConnectorId(null);
    setCanvasUndoStack([]);
    setGraph(null);
    setGraphSearchResults([]);
    setGraphLabel("No graph loaded yet.");
    setLastIngestMessage(null);
  }

  async function handleCreateNote(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();

    try {
      const note = await createWorkspaceNote({
        workspace_id: workspaceId,
        project_id: projectId || null,
        title: newNoteTitle.trim(),
        summary: newNoteSummary.trim() || null,
        body_markdown: newNoteBody.trim(),
        tags: parseCsvField(newNoteTags),
        entity_hints: [],
        source: "dashboard_shell",
      });

      setNewNoteTitle("");
      setNewNoteSummary("");
      setNewNoteBody("");
      setNewNoteTags("");
      await hydrate(workspaceId);
      setSelectedNoteId(note.note_id);
      setIsNoteEditorOpen(true);
      setLastIngestMessage(null);
    } catch (createError) {
      setError(createError instanceof Error ? createError.message : String(createError));
    }
  }

  async function handleOpenNoteEditor(noteId: string): Promise<void> {
    setSelectedNoteId(noteId);
    setIsNoteEditorOpen(true);
    setIsLoadingNoteHistory(true);
    setAgentEditProposal(null);
    setAgentEditMessage(null);

    try {
      const items = await fetchWorkspaceNoteHistory(noteId, workspaceId);
      setNoteHistory(items);
    } catch (historyError) {
      setError(historyError instanceof Error ? historyError.message : String(historyError));
    } finally {
      setIsLoadingNoteHistory(false);
    }
  }

  async function handleSaveSelectedNote(): Promise<void> {
    if (!selectedNote) {
      return;
    }

    setIsSavingNote(true);
    try {
      await updateWorkspaceNote(selectedNote.note_id, {
        workspace_id: workspaceId,
        project_id: selectedNote.project_id ?? (projectId || null),
        title: deriveTitleFromMarkdown(noteDraftBody),
        summary: noteDraftSummary.trim() || null,
        body_markdown: noteDraftBody,
        tags: parseCsvField(noteDraftTags),
        entity_hints: selectedNote.entity_hints,
        source: selectedNote.source,
      });
      await hydrate(workspaceId);
      const items = await fetchWorkspaceNoteHistory(selectedNote.note_id, workspaceId);
      setNoteHistory(items);
      setAgentEditProposal(null);
      setLastIngestMessage("Saved note to the git-backed workspace vault.");
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : String(saveError));
    } finally {
      setIsSavingNote(false);
    }
  }

  async function handleRequestAgentNoteEdit(): Promise<void> {
    if (!selectedNote || !agentEditInstruction.trim()) {
      return;
    }

    setIsAgentEditLoading(true);
    setAgentEditMessage(null);
    try {
      const response = await requestWorkspaceNoteAgentEdit(selectedNote.note_id, {
        workspace_id: workspaceId,
        instruction: agentEditInstruction.trim(),
        canvas_context: summarizeCanvasForChat(workspaceCanvasDocument, selectedBoardDocument),
        model: "openrouter/free",
        agent_mode: agentBinding.mode,
      });
      setAgentEditProposal(response.proposed_markdown);
      setAgentEditMessage(
        response.fallback
          ? `Generated ${agentBinding.noteEditSourceLabel} fallback proposal: ${response.error ?? "OpenRouter unavailable."}`
          : `Generated ${agentBinding.noteEditSourceLabel} proposal with ${response.provider} ${response.model}.`,
      );
    } catch (editError) {
      setError(editError instanceof Error ? editError.message : String(editError));
    } finally {
      setIsAgentEditLoading(false);
    }
  }

  function handleApplyAgentProposal(): void {
    if (!agentEditProposal) {
      return;
    }
    setNoteDraftBody(agentEditProposal);
    setAgentEditProposal(null);
    setAgentEditMessage("Proposal copied into the editor. Save the note to commit it.");
  }

  async function handleRevertSelectedNote(revision: string): Promise<void> {
    if (!selectedNote) {
      return;
    }

    setIsSavingNote(true);
    try {
      await revertWorkspaceNote(selectedNote.note_id, {
        workspace_id: workspaceId,
        revision,
      });
      await hydrate(workspaceId);
      const items = await fetchWorkspaceNoteHistory(selectedNote.note_id, workspaceId);
      setNoteHistory(items);
      setLastIngestMessage("Reverted note from git history.");
    } catch (revertError) {
      setError(revertError instanceof Error ? revertError.message : String(revertError));
    } finally {
      setIsSavingNote(false);
    }
  }

  async function handleCreateBoard(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();

    try {
      const board = await createWorkspaceBoard({
        workspace_id: workspaceId,
        project_id: projectId || null,
        title: newBoardTitle.trim(),
        description: newBoardDescription.trim() || null,
        tags: parseCsvField(newBoardTags),
        board_type: "knowledge_canvas",
        board_state: "draft",
        tldraw_document: {},
        objects: [],
        connectors: [],
      });

      setNewBoardTitle("");
      setNewBoardDescription("");
      setNewBoardTags("");
      await hydrate(workspaceId);
      setSelectedBoardId(board.board_id);
      setLastIngestMessage(null);
    } catch (createError) {
      setError(createError instanceof Error ? createError.message : String(createError));
    }
  }

  /**
   * Create a blank board directly from the full-screen canvas surface.
   *
   * The canvas hostname is meant to feel like an app, not a dashboard drilldown.
   * This helper gives the empty state and top bar a one-click path into a real
   * persisted board using the same backend route as the more detailed
   * dashboard form below.
   */
  async function handleCreateBlankCanvas(): Promise<void> {
    setIsCreatingCanvas(true);

    try {
      const nextCanvasNumber = (data?.boards.length ?? 0) + 1;
      const board = await createWorkspaceBoard({
        workspace_id: workspaceId,
        project_id: projectId || null,
        title: `Untitled canvas ${nextCanvasNumber}`,
        description: "Blank workspace canvas created from the full-screen canvas view.",
        tags: ["workspace", "canvas"],
        board_type: "knowledge_canvas",
        board_state: "draft",
        tldraw_document: {},
        objects: [],
        connectors: [],
      });

      await hydrate(workspaceId);
      setSelectedBoardId(board.board_id);
      setLastIngestMessage(null);
      setError(null);
    } catch (createError) {
      setError(createError instanceof Error ? createError.message : String(createError));
    } finally {
      setIsCreatingCanvas(false);
    }
  }

  /**
   * Create the fastest useful first-run canvas: a persisted board plus one
   * Markdown-backed note card already placed on it.
   *
   * The workspace product is document-first, so this action intentionally
   * creates a real note instead of drawing a disposable sticky. It then saves
   * the board immediately so a refresh or future graph ingest sees the card as
   * durable canvas material.
   */
  async function handleCreateCanvasWithStarterNote(): Promise<void> {
    setIsCreatingCanvas(true);

    try {
      const nextCanvasNumber = (data?.boards.length ?? 0) + 1;
      const board = await createWorkspaceBoard({
        workspace_id: workspaceId,
        project_id: projectId || null,
        title: `Untitled canvas ${nextCanvasNumber}`,
        description: "Workspace canvas created with a starter Markdown note.",
        tags: ["workspace", "canvas"],
        board_type: "knowledge_canvas",
        board_state: "working",
        tldraw_document: serializeWorkspaceCanvasDocument(createEmptyCanvasDocument()),
        objects: [],
        connectors: [],
      });

      const note = await createWorkspaceNote({
        workspace_id: workspaceId,
        project_id: projectId || null,
        title: `Canvas note ${(data?.notes.length ?? 0) + 1}`,
        summary: "Starter note created from the full-screen canvas empty state.",
        body_markdown: "# Canvas note\n\nUse this note as the first anchor for the workspace canvas.",
        tags: ["workspace", "canvas"],
        entity_hints: [],
        source: "dashboard_shell",
      });

      const nextDocument = addNoteToCanvasDocument(createEmptyCanvasDocument(), note);
      const { objects, connectors } = deriveWorkspaceArtifactsFromCanvasDocument(
        nextDocument,
        board,
        workspaceId,
        projectId || board.project_id || null,
      );

      await saveWorkspaceBoard(board.board_id, {
        workspace_id: workspaceId,
        project_id: board.project_id ?? projectId ?? null,
        title: board.title,
        description: board.description ?? null,
        tags: board.tags,
        board_type: board.board_type,
        board_state: "working",
        tldraw_document: serializeWorkspaceCanvasDocument(nextDocument),
        objects,
        connectors,
      });

      const nextBoardDocument = await fetchWorkspaceBoard(board.board_id, workspaceId);
      await hydrate(workspaceId);
      setSelectedBoardId(board.board_id);
      setSelectedBoardDocument(nextBoardDocument);
      setWorkspaceCanvasDocument(parseWorkspaceCanvasDocument(nextBoardDocument.board.tldraw_document));
      setSelectedNoteId(note.note_id);
      setSelectedCanvasObjectId(Object.keys(nextDocument.objects).at(-1) ?? null);
      setSelectedCanvasConnectorId(null);
      setCanvasUndoStack([]);
      setWorkspaceCanvasTool("select");
      setLastIngestMessage("Created a new canvas with a starter Markdown note.");
      setError(null);
    } catch (createError) {
      setError(createError instanceof Error ? createError.message : String(createError));
    } finally {
      setIsCreatingCanvas(false);
    }
  }

  async function handleLoadNoteGraph(noteId: string): Promise<void> {
    try {
      const nextGraph = await fetchNoteGraph(noteId, workspaceId);
      setGraph(nextGraph);
      setGraphLabel(`Graph view centered on note ${nextGraph.seed.title}.`);
      setSelectedNoteId(noteId);
      setLastIngestMessage(null);
    } catch (graphError) {
      setError(graphError instanceof Error ? graphError.message : String(graphError));
    }
  }

  async function handleLoadBoardGraph(boardId: string): Promise<void> {
    try {
      const nextGraph = await fetchBoardGraph(boardId, workspaceId);
      setGraph(nextGraph);
      setGraphLabel(`Graph view centered on board ${nextGraph.seed.title}.`);
      setSelectedBoardId(boardId);
      setLastIngestMessage(null);
    } catch (graphError) {
      setError(graphError instanceof Error ? graphError.message : String(graphError));
    }
  }



  async function handleSearchGraph(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();

    if (!graphSearchQuery.trim()) {
      setGraphSearchResults([]);
      return;
    }

    try {
      const items = await fetchWorkspaceGraphPicker(graphSearchQuery.trim(), workspaceId);
      setGraphSearchResults(items);
    } catch (searchError) {
      setError(searchError instanceof Error ? searchError.message : String(searchError));
    }
  }

  async function handleManualIngest(): Promise<void> {
    if (!selectedBoardId) {
      return;
    }

    const activeBoard = data?.boards.find((board) => board.board_id === selectedBoardId);
    if (!activeBoard) {
      return;
    }

    try {
      const receipt = await ingestWorkspaceBoard(selectedBoardId, {
        workspace_id: workspaceId,
        project_id: activeBoard.project_id ?? projectId ?? null,
        title: `${activeBoard.title} publish`,
        ingest_type: "manual_board_publish",
        summary:
          activeBoard.description ??
          "Manual publish from the dashboard workspace pane for graph projection review.",
        tags: activeBoard.tags,
        maturity: "working",
        include_note_cards: true,
        include_connectors: true,
        include_agent_artifacts: true,
        include_graph_references: true,
        entity_hints: [],
      });

      setLastIngestMessage(
        `Manual ingest created ${receipt.ingest_id} with ${receipt.object_count} objects and ${receipt.connector_count} connectors.`,
      );
      await hydrate(workspaceId);
      await handleLoadBoardGraph(selectedBoardId);
    } catch (ingestError) {
      setError(ingestError instanceof Error ? ingestError.message : String(ingestError));
    }
  }

  function activateWorkspaceCanvasTool(toolId: WorkspaceCanvasToolId): void {
    if (toolId === "workspace-note") {
      void handleCreateOrPlaceMarkdownNote();
      return;
    }

    setWorkspaceCanvasTool(toolId);
  }

  /**
   * Apply a new owned-canvas document and optionally record the previous
   * document for undo. Camera-only changes opt out so pan/zoom does not bury
   * meaningful content edits under viewport history.
   */
  function commitWorkspaceCanvasDocument(
    nextDocument: WorkspaceCanvasDocument,
    options: { undoable?: boolean } = {},
  ): void {
    if (options.undoable !== false && workspaceCanvasDocument) {
      setCanvasUndoStack((current) => [...current.slice(-24), workspaceCanvasDocument]);
    }
    setWorkspaceCanvasDocument(nextDocument);
  }

  /**
   * Restore the most recent content-edit snapshot. Selection is cleared because
   * the restored document may no longer contain the previously selected object.
   */
  function handleUndoCanvasChange(): void {
    setCanvasUndoStack((current) => {
      const previous = current.at(-1);
      if (!previous) {
        return current;
      }
      setWorkspaceCanvasDocument(previous);
      setSelectedCanvasObjectId(null);
      setSelectedCanvasConnectorId(null);
      return current.slice(0, -1);
    });
  }

  /**
   * Remove the selected connector or note card from the document. Deleting a
   * card also removes any connectors attached to it so the saved board never
   * contains dangling graph edges.
   */
  function handleDeleteSelectedCanvasElement(): void {
    if (!workspaceCanvasDocument) {
      return;
    }

    if (selectedCanvasConnectorId) {
      const connectors = { ...workspaceCanvasDocument.connectors };
      delete connectors[selectedCanvasConnectorId];
      commitWorkspaceCanvasDocument({ ...workspaceCanvasDocument, connectors });
      setSelectedCanvasConnectorId(null);
      return;
    }

    if (selectedCanvasObjectId) {
      const objects = { ...workspaceCanvasDocument.objects };
      delete objects[selectedCanvasObjectId];
      const connectors = Object.fromEntries(
        Object.entries(workspaceCanvasDocument.connectors).filter(
          ([, connector]) =>
            connector.fromObjectId !== selectedCanvasObjectId && connector.toObjectId !== selectedCanvasObjectId,
        ),
      );
      commitWorkspaceCanvasDocument({ ...workspaceCanvasDocument, objects, connectors });
      setSelectedCanvasObjectId(null);
    }
  }

  function handleRecoverCanvasControls(): void {
    setWorkspaceCanvasTool("select");
    setSelectedCanvasObjectId(null);
    setSelectedCanvasConnectorId(null);
    setIsCanvasDrawerOpen(false);
  }

  function placeMarkdownNoteCardOnCanvas(note: WorkspaceNoteDocument): void {
    if (!workspaceCanvasDocument || !selectedBoard) {
      return;
    }

    const nextDocument = addNoteToCanvasDocument(workspaceCanvasDocument, note);
    commitWorkspaceCanvasDocument(nextDocument);
    setSelectedCanvasObjectId(Object.keys(nextDocument.objects).at(-1) ?? null);
    setSelectedCanvasConnectorId(null);
    setWorkspaceCanvasTool("select");
  }

  function handleAddSelectedNoteToCanvas(): void {
    if (!selectedNote) {
      return;
    }

    placeMarkdownNoteCardOnCanvas(selectedNote);
  }

  /**
   * The toolbar "Note" action creates/places our Markdown-backed note card.
   */
  async function handleCreateOrPlaceMarkdownNote(): Promise<void> {
    if (selectedNote) {
      placeMarkdownNoteCardOnCanvas(selectedNote);
      return;
    }

    try {
      const note = await createWorkspaceNote({
        workspace_id: workspaceId,
        project_id: projectId || null,
        title: `Untitled note ${(data?.notes.length ?? 0) + 1}`,
        summary: "New Markdown note created from the canvas.",
        body_markdown: "",
        tags: ["workspace", "canvas"],
        entity_hints: [],
        source: "dashboard_shell",
      });

      await hydrate(workspaceId);
      setSelectedNoteId(note.note_id);
      setIsNoteEditorOpen(true);
      placeMarkdownNoteCardOnCanvas(note);
      setLastIngestMessage(null);
      setError(null);
    } catch (createError) {
      setError(createError instanceof Error ? createError.message : String(createError));
    }
  }

  async function handleSaveCanvas(): Promise<void> {
    if (!workspaceCanvasDocument || !selectedBoard) {
      return;
    }

    try {
      const { objects, connectors } = deriveWorkspaceArtifactsFromCanvasDocument(
        workspaceCanvasDocument,
        selectedBoard,
        workspaceId,
        projectId || selectedBoard.project_id || null,
      );

      await saveWorkspaceBoard(selectedBoard.board_id, {
        workspace_id: workspaceId,
        project_id: selectedBoard.project_id ?? projectId ?? null,
        title: selectedBoard.title,
        description: selectedBoard.description ?? null,
        tags: selectedBoard.tags,
        board_type: selectedBoard.board_type,
        board_state: "working",
        tldraw_document: serializeWorkspaceCanvasDocument(workspaceCanvasDocument),
        objects,
        connectors,
      });

      setLastIngestMessage("Board saved from the first-party workspace canvas.");
      await hydrate(workspaceId);
      const nextBoardDocument = await fetchWorkspaceBoard(selectedBoard.board_id, workspaceId);
      setSelectedBoardDocument(nextBoardDocument);
      setWorkspaceCanvasDocument(parseWorkspaceCanvasDocument(nextBoardDocument.board.tldraw_document));
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : String(saveError));
    }
  }

  if (isLoading) {
    return <div className="dashboard-panel">Loading workspace contracts…</div>;
  }

  if (!data) {
    return (
      <div className="dashboard-panel">
        <strong>Workspace unavailable.</strong>
        <p className="muted-copy">{error ?? "The workspace bootstrap payload was not returned."}</p>
      </div>
    );
  }

  const selectedNote = data.notes.find((note) => note.note_id === selectedNoteId) ?? null;
  const selectedBoard = data.boards.find((board) => board.board_id === selectedBoardId) ?? null;
  const featureFlags = data.bootstrap.workspace.features;
  const isCanvasMode = mode === "canvas";
  const editorTitle = deriveTitleFromMarkdown(noteDraftBody);

  // Default view always shows graph; canvas mode is handled separately

  function handleOpenCanvasInNewTab(): void {
    if (typeof window === "undefined" || !selectedBoard) {
      return;
    }

    const nextUrl = new URL(window.location.href);
    nextUrl.searchParams.set("view", "workspace");
    nextUrl.searchParams.set("canvas", "1");
    nextUrl.searchParams.set("board", selectedBoard.board_id);
    window.open(nextUrl.toString(), "_blank", "noopener,noreferrer");
  }

  const noteEditorOverlay =
    isNoteEditorOpen && selectedNote ? (
      <div className="workspace-note-editor-overlay" role="dialog" aria-modal="true" aria-label="Workspace note editor">
        <section className="workspace-note-editor-panel">
          <header className="workspace-note-editor-header">
            <div>
              <span className="panel-label">Git-backed Markdown note</span>
              <h3>{editorTitle}</h3>
            </div>
            <div className="workspace-action-row">
              <button type="button" onClick={() => void handleSaveSelectedNote()} disabled={isSavingNote}>
                {isSavingNote ? "Saving..." : "Save note"}
              </button>
              <button type="button" onClick={() => setIsNoteEditorOpen(false)}>
                Close
              </button>
            </div>
          </header>

          <div className="workspace-note-editor-grid">
            <div className="workspace-note-editor-main">
              <Suspense fallback={<div className="workspace-editor-loading">Loading editor...</div>}>
                <MarkdownNoteEditor markdown={noteDraftBody} onChange={setNoteDraftBody} autoFocus />
              </Suspense>
            </div>

            <aside className="workspace-note-agent-panel">
              <details className="workspace-note-metadata-panel">
                <summary>Metadata</summary>
                <label>
                  <span>Summary</span>
                  <input value={noteDraftSummary} onChange={(event) => setNoteDraftSummary(event.target.value)} />
                </label>
                <label>
                  <span>Tags</span>
                  <input value={noteDraftTags} onChange={(event) => setNoteDraftTags(event.target.value)} />
                </label>
                <p className="muted-copy">Title saves from the first Markdown H1. Empty notes save as Untitled.</p>
              </details>
              <div className="workspace-detail-card">
                <strong>Agent edit</strong>
                <textarea
                  value={agentEditInstruction}
                  onChange={(event) => setAgentEditInstruction(event.target.value)}
                  placeholder="Ask the agent to rewrite, expand, clean up, or reorganize this note."
                  rows={4}
                />
                <button
                  type="button"
                  onClick={() => void handleRequestAgentNoteEdit()}
                  disabled={isAgentEditLoading || !agentEditInstruction.trim()}
                >
                  {isAgentEditLoading ? "Drafting..." : "Propose edit"}
                </button>
                {agentEditMessage ? <p className="muted-copy">{agentEditMessage}</p> : null}
              </div>

              {agentEditProposal ? (
                <div className="workspace-detail-card workspace-agent-proposal">
                  <strong>Proposed Markdown</strong>
                  <pre>{agentEditProposal}</pre>
                  <button type="button" onClick={handleApplyAgentProposal}>
                    Copy proposal to editor
                  </button>
                </div>
              ) : null}

              <div className="workspace-detail-card">
                <strong>Git history</strong>
                {isLoadingNoteHistory ? <p className="muted-copy">Loading history...</p> : null}
                {noteHistory.length === 0 && !isLoadingNoteHistory ? (
                  <p className="muted-copy">No note commits found yet.</p>
                ) : null}
                <ul className="workspace-mini-list">
                  {noteHistory.slice(0, 6).map((commit) => (
                    <li key={commit.sha}>
                      <span>{commit.subject}</span>
                      <button type="button" onClick={() => void handleRevertSelectedNote(commit.sha)}>
                        Revert
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            </aside>
          </div>
        </section>
      </div>
    ) : null;

  if (mode === "draw") {
    const drawKey = "workspace-excalidraw-scene";
    const saved = (() => {
      try {
        return JSON.parse(localStorage.getItem(drawKey) || "null");
      } catch {
        return null;
      }
    })();
    return (
      <section className="workspace-pane workspace-pane-draw-mode">
        <WorkspaceExcalidrawPlugin
          title="Whiteboard"
          initialElements={saved?.elements}
          initialAppState={saved?.appState}
          onSave={(elements, appState) => {
            localStorage.setItem(
              drawKey,
              JSON.stringify({ elements, appState, savedAt: new Date().toISOString() }),
            );
          }}
        />
      </section>
    );
  }

  if (isCanvasMode) {
    return (
      <section
        className={`workspace-pane workspace-pane-canvas-mode ${
          isCanvasDrawerOpen ? "is-canvas-drawer-open" : ""
        }`}
      >
        <div className="workspace-canvas-app" data-has-board={selectedBoardDocument ? "true" : "false"}>
          <header className="workspace-canvas-topbar">
            <div className="workspace-canvas-title-block">
              <span className="panel-label">Canvas</span>
              <h3>{selectedBoard?.title ?? "Workspace canvas"}</h3>
            </div>

            <div className="workspace-canvas-commandbar">
              <button
                className="workspace-canvas-assets-toggle"
                type="button"
                onClick={() => setIsCanvasDrawerOpen((current) => !current)}
              >
                {isCanvasDrawerOpen ? "Hide" : "Assets"}
              </button>
              {selectedBoard ? (
                <button type="button" onClick={() => void handleSaveCanvas()}>
                  Save
                </button>
              ) : null}
              <button
                type="button"
                onClick={() => {
                  if (typeof window !== "undefined") {
                    const nextUrl = new URL(window.location.href);
                    nextUrl.searchParams.set("view", "workspace");
                    nextUrl.searchParams.delete("canvas");
                    window.location.href = nextUrl.toString();
                  }
                }}
              >
                Exit
              </button>
            </div>
          </header>

          <aside className="workspace-canvas-drawer" aria-label="Workspace canvas controls">
            <div className="workspace-canvas-drawer-section">
              <div className="workspace-panel-header">
                <div>
                  <span className="panel-label">Boards</span>
                  <h4>Canvases</h4>
                </div>
                <button type="button" onClick={() => void handleCreateBlankCanvas()} disabled={isCreatingCanvas}>
                  {isCreatingCanvas ? "Creating..." : "New"}
                </button>
              </div>

              <div className="workspace-list workspace-canvas-list">
                {data.boards.map((board) => (
                  <button
                    key={board.board_id}
                    type="button"
                    className={`workspace-list-item ${selectedBoardId === board.board_id ? "is-selected" : ""}`}
                    onClick={() => {
                      setSelectedBoardId(board.board_id);
                      void handleLoadBoardGraph(board.board_id);
                    }}
                  >
                    <strong>{board.title}</strong>
                    <span>{board.object_count} objects / {board.connector_count} connectors</span>
                  </button>
                ))}
              </div>
            </div>
          </aside>

          <main className="workspace-canvas-stage">
            {error ? <p className="error-banner workspace-canvas-toast">{error}</p> : null}
            {lastIngestMessage ? (
              <p className="workspace-success-banner workspace-canvas-toast">{lastIngestMessage}</p>
            ) : null}

            {graph ? (
              <div className="workspace-canvas-graph-layer">
                <G6Graph graph={graph} />
              </div>
            ) : null}

            {selectedBoardDocument && workspaceCanvasDocument ? (
              <WorkspaceInfiniteCanvas
                document={workspaceCanvasDocument}
                notes={data.notes}
                activeTool={workspaceCanvasTool}
                selectedObjectId={selectedCanvasObjectId}
                selectedConnectorId={selectedCanvasConnectorId}
                onActiveToolChange={setWorkspaceCanvasTool}
                onDocumentChange={commitWorkspaceCanvasDocument}
                onSelectedObjectChange={setSelectedCanvasObjectId}
                onSelectedConnectorChange={setSelectedCanvasConnectorId}
                onOpenNote={(noteId) => void handleOpenNoteEditor(noteId)}
                onUpdateNote={async (noteId, body) => {
                  const note = data?.notes.find((n) => n.note_id === noteId);
                  if (!note || !data) return;
                  try {
                    const updated = await updateWorkspaceNote(noteId, {
                      workspace_id: note.workspace_id,
                      project_id: note.project_id ?? (projectId || null),
                      title: deriveTitleFromMarkdown(body),
                      body_markdown: body,
                      summary: null,
                      tags: note.tags,
                      entity_hints: note.entity_hints,
                      source: note.source,
                    });
                    setData({
                      ...data,
                      notes: data.notes.map((n) => (n.note_id === noteId ? updated : n)),
                    });
                  } catch {
                    // Silently fail; user can retry
                  }
                }}
              />
            ) : (
              <div className="workspace-empty-canvas-state workspace-empty-canvas-state-full">
                <strong>Select or create a board.</strong>
                <p className="muted-copy">
                  Create a blank canvas to start sketching, or choose an existing canvas from the board drawer.
                </p>
                <div className="workspace-empty-canvas-actions">
                  <button
                    type="button"
                    onClick={() => void handleCreateCanvasWithStarterNote()}
                    disabled={isCreatingCanvas}
                  >
                    {isCreatingCanvas ? "Creating canvas..." : "New canvas with note"}
                  </button>
                  <button type="button" onClick={() => void handleCreateBlankCanvas()} disabled={isCreatingCanvas}>
                    {isCreatingCanvas ? "Creating canvas..." : "Blank canvas"}
                  </button>
                </div>
              </div>
            )}
            {selectedBoardDocument ? (
              <nav
                className="workspace-canvas-tool-dock"
                aria-label="Workspace canvas tools"
                onPointerDown={(event) => event.stopPropagation()}
              >
              {WORKSPACE_CANVAS_TOOLS.map((tool) => (
                <button
                  key={tool.id}
                  type="button"
                  className={workspaceCanvasTool === tool.id ? "is-active" : ""}
                  title={tool.title}
                  aria-pressed={workspaceCanvasTool === tool.id}
                  onPointerDown={(event) => {
                    event.preventDefault();
                    event.stopPropagation();
                    activateWorkspaceCanvasTool(tool.id);
                  }}
                  onClick={(event) => {
                    if (event.detail === 0) {
                      activateWorkspaceCanvasTool(tool.id);
                    }
                  }}
                >
                  {tool.icon}
                </button>
              ))}
              <div className="workspace-canvas-tool-dock-divider" />
              <button
                type="button"
                title="Undo the last canvas edit"
                disabled={canvasUndoStack.length === 0}
                onPointerDown={(event) => {
                  event.preventDefault();
                  event.stopPropagation();
                  handleUndoCanvasChange();
                }}
                onClick={(event) => {
                  if (event.detail === 0) {
                    handleUndoCanvasChange();
                  }
                }}
              >
                <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M4 6h6a3 3 0 0 1 3 3v0a3 3 0 0 1-3 3H8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/><path d="M6 3L3 6l3 3" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/></svg>
              </button>
              <button
                type="button"
                title="Delete the selected card or connector"
                disabled={!selectedCanvasObjectId && !selectedCanvasConnectorId}
                onPointerDown={(event) => {
                  event.preventDefault();
                  event.stopPropagation();
                  handleDeleteSelectedCanvasElement();
                }}
                onClick={(event) => {
                  if (event.detail === 0) {
                    handleDeleteSelectedCanvasElement();
                  }
                }}
              >
                <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M3 4h10M6 4V2h4v2M5 4v9a1 1 0 0 0 1 1h4a1 1 0 0 0 1-1V4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/></svg>
              </button>
            </nav>
          ) : null}
          </main>
          {noteEditorOverlay}
        </div>
        {showFloatingChat ? (
          <AgentChatPopup
            agentBinding={agentBinding}
            workspaceId={workspaceId}
            boardId={selectedBoardId}
            canvasContext={
              workspaceCanvasDocument && selectedBoardDocument
                ? summarizeCanvasForChat(workspaceCanvasDocument, selectedBoardDocument)
                : ""
            }
          />
        ) : null}
      </section>
    );
  }

  return (
    <section className={`workspace-pane ${isCanvasMode ? "workspace-pane-canvas-mode" : ""}`}>
      {isCanvasMode ? (
        <article className="dashboard-panel workspace-canvas-mode-header">
          <div>
            <span className="panel-label">Canvas Mode</span>
            <h3>{selectedBoard?.title ?? "No board selected"}</h3>
            <p className="muted-copy">
              Full-screen board mode for the infinite canvas. The side rail is minimized so the board owns the page.
            </p>
          </div>

          <div className="workspace-action-row">
            <button className="refresh-button" type="button" onClick={handleApplyWorkspace}>
              {isRefreshing ? "Refreshing…" : "Reload workspace"}
            </button>
            <button
              type="button"
              onClick={() => {
                if (typeof window !== "undefined") {
                  const nextUrl = new URL(window.location.href);
                  nextUrl.searchParams.set("view", "workspace");
                  nextUrl.searchParams.delete("canvas");
                  window.location.href = nextUrl.toString();
                }
              }}
            >
              Exit canvas mode
            </button>
          </div>
        </article>
      ) : null}

      {isCanvasMode ? null : (
        <section className="workspace-explore-layout">
          <div className="workspace-explore-topbar">
            <form className="workspace-explore-search" onSubmit={handleSearchGraph}>
              <input
                value={graphSearchQuery}
                onChange={(event) => setGraphSearchQuery(event.target.value)}
                placeholder="Search notes or graph entities"
              />
              <button type="submit">Search</button>
            </form>
            <div className="workspace-explore-actions">
              <button
                type="button"
                className="workspace-canvas-toggle"
                onClick={() => {
                  if (typeof window !== "undefined") {
                    const nextUrl = new URL(window.location.href);
                    nextUrl.searchParams.set("view", "workspace");
                    nextUrl.searchParams.set("canvas", "1");
                    window.location.href = nextUrl.toString();
                  }
                }}
              >
                Canvas mode
              </button>
              <span className="workspace-count-chip">
                {graph ? `${graph.nodes.length} nodes / ${graph.edges.length} edges` : "empty"}
              </span>
            </div>
          </div>

          <div className="workspace-explore-graph">
            {graph ? (
              <G6Graph graph={graph} />
            ) : (
              <p className="muted-copy">Loading graph...</p>
            )}
          </div>
        </section>
      )}
      {noteEditorOverlay}
      {showFloatingChat ? (
        <AgentChatPopup
          agentBinding={agentBinding}
          workspaceId={workspaceId}
          boardId={selectedBoardId}
          canvasContext={
            workspaceCanvasDocument && selectedBoardDocument
              ? summarizeCanvasForChat(workspaceCanvasDocument, selectedBoardDocument)
              : ""
          }
        />
      ) : null}
    </section>
  );
}

function parseCsvField(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

function deriveTitleFromMarkdown(markdown: string): string {
  const h1 = markdown
    .split(/\r?\n/)
    .map((line) => line.match(/^#\s+(.+?)\s*#*\s*$/)?.[1]?.trim())
    .find((title): title is string => Boolean(title));
  return h1 || "Untitled";
}

/**
 * Keep global canvas shortcuts out of form fields and rich text editors.
 *
 * This lets Delete, Backspace, and Ctrl/Cmd+Z behave like normal editing keys
 * while a user is typing in Markdown, metadata, search, or chat controls.
 */
function isEditableKeyboardTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false;
  }

  const tagName = target.tagName.toLowerCase();
  return (
    target.isContentEditable ||
    tagName === "input" ||
    tagName === "textarea" ||
    tagName === "select" ||
    Boolean(target.closest("[contenteditable='true']"))
  );
}



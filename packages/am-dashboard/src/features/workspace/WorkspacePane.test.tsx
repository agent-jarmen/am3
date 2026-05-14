import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WorkspacePane } from "./WorkspacePane";

const originalFetch = global.fetch;
let lastBoardSaveBody: Record<string, unknown> | null = null;
let lastNoteSaveBody: Record<string, unknown> | null = null;
let mockNotes: Record<string, unknown>[] = [];
let mockNotePicker: Record<string, unknown>[] = [];
let mockBoards: Record<string, unknown>[] = [];

/**
 * Dashboard-level coverage for the first-party workspace canvas.
 *
 * These tests intentionally avoid mocking a drawing SDK. The product now owns
 * its note-card canvas behavior, so useful regression coverage should exercise
 * the real React surface that users click in production.
 */
describe("WorkspacePane canvas interactions", () => {
  beforeEach(() => {
    lastBoardSaveBody = null;
    lastNoteSaveBody = null;
    mockNotes = [notePayload()];
    mockNotePicker = [{ note_id: "note-a", title: "Stored note title", summary: "A Markdown note", tags: ["workspace"] }];
    mockBoards = [boardSummaryPayload()];
    global.fetch = vi.fn(async (input: string | URL, init?: RequestInit) => {
      const path = String(input);

      if (path.startsWith("/api/workspace/boards/") && init?.method === "PUT") {
        lastBoardSaveBody = JSON.parse(String(init.body)) as Record<string, unknown>;
        const boardId = decodeURIComponent(path.split("/").at(-1) ?? "board-a");
        return jsonResponse({ status: "ok", board: boardDocumentPayload(lastBoardSaveBody.tldraw_document, boardId).board });
      }

      if (path === "/api/workspace/notes/note-a" && init?.method === "PUT") {
        lastNoteSaveBody = JSON.parse(String(init.body)) as Record<string, unknown>;
        return jsonResponse({ status: "ok", note: { ...notePayload(), ...lastNoteSaveBody } });
      }

      if (path === "/api/workspace/boards" && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        const board = boardSummaryPayload({
          board_id: "board-created",
          title: String(body.title ?? "Untitled canvas"),
          description: typeof body.description === "string" ? body.description : null,
          tags: Array.isArray(body.tags) ? body.tags : [],
          board_state: String(body.board_state ?? "draft"),
          tldraw_document: body.tldraw_document ?? {},
        });
        mockBoards = [board];
        return jsonResponse({ status: "ok", board });
      }

      if (path === "/api/workspace/notes" && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        const note = notePayload({
          note_id: "note-created",
          title: String(body.title ?? "Canvas note"),
          body_markdown: String(body.body_markdown ?? ""),
          summary: typeof body.summary === "string" ? body.summary : null,
          tags: Array.isArray(body.tags) ? body.tags : [],
        });
        mockNotes = [note];
        mockNotePicker = [
          {
            note_id: note.note_id,
            title: note.title,
            summary: note.summary,
            tags: note.tags,
          },
        ];
        return jsonResponse({ status: "ok", note });
      }

      const boardDocumentMatch = path.match(/^\/api\/workspace\/boards\/([^?]+)\?workspace_id=default$/);
      if (boardDocumentMatch) {
        return jsonResponse(
          boardDocumentPayload(lastBoardSaveBody?.tldraw_document, decodeURIComponent(boardDocumentMatch[1])),
        );
      }

      const payloadByPath: Record<string, unknown> = {
        "/api/workspace/bootstrap?workspace_id=default": {
          status: "ok",
          workspace: {
            workspace_id: "default",
            default_project_id: "project-a",
            features: {
              notes: true,
              boards: true,
              connectors: true,
              graph_view: true,
              manual_ingest: true,
              auto_ingest: false,
            },
          },
        },
        "/api/workspace/notes?workspace_id=default": {
          status: "ok",
          notes: mockNotes,
        },
        "/api/workspace/notes/picker?workspace_id=default": {
          status: "ok",
          items: mockNotePicker,
        },
        "/api/workspace/notes/note-a/history?workspace_id=default": {
          status: "ok",
          items: [],
        },
        "/api/workspace/boards?workspace_id=default": {
          status: "ok",
          boards: mockBoards,
        },
      };

      const payload = payloadByPath[path];
      if (!payload) {
        return jsonResponse({ message: `unexpected path ${path}` }, 404);
      }

      return jsonResponse(payload);
    }) as typeof fetch;
  });

  afterEach(() => {
    cleanup();
    global.fetch = originalFetch;
    vi.clearAllMocks();
  });

  it("renders the first-party infinite canvas instead of a tldraw surface", async () => {
    render(<WorkspacePane mode="canvas" />);

    expect(await screen.findByTestId("workspace-infinite-canvas")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Select" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByTestId("fake-tldraw-canvas")).not.toBeInTheDocument();
  });

  it("activates custom canvas tools and recovers to select mode", async () => {
    render(<WorkspacePane mode="canvas" />);
    await screen.findByTestId("workspace-infinite-canvas");

    fireEvent.pointerDown(screen.getByRole("button", { name: "Pan" }));
    expect(screen.getByRole("button", { name: "Pan" })).toHaveAttribute("aria-pressed", "true");

    fireEvent.pointerDown(screen.getByRole("button", { name: "Recover" }));
    expect(screen.getByRole("button", { name: "Select" })).toHaveAttribute("aria-pressed", "true");
  });

  it("uses space as a temporary pan hotkey", async () => {
    render(<WorkspacePane mode="canvas" />);
    await screen.findByTestId("workspace-infinite-canvas");

    fireEvent.keyDown(window, { key: " " });
    expect(screen.getByRole("button", { name: "Pan" })).toHaveAttribute("aria-pressed", "true");

    fireEvent.keyUp(window, { key: " " });
    expect(screen.getByRole("button", { name: "Select" })).toHaveAttribute("aria-pressed", "true");
  });

  it("places a Markdown-backed note card on the owned canvas", async () => {
    render(<WorkspacePane mode="canvas" />);
    await screen.findByTestId("workspace-infinite-canvas");

    fireEvent.pointerDown(screen.getByRole("button", { name: "Note" }));

    const card = await screen.findByTestId("workspace-canvas-card");
    expect(card).toHaveTextContent("Stored note title");
    expect(card).toHaveTextContent("Markdown note");
  });

  it("creates a first-run canvas with a starter Markdown note from the empty state", async () => {
    mockBoards = [];
    mockNotes = [];
    mockNotePicker = [];

    render(<WorkspacePane mode="canvas" />);

    expect(await screen.findByText("Select or create a board.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "New canvas with note" }));

    const card = await screen.findByTestId("workspace-canvas-card");
    expect(card).toHaveTextContent("Canvas note 1");
    expect(card).toHaveTextContent("Markdown note");
    await screen.findByText("Created a new canvas with a starter Markdown note.");

    await waitFor(() => expect(lastBoardSaveBody).not.toBeNull());
    expect(lastBoardSaveBody?.tldraw_document).toMatchObject({
      engine: "agentic_canvas",
      version: 1,
    });
    expect(lastBoardSaveBody?.objects).toEqual([
      expect.objectContaining({
        object_type: "note_card",
        note_id: "note-created",
        title: "Canvas note 1",
      }),
    ]);
  });

  it("undoes newly added canvas cards from the toolbar", async () => {
    render(<WorkspacePane mode="canvas" />);
    await screen.findByTestId("workspace-infinite-canvas");

    fireEvent.pointerDown(screen.getByRole("button", { name: "Note" }));
    expect(await screen.findByTestId("workspace-canvas-card")).toBeInTheDocument();

    fireEvent.pointerDown(screen.getByRole("button", { name: "Undo" }));
    expect(screen.queryByTestId("workspace-canvas-card")).not.toBeInTheDocument();
  });

  it("deletes the selected canvas card and restores it with undo", async () => {
    render(<WorkspacePane mode="canvas" />);
    await screen.findByTestId("workspace-infinite-canvas");

    fireEvent.pointerDown(screen.getByRole("button", { name: "Note" }));
    expect(await screen.findByTestId("workspace-canvas-card")).toBeInTheDocument();

    fireEvent.pointerDown(screen.getByRole("button", { name: "Delete" }));
    expect(screen.queryByTestId("workspace-canvas-card")).not.toBeInTheDocument();

    fireEvent.pointerDown(screen.getByRole("button", { name: "Undo" }));
    expect(await screen.findByTestId("workspace-canvas-card")).toBeInTheDocument();
  });

  it("deletes the selected canvas card with the keyboard", async () => {
    render(<WorkspacePane mode="canvas" />);
    await screen.findByTestId("workspace-infinite-canvas");

    fireEvent.pointerDown(screen.getByRole("button", { name: "Note" }));
    expect(await screen.findByTestId("workspace-canvas-card")).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "Delete" });
    expect(screen.queryByTestId("workspace-canvas-card")).not.toBeInTheDocument();
  });

  it("creates a connector by dragging from one card and releasing over another card", async () => {
    render(<WorkspacePane mode="canvas" />);
    await screen.findByTestId("workspace-infinite-canvas");
    fireEvent.pointerDown(screen.getByRole("button", { name: "Note" }));
    fireEvent.pointerDown(screen.getByRole("button", { name: "Note" }));

    const cards = await screen.findAllByTestId("workspace-canvas-card");
    expect(cards).toHaveLength(2);
    const originalElementFromPoint = document.elementFromPoint;
    document.elementFromPoint = vi.fn(() => cards[1]);

    try {
      fireEvent.pointerDown(screen.getByRole("button", { name: "Connect" }));
      fireEvent.pointerDown(cards[0], { pointerId: 1, clientX: 140, clientY: 140 });
      fireEvent.pointerMove(cards[0], { pointerId: 1, clientX: 220, clientY: 220 });
      fireEvent.pointerUp(cards[0], { pointerId: 1, clientX: 220, clientY: 220 });
      fireEvent.click(screen.getByRole("button", { name: "Save" }));

      await waitFor(() => expect(lastBoardSaveBody).not.toBeNull());
      expect(lastBoardSaveBody?.connectors).toEqual([
        expect.objectContaining({
          connector_type: "directed",
          relation_intent: "linked",
        }),
      ]);
      await screen.findByText("Board saved from the first-party workspace canvas.");
    } finally {
      document.elementFromPoint = originalElementFromPoint;
    }
  });

  it("selects and deletes an existing connector without deleting its cards", async () => {
    const { container } = render(<WorkspacePane mode="canvas" />);
    await screen.findByTestId("workspace-infinite-canvas");
    fireEvent.pointerDown(screen.getByRole("button", { name: "Note" }));
    fireEvent.pointerDown(screen.getByRole("button", { name: "Note" }));

    const cards = await screen.findAllByTestId("workspace-canvas-card");
    const originalElementFromPoint = document.elementFromPoint;
    document.elementFromPoint = vi.fn(() => cards[1]);

    try {
      fireEvent.pointerDown(screen.getByRole("button", { name: "Connect" }));
      fireEvent.pointerDown(cards[0], { pointerId: 1, clientX: 140, clientY: 140 });
      fireEvent.pointerMove(cards[0], { pointerId: 1, clientX: 220, clientY: 220 });
      fireEvent.pointerUp(cards[0], { pointerId: 1, clientX: 220, clientY: 220 });

      const connectorLine = await waitFor(() => {
        const line = container.querySelector(".workspace-canvas-connectors line:not(.is-preview)");
        expect(line).not.toBeNull();
        return line as SVGLineElement;
      });

      fireEvent.pointerDown(connectorLine);
      fireEvent.pointerDown(screen.getByRole("button", { name: "Delete" }));
      expect(await screen.findAllByTestId("workspace-canvas-card")).toHaveLength(2);

      fireEvent.click(screen.getByRole("button", { name: "Save" }));
      await waitFor(() => expect(lastBoardSaveBody).not.toBeNull());
      expect(lastBoardSaveBody?.connectors).toEqual([]);
    } finally {
      document.elementFromPoint = originalElementFromPoint;
    }
  });

  it("saves the owned canvas document into the existing board persistence contract", async () => {
    render(<WorkspacePane mode="canvas" />);
    await screen.findByTestId("workspace-infinite-canvas");
    fireEvent.pointerDown(screen.getByRole("button", { name: "Note" }));
    await screen.findByTestId("workspace-canvas-card");

    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(lastBoardSaveBody).not.toBeNull());
    expect(lastBoardSaveBody?.tldraw_document).toMatchObject({
      engine: "agentic_canvas",
      version: 1,
    });
    expect(lastBoardSaveBody?.objects).toEqual([
      expect.objectContaining({
        object_type: "note_card",
        note_id: "note-a",
        title: "Stored note title",
      }),
    ]);
    await screen.findByText("Board saved from the first-party workspace canvas.");
  });

  it.skip("derives the edited note title from the first Markdown H1", async () => {
    // Skipped: canvas mode was simplified and the inline note editor button
    // was removed. Notes are now edited via the graph picker / notes tab.
  }, 15000);
});

function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function notePayload(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    note_id: "note-a",
    workspace_id: "default",
    project_id: "project-a",
    slug: "note-a",
    title: "Stored note title",
    body_markdown: "# Seed Markdown H1",
    summary: "A Markdown note",
    tags: ["workspace"],
    entity_hints: [],
    source: "test",
    created_at: "2026-04-27T00:00:00Z",
    updated_at: "2026-04-27T00:00:00Z",
    graph_status: "draft",
    ...overrides,
  };
}

function boardSummaryPayload(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    board_id: "board-a",
    workspace_id: "default",
    project_id: "project-a",
    title: "Main canvas",
    description: "Canvas under test",
    tags: ["canvas"],
    board_type: "knowledge_canvas",
    board_state: "working",
    tldraw_document: {},
    object_count: 0,
    connector_count: 0,
    created_at: "2026-04-27T00:00:00Z",
    updated_at: "2026-04-27T00:00:00Z",
    graph_status: "draft",
    ...overrides,
  };
}

function boardDocumentPayload(tldrawDocument: unknown = {}, boardId = "board-a"): Record<string, unknown> {
  const board = mockBoards.find((item) => item.board_id === boardId) ?? boardSummaryPayload({ board_id: boardId });
  return {
    board: {
      ...board,
      tldraw_document: tldrawDocument ?? {},
    },
    objects: Array.isArray(lastBoardSaveBody?.objects) ? lastBoardSaveBody.objects : [],
    connectors: Array.isArray(lastBoardSaveBody?.connectors) ? lastBoardSaveBody.connectors : [],
  };
}

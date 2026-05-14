import type {
  WorkspaceBoardDocumentPayload,
  WorkspaceBoardSummary,
  WorkspaceNoteDocument,
} from "../workspace-types";

export const AGENTIC_CANVAS_ENGINE = "agentic_canvas";
export const AGENTIC_CANVAS_VERSION = 1;
export const NOTE_CARD_WIDTH = 340;
export const NOTE_CARD_HEIGHT = 220;

export type CanvasCamera = {
  x: number;
  y: number;
  zoom: number;
};

export type CanvasObjectKind = "note_card" | "text_card" | "graph_reference";

export type CanvasObject = {
  id: string;
  kind: CanvasObjectKind;
  x: number;
  y: number;
  w: number;
  h: number;
  noteId?: string | null;
  title: string;
  summary: string;
  markdownPreview: string;
  tags: string[];
  locked: boolean;
};

export type CanvasConnector = {
  id: string;
  fromObjectId: string;
  toObjectId: string;
  relationIntent: string;
  label: string;
};

export type WorkspaceCanvasDocument = {
  engine: typeof AGENTIC_CANVAS_ENGINE;
  version: typeof AGENTIC_CANVAS_VERSION;
  camera: CanvasCamera;
  objects: Record<string, CanvasObject>;
  connectors: Record<string, CanvasConnector>;
};

export type CanvasArtifacts = {
  objects: Array<Record<string, unknown>>;
  connectors: Array<Record<string, unknown>>;
};

/**
 * Create the empty first-party canvas document stored inside a workspace board.
 *
 * The backend field is still named `tldraw_document` for compatibility with
 * existing saved rows. This object is the new production-safe wire format.
 */
export function createEmptyCanvasDocument(): WorkspaceCanvasDocument {
  return {
    engine: AGENTIC_CANVAS_ENGINE,
    version: AGENTIC_CANVAS_VERSION,
    camera: { x: 0, y: 0, zoom: 1 },
    objects: {},
    connectors: {},
  };
}

export function isWorkspaceCanvasDocument(value: unknown): value is WorkspaceCanvasDocument {
  if (!value || typeof value !== "object") {
    return false;
  }
  const candidate = value as Record<string, unknown>;
  return candidate.engine === AGENTIC_CANVAS_ENGINE && candidate.version === AGENTIC_CANVAS_VERSION;
}

/**
 * Parse the persisted board document into our first-party format.
 *
 * Older boards may contain `{}` or a tldraw snapshot. Empty values become a
 * fresh canvas; legacy tldraw snapshots are converted only for note-card shapes
 * we can identify safely.
 */
export function parseWorkspaceCanvasDocument(
  raw: Record<string, unknown> | null | undefined,
): WorkspaceCanvasDocument {
  if (isWorkspaceCanvasDocument(raw)) {
    return normalizeCanvasDocument(raw);
  }

  const legacy = convertLegacyTldrawSnapshot(raw);
  return legacy ?? createEmptyCanvasDocument();
}

export function serializeWorkspaceCanvasDocument(
  document: WorkspaceCanvasDocument,
): Record<string, unknown> {
  return normalizeCanvasDocument(document) as unknown as Record<string, unknown>;
}

export function addNoteToCanvasDocument(
  document: WorkspaceCanvasDocument,
  note: WorkspaceNoteDocument,
  position = getDefaultNotePosition(document),
): WorkspaceCanvasDocument {
  const objectId = `canvas-note-${note.note_id}-${Date.now()}`;
  return {
    ...document,
    objects: {
      ...document.objects,
      [objectId]: {
        id: objectId,
        kind: "note_card",
        x: position.x,
        y: position.y,
        w: NOTE_CARD_WIDTH,
        h: NOTE_CARD_HEIGHT,
        noteId: note.note_id,
        title: note.title,
        summary: note.summary ?? "",
        markdownPreview: buildMarkdownPreview(note.body_markdown),
        tags: note.tags,
        locked: false,
      },
    },
  };
}

export function refreshCanvasNoteObject(
  object: CanvasObject,
  note: WorkspaceNoteDocument | undefined,
): CanvasObject {
  if (!note || object.kind !== "note_card") {
    return object;
  }
  return {
    ...object,
    title: note.title,
    summary: note.summary ?? "",
    markdownPreview: buildMarkdownPreview(note.body_markdown),
    tags: note.tags,
  };
}

export function deriveWorkspaceArtifactsFromCanvasDocument(
  document: WorkspaceCanvasDocument,
  board: WorkspaceBoardSummary,
  workspaceId: string,
  projectId: string | null,
): CanvasArtifacts {
  const timestamp = new Date().toISOString();
  const objects = Object.values(document.objects).map((object) => ({
    object_id: object.id,
    board_id: board.board_id,
    workspace_id: workspaceId,
    project_id: projectId,
    object_type: object.kind,
    title: object.title,
    summary: object.summary || object.markdownPreview || null,
    note_id: object.noteId ?? null,
    asset_id: null,
    artifact_id: null,
    graph_entity_name: null,
    graph_source_id: null,
    tags: object.tags,
    ingest_eligible: true,
    locked: object.locked,
    created_at: timestamp,
    updated_at: timestamp,
  }));

  const connectors = Object.values(document.connectors)
    .filter((connector) => document.objects[connector.fromObjectId] && document.objects[connector.toObjectId])
    .map((connector) => ({
      connector_id: connector.id,
      board_id: board.board_id,
      workspace_id: workspaceId,
      project_id: projectId,
      from_object_id: connector.fromObjectId,
      to_object_id: connector.toObjectId,
      connector_type: "directed",
      relation_intent: connector.relationIntent || "linked",
      custom_label: connector.label || null,
      user_authored_summary: null,
      ingest_eligible: true,
      created_at: timestamp,
      updated_at: timestamp,
    }));

  return { objects, connectors };
}

export function summarizeCanvasForChat(
  document: WorkspaceCanvasDocument | null,
  boardDocument: WorkspaceBoardDocumentPayload | null,
): string {
  if (!boardDocument || !document) {
    return "No board is selected yet. Create or select a canvas before asking for spatial feedback.";
  }

  const objects = Object.values(document.objects);
  const connectors = Object.values(document.connectors);
  const textSnippets = objects
    .map((object) => object.summary || object.markdownPreview || object.title)
    .filter(Boolean)
    .slice(0, 4);

  return [
    `Board: ${boardDocument.board.title}.`,
    `Live canvas objects: ${objects.length}; connectors: ${connectors.length}.`,
    `Persisted graph objects: ${boardDocument.objects.length}; connectors: ${boardDocument.connectors.length}.`,
    textSnippets.length ? `Visible cards: ${textSnippets.join(" | ")}.` : "No readable cards are on the canvas yet.",
  ].join(" ");
}

export function buildMarkdownPreview(markdown: string): string {
  const text = markdown
    .replace(/^---[\s\S]*?---\s*/m, "")
    .replace(/```[\s\S]*?```/g, " code block ")
    .replace(/[#>*_`[\]()-]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  return text.length > 180 ? `${text.slice(0, 177)}...` : text || "No body yet.";
}

function normalizeCanvasDocument(document: WorkspaceCanvasDocument): WorkspaceCanvasDocument {
  return {
    engine: AGENTIC_CANVAS_ENGINE,
    version: AGENTIC_CANVAS_VERSION,
    camera: {
      x: finiteNumber(document.camera?.x, 0),
      y: finiteNumber(document.camera?.y, 0),
      zoom: clamp(finiteNumber(document.camera?.zoom, 1), 0.2, 3),
    },
    objects: Object.fromEntries(
      Object.values(document.objects ?? {}).map((object) => [
        object.id,
        {
          ...object,
          x: finiteNumber(object.x, 0),
          y: finiteNumber(object.y, 0),
          w: finiteNumber(object.w, NOTE_CARD_WIDTH),
          h: finiteNumber(object.h, NOTE_CARD_HEIGHT),
          tags: Array.isArray(object.tags) ? object.tags : [],
          locked: Boolean(object.locked),
        },
      ]),
    ),
    connectors: Object.fromEntries(
      Object.values(document.connectors ?? {}).map((connector) => [connector.id, connector]),
    ),
  };
}

function convertLegacyTldrawSnapshot(raw: Record<string, unknown> | null | undefined): WorkspaceCanvasDocument | null {
  const store = readLegacyTldrawStore(raw);
  if (!store) {
    return null;
  }

  const document = createEmptyCanvasDocument();
  for (const record of Object.values(store)) {
    if (!isLegacyShapeRecord(record) || record.type !== "workspace_note_card") {
      continue;
    }
    const props = record.props ?? {};
    const noteId = typeof props.noteId === "string" ? props.noteId : null;
    const objectId = record.id.replace(/^shape:/, "legacy-");
    document.objects[objectId] = {
      id: objectId,
      kind: "note_card",
      x: finiteNumber(record.x, 0),
      y: finiteNumber(record.y, 0),
      w: finiteNumber(props.w, NOTE_CARD_WIDTH),
      h: finiteNumber(props.h, NOTE_CARD_HEIGHT),
      noteId,
      title: typeof props.title === "string" ? props.title : "Untitled note",
      summary: typeof props.summary === "string" ? props.summary : "",
      markdownPreview: typeof props.markdownPreview === "string" ? props.markdownPreview : "",
      tags: [],
      locked: Boolean(record.isLocked),
    };
  }

  return document;
}

function readLegacyTldrawStore(raw: Record<string, unknown> | null | undefined): Record<string, unknown> | null {
  if (!raw || typeof raw !== "object") {
    return null;
  }

  const document = raw.document;
  if (!document || typeof document !== "object") {
    return null;
  }

  const store = (document as Record<string, unknown>).store;
  return store && typeof store === "object" ? (store as Record<string, unknown>) : null;
}

function isLegacyShapeRecord(record: unknown): record is {
  id: string;
  typeName: "shape";
  type: string;
  x?: number;
  y?: number;
  isLocked?: boolean;
  props?: Record<string, unknown>;
} {
  if (!record || typeof record !== "object") {
    return false;
  }
  const candidate = record as Record<string, unknown>;
  return candidate.typeName === "shape" && typeof candidate.id === "string" && typeof candidate.type === "string";
}

function getDefaultNotePosition(document: WorkspaceCanvasDocument): { x: number; y: number } {
  const count = Object.keys(document.objects).length;
  return {
    x: 120 + (count % 5) * 36,
    y: 120 + (count % 5) * 32,
  };
}

function finiteNumber(value: unknown, fallback: number): number {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

import { useEffect, useMemo, useRef, useState, type JSX, type PointerEvent as ReactPointerEvent } from "react";
import type { WorkspaceNoteDocument } from "../workspace-types";
import {
  type CanvasCamera,
  type CanvasObject,
  type WorkspaceCanvasDocument,
  refreshCanvasNoteObject,
} from "./canvas-document";

export type WorkspaceCanvasToolId = "select" | "pan" | "connect" | "workspace-note";

type WorkspaceInfiniteCanvasProps = {
  document: WorkspaceCanvasDocument;
  notes: WorkspaceNoteDocument[];
  activeTool: WorkspaceCanvasToolId;
  selectedObjectId: string | null;
  selectedConnectorId: string | null;
  onActiveToolChange: (tool: WorkspaceCanvasToolId) => void;
  onDocumentChange: (document: WorkspaceCanvasDocument, options?: { undoable?: boolean }) => void;
  onSelectedObjectChange: (objectId: string | null) => void;
  onSelectedConnectorChange: (connectorId: string | null) => void;
  onOpenNote: (noteId: string) => void;
  onUpdateNote?: (noteId: string, body_markdown: string) => void;
};

type DragState =
  | {
      kind: "pan";
      pointerId: number;
      startClientX: number;
      startClientY: number;
      startCamera: CanvasCamera;
    }
  | {
      kind: "move";
      pointerId: number;
      objectId: string;
      startClientX: number;
      startClientY: number;
      startX: number;
      startY: number;
    }
  | {
      kind: "resize";
      pointerId: number;
      objectId: string;
      corner: "nw" | "ne" | "sw" | "se";
      startClientX: number;
      startClientY: number;
      startX: number;
      startY: number;
      startW: number;
      startH: number;
    }
  | {
      kind: "connect";
      pointerId: number;
      fromObjectId: string;
      currentWorldPoint: { x: number; y: number };
    };

/**
 * First-party infinite canvas for the workspace product surface.
 *
 * React renders durable objects and cards, while high-frequency camera and
 * drag movement is applied through refs plus `requestAnimationFrame`. That is
 * the key difference between a smooth canvas and a normal React panel: the
 * browser receives cheap transforms during interaction, and React/backend state
 * is updated when the interaction settles.
 */
export function WorkspaceInfiniteCanvas({
  document,
  notes,
  activeTool,
  selectedObjectId,
  selectedConnectorId,
  onActiveToolChange,
  onDocumentChange,
  onSelectedObjectChange,
  onSelectedConnectorChange,
  onOpenNote,
  onUpdateNote,
}: WorkspaceInfiniteCanvasProps): JSX.Element {
  const viewportRef = useRef<HTMLDivElement | null>(null);
  const worldRef = useRef<HTMLDivElement | null>(null);
  const cameraRef = useRef<CanvasCamera>(document.camera);
  const dragRef = useRef<DragState | null>(null);
  const frameRef = useRef<number | null>(null);
  const objectElementRefs = useRef(new Map<string, HTMLElement>());
  const latestDocumentRef = useRef(document);
  const notesById = useMemo(() => new Map(notes.map((note) => [note.note_id, note])), [notes]);
  const [connectionPreview, setConnectionPreview] = useState<{
    fromObjectId: string;
    currentWorldPoint: { x: number; y: number };
  } | null>(null);
  const [editingObjectId, setEditingObjectId] = useState<string | null>(null);
  const [editingBody, setEditingBody] = useState("");
  const editingNoteIdRef = useRef<string | null>(null);
  const editingBodyRef = useRef("");

  useEffect(() => {
    latestDocumentRef.current = document;
    cameraRef.current = document.camera;
    scheduleWorldTransform();
  }, [document]);

  useEffect(() => {
    const viewport = viewportRef.current;
    if (!viewport) {
      return;
    }

    function handleWheel(event: WheelEvent): void {
      if (isEditableKeyboardTarget(event.target)) {
        return;
      }

      event.preventDefault();
      const camera = cameraRef.current;
      if (event.ctrlKey || event.metaKey) {
        const currentViewport = viewportRef.current;
        if (!currentViewport) {
          return;
        }
        const rect = currentViewport.getBoundingClientRect();
        const pointer = { x: event.clientX - rect.left, y: event.clientY - rect.top };
        const before = screenToWorld(pointer, camera);
        const nextZoom = clamp(camera.zoom * (event.deltaY < 0 ? 1.08 : 0.92), 0.2, 3);
        cameraRef.current = {
          x: pointer.x - before.x * nextZoom,
          y: pointer.y - before.y * nextZoom,
          zoom: nextZoom,
        };
      } else {
        cameraRef.current = {
          ...camera,
          x: camera.x - event.deltaX,
          y: camera.y - event.deltaY,
        };
      }
      scheduleWorldTransform();
      commitCamera();
    }

    viewport.addEventListener("wheel", handleWheel, { passive: false });
    return () => viewport.removeEventListener("wheel", handleWheel);
  }, []);

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent): void {
      if (isEditableKeyboardTarget(event.target) || event.repeat) {
        return;
      }
      if (event.key === " " || event.key === "Spacebar") {
        event.preventDefault();
        onActiveToolChange("pan");
      }
    }

    function handleKeyUp(event: KeyboardEvent): void {
      if (event.key === " " || event.key === "Spacebar") {
        event.preventDefault();
        onActiveToolChange("select");
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    window.addEventListener("keyup", handleKeyUp);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("keyup", handleKeyUp);
    };
  }, [onActiveToolChange]);

  function scheduleWorldTransform(): void {
    if (frameRef.current !== null) {
      return;
    }
    frameRef.current = window.requestAnimationFrame(() => {
      frameRef.current = null;
      const world = worldRef.current;
      if (!world) {
        return;
      }
      const camera = cameraRef.current;
      world.style.transform = `translate3d(${camera.x}px, ${camera.y}px, 0) scale(${camera.zoom})`;
    });
  }

  function commitCamera(): void {
    const nextDocument = {
      ...latestDocumentRef.current,
      camera: cameraRef.current,
    };
    latestDocumentRef.current = nextDocument;
    onDocumentChange(nextDocument, { undoable: false });
  }

  function handleViewportPointerDown(event: ReactPointerEvent<HTMLDivElement>): void {
    if (event.button === 1 || activeTool === "pan") {
      event.preventDefault();
      capturePointer(event.currentTarget, event.pointerId);
      dragRef.current = {
        kind: "pan",
        pointerId: event.pointerId,
        startClientX: event.clientX,
        startClientY: event.clientY,
        startCamera: cameraRef.current,
      };
      return;
    }

    if (event.target === event.currentTarget) {
      onSelectedObjectChange(null);
      onSelectedConnectorChange(null);
    }
  }

  function handleViewportPointerMove(event: ReactPointerEvent<HTMLDivElement>): void {
    const drag = dragRef.current;
    if (!drag) {
      return;
    }

    if (drag.kind === "pan") {
      cameraRef.current = {
        ...drag.startCamera,
        x: drag.startCamera.x + event.clientX - drag.startClientX,
        y: drag.startCamera.y + event.clientY - drag.startClientY,
      };
      scheduleWorldTransform();
      return;
    }

    if (drag.kind === "connect") {
      const point = clientToWorldPoint(event.clientX, event.clientY);
      dragRef.current = { ...drag, currentWorldPoint: point };
      setConnectionPreview({ fromObjectId: drag.fromObjectId, currentWorldPoint: point });
    }
  }

  function handleViewportPointerUp(event: ReactPointerEvent<HTMLDivElement>): void {
    const drag = dragRef.current;
    if (!drag) {
      return;
    }

    dragRef.current = null;
    releasePointer(event.currentTarget, event.pointerId);

    if (drag.kind === "pan") {
      commitCamera();
    } else if (drag.kind === "connect") {
      setConnectionPreview(null);
      commitConnectorFromPointer(drag.fromObjectId, event.clientX, event.clientY);
    }
  }

  function handleObjectPointerDown(
    event: ReactPointerEvent<HTMLElement>,
    object: CanvasObject,
  ): void {
    event.stopPropagation();
    onSelectedObjectChange(object.id);
    onSelectedConnectorChange(null);

    if (activeTool === "connect") {
      const point = clientToWorldPoint(event.clientX, event.clientY);
      capturePointer(event.currentTarget, event.pointerId);
      dragRef.current = {
        kind: "connect",
        pointerId: event.pointerId,
        fromObjectId: object.id,
        currentWorldPoint: point,
      };
      setConnectionPreview({ fromObjectId: object.id, currentWorldPoint: point });
      return;
    }

    if (activeTool !== "select" || object.locked) {
      return;
    }

    capturePointer(event.currentTarget, event.pointerId);
    dragRef.current = {
      kind: "move",
      pointerId: event.pointerId,
      objectId: object.id,
      startClientX: event.clientX,
      startClientY: event.clientY,
      startX: object.x,
      startY: object.y,
    };
  }

  function handleObjectPointerMove(event: ReactPointerEvent<HTMLElement>): void {
    const drag = dragRef.current;
    if (!drag) {
      return;
    }

    if (drag.kind === "move") {
      const dx = (event.clientX - drag.startClientX) / cameraRef.current.zoom;
      const dy = (event.clientY - drag.startClientY) / cameraRef.current.zoom;
      const nextX = drag.startX + dx;
      const nextY = drag.startY + dy;
      const element = objectElementRefs.current.get(drag.objectId);
      if (element) {
        element.style.transform = `translate3d(${nextX}px, ${nextY}px, 0)`;
      }
      return;
    }

    if (drag.kind === "resize") {
      const dx = (event.clientX - drag.startClientX) / cameraRef.current.zoom;
      const dy = (event.clientY - drag.startClientY) / cameraRef.current.zoom;
      const MIN_W = 160;
      const MIN_H = 100;

      let dw = 0;
      let dh = 0;
      let ddx = 0;
      let ddy = 0;

      if (drag.corner === "se") {
        dw = dx; dh = dy;
      } else if (drag.corner === "sw") {
        dw = -dx; dh = dy; ddx = dx;
      } else if (drag.corner === "ne") {
        dw = dx; dh = -dy; ddy = dy;
      } else if (drag.corner === "nw") {
        dw = -dx; dh = -dy; ddx = dx; ddy = dy;
      }

      const nextW = Math.max(MIN_W, drag.startW + dw);
      const nextH = Math.max(MIN_H, drag.startH + dh);
      const nextX = drag.startX + ddx;
      const nextY = drag.startY + ddy;

      const element = objectElementRefs.current.get(drag.objectId);
      if (element) {
        element.style.width = `${nextW}px`;
        element.style.height = `${nextH}px`;
        element.style.transform = `translate3d(${nextX}px, ${nextY}px, 0)`;
      }
    }
  }

  function handleObjectPointerUp(event: ReactPointerEvent<HTMLElement>): void {
    const drag = dragRef.current;
    if (!drag) {
      return;
    }

    dragRef.current = null;
    releasePointer(event.currentTarget, event.pointerId);

    if (drag.kind === "connect") {
      setConnectionPreview(null);
      commitConnectorFromPointer(drag.fromObjectId, event.clientX, event.clientY);
      return;
    }

    if (drag.kind === "move") {
      const dx = (event.clientX - drag.startClientX) / cameraRef.current.zoom;
      const dy = (event.clientY - drag.startClientY) / cameraRef.current.zoom;
      const object = latestDocumentRef.current.objects[drag.objectId];
      if (!object) {
        return;
      }

      const nextDocument = {
        ...latestDocumentRef.current,
        objects: {
          ...latestDocumentRef.current.objects,
          [drag.objectId]: {
            ...object,
            x: Math.round(drag.startX + dx),
            y: Math.round(drag.startY + dy),
          },
        },
      };
      latestDocumentRef.current = nextDocument;
      onDocumentChange(nextDocument);
      return;
    }

    if (drag.kind === "resize") {
      const dx = (event.clientX - drag.startClientX) / cameraRef.current.zoom;
      const dy = (event.clientY - drag.startClientY) / cameraRef.current.zoom;
      const MIN_W = 160;
      const MIN_H = 100;

      let dw = 0;
      let dh = 0;
      let ddx = 0;
      let ddy = 0;

      if (drag.corner === "se") {
        dw = dx; dh = dy;
      } else if (drag.corner === "sw") {
        dw = -dx; dh = dy; ddx = dx;
      } else if (drag.corner === "ne") {
        dw = dx; dh = -dy; ddy = dy;
      } else if (drag.corner === "nw") {
        dw = -dx; dh = -dy; ddx = dx; ddy = dy;
      }

      const object = latestDocumentRef.current.objects[drag.objectId];
      if (!object) {
        return;
      }

      const nextDocument = {
        ...latestDocumentRef.current,
        objects: {
          ...latestDocumentRef.current.objects,
          [drag.objectId]: {
            ...object,
            x: Math.round(drag.startX + ddx),
            y: Math.round(drag.startY + ddy),
            w: Math.max(MIN_W, Math.round(drag.startW + dw)),
            h: Math.max(MIN_H, Math.round(drag.startH + dh)),
          },
        },
      };
      latestDocumentRef.current = nextDocument;
      onDocumentChange(nextDocument);
    }
  }

  /**
   * Complete connector creation on pointer-up instead of relying on
   * `pointerenter`.
   *
   * Pointer capture keeps drag events routed to the source card in several
   * browsers, which means a target card may never receive `pointerenter`.
   * Looking up the card under the released pointer gives the canvas a stable
   * drag-from-card, drop-on-card connector interaction.
   */
  function commitConnectorFromPointer(fromObjectId: string, clientX: number, clientY: number): void {
    const targetObjectId = readCanvasObjectIdAtPoint(clientX, clientY);
    if (!targetObjectId || targetObjectId === fromObjectId) {
      return;
    }

    const existingConnector = Object.values(latestDocumentRef.current.connectors).find(
      (connector) => connector.fromObjectId === fromObjectId && connector.toObjectId === targetObjectId,
    );
    if (existingConnector) {
      onSelectedObjectChange(null);
      onSelectedConnectorChange(existingConnector.id);
      onActiveToolChange("select");
      return;
    }

    const connectorId = `canvas-connector-${fromObjectId}-${targetObjectId}-${Date.now()}`;
    const nextDocument = {
      ...latestDocumentRef.current,
      connectors: {
        ...latestDocumentRef.current.connectors,
        [connectorId]: {
          id: connectorId,
          fromObjectId,
          toObjectId: targetObjectId,
          relationIntent: "linked",
          label: "",
        },
      },
    };
    latestDocumentRef.current = nextDocument;
    onDocumentChange(nextDocument);
    onSelectedObjectChange(null);
    onSelectedConnectorChange(connectorId);
    onActiveToolChange("select");
  }

  function readCanvasObjectIdAtPoint(clientX: number, clientY: number): string | null {
    const element = globalThis.document.elementFromPoint?.(clientX, clientY);
    const objectElement = element?.closest<HTMLElement>("[data-canvas-object-id]");
    return objectElement?.dataset.canvasObjectId ?? null;
  }

  function clientToWorldPoint(clientX: number, clientY: number): { x: number; y: number } {
    const rect = viewportRef.current?.getBoundingClientRect();
    if (!rect) {
      return { x: 0, y: 0 };
    }
    return screenToWorld(
      {
        x: finiteNumber(clientX, 0) - rect.left,
        y: finiteNumber(clientY, 0) - rect.top,
      },
      cameraRef.current,
    );
  }

  const visibleObjects = Object.values(document.objects).map((object) =>
    refreshCanvasNoteObject(object, object.noteId ? notesById.get(object.noteId) : undefined),
  );
  const connectors = Object.values(document.connectors);

  return (
    <div
      ref={viewportRef}
      className={`workspace-infinite-canvas workspace-infinite-canvas-tool-${activeTool}`}
      data-testid="workspace-infinite-canvas"
      onPointerDown={handleViewportPointerDown}
      onPointerMove={handleViewportPointerMove}
      onPointerUp={handleViewportPointerUp}
      onPointerCancel={handleViewportPointerUp}
    >
      <div ref={worldRef} className="workspace-canvas-world">
        <svg className="workspace-canvas-connectors" aria-hidden="true">
          <defs>
            <marker
              id="workspace-arrow-head"
              markerWidth="10"
              markerHeight="10"
              refX="8"
              refY="5"
              orient="auto"
              markerUnits="strokeWidth"
            >
              <path d="M 0 0 L 10 5 L 0 10 z" />
            </marker>
          </defs>
          {connectors.map((connector) => (
            <ConnectorLine
              key={connector.id}
              connector={connector}
              objects={document.objects}
              isSelected={selectedConnectorId === connector.id}
              onSelect={() => {
                onSelectedObjectChange(null);
                onSelectedConnectorChange(connector.id);
              }}
            />
          ))}
          {connectionPreview ? (
            <ConnectionPreview
              fromObject={document.objects[connectionPreview.fromObjectId]}
              currentWorldPoint={connectionPreview.currentWorldPoint}
            />
          ) : null}
        </svg>

        {visibleObjects.map((object) => (
          <article
            key={object.id}
            ref={(element) => {
              if (element) {
                objectElementRefs.current.set(object.id, element);
              } else {
                objectElementRefs.current.delete(object.id);
              }
            }}
            className={`workspace-canvas-card ${selectedObjectId === object.id ? "is-selected" : ""}`}
            style={{
              width: object.w,
              height: object.h,
              transform: `translate3d(${object.x}px, ${object.y}px, 0)`,
            }}
            data-testid="workspace-canvas-card"
            data-canvas-object-id={object.id}
            onPointerDown={(event) => handleObjectPointerDown(event, object)}
            onPointerMove={handleObjectPointerMove}
            onPointerUp={handleObjectPointerUp}
            onPointerCancel={handleObjectPointerUp}
            onDoubleClick={() => {
              if (object.noteId && notesById.get(object.noteId)) {
                const note = notesById.get(object.noteId)!;
                setEditingObjectId(object.id);
                setEditingBody(note.body_markdown);
                editingNoteIdRef.current = object.noteId;
                editingBodyRef.current = note.body_markdown;
              } else if (object.noteId) {
                onOpenNote(object.noteId);
              }
            }}
          >
            {editingObjectId === object.id ? (
              <textarea
                className="workspace-canvas-card-editor"
                value={editingBody}
                onChange={(e) => {
                  setEditingBody(e.target.value);
                  editingBodyRef.current = e.target.value;
                }}
                onBlur={() => {
                  const noteId = editingNoteIdRef.current;
                  const body = editingBodyRef.current;
                  if (noteId) {
                    onUpdateNote?.(noteId, body);
                  }
                  setEditingObjectId(null);
                  editingNoteIdRef.current = null;
                  editingBodyRef.current = "";
                }}
                onKeyDown={(e) => {
                  if (e.key === "Escape") {
                    setEditingObjectId(null);
                    editingNoteIdRef.current = null;
                    editingBodyRef.current = "";
                  }
                }}
                onPointerDown={(e) => e.stopPropagation()}
                autoFocus
              />
            ) : (
              <>
                <span>{object.kind === "note_card" ? "Markdown note" : object.kind}</span>
                <strong>{object.title || "Untitled note"}</strong>
                <p>{object.summary || object.markdownPreview || "Open the note editor to add content."}</p>
                {object.tags.length > 0 ? <small>{object.tags.slice(0, 4).join(" / ")}</small> : null}
              </>
            )}
            {selectedObjectId === object.id && activeTool === "select" && editingObjectId !== object.id ? (
              <>
                <div
                  className="workspace-canvas-resize-handle workspace-canvas-resize-handle-nw"
                  onPointerDown={(event) => {
                    event.stopPropagation();
                    capturePointer(event.currentTarget, event.pointerId);
                    dragRef.current = {
                      kind: "resize",
                      pointerId: event.pointerId,
                      objectId: object.id,
                      corner: "nw",
                      startClientX: event.clientX,
                      startClientY: event.clientY,
                      startX: object.x,
                      startY: object.y,
                      startW: object.w,
                      startH: object.h,
                    };
                  }}
                />
                <div
                  className="workspace-canvas-resize-handle workspace-canvas-resize-handle-ne"
                  onPointerDown={(event) => {
                    event.stopPropagation();
                    capturePointer(event.currentTarget, event.pointerId);
                    dragRef.current = {
                      kind: "resize",
                      pointerId: event.pointerId,
                      objectId: object.id,
                      corner: "ne",
                      startClientX: event.clientX,
                      startClientY: event.clientY,
                      startX: object.x,
                      startY: object.y,
                      startW: object.w,
                      startH: object.h,
                    };
                  }}
                />
                <div
                  className="workspace-canvas-resize-handle workspace-canvas-resize-handle-sw"
                  onPointerDown={(event) => {
                    event.stopPropagation();
                    capturePointer(event.currentTarget, event.pointerId);
                    dragRef.current = {
                      kind: "resize",
                      pointerId: event.pointerId,
                      objectId: object.id,
                      corner: "sw",
                      startClientX: event.clientX,
                      startClientY: event.clientY,
                      startX: object.x,
                      startY: object.y,
                      startW: object.w,
                      startH: object.h,
                    };
                  }}
                />
                <div
                  className="workspace-canvas-resize-handle workspace-canvas-resize-handle-se"
                  onPointerDown={(event) => {
                    event.stopPropagation();
                    capturePointer(event.currentTarget, event.pointerId);
                    dragRef.current = {
                      kind: "resize",
                      pointerId: event.pointerId,
                      objectId: object.id,
                      corner: "se",
                      startClientX: event.clientX,
                      startClientY: event.clientY,
                      startX: object.x,
                      startY: object.y,
                      startW: object.w,
                      startH: object.h,
                    };
                  }}
                />
                <EdgeDot
                  position="top"
                  objectId={object.id}
                  clientToWorldPoint={clientToWorldPoint}
                  dragRef={dragRef}
                  setConnectionPreview={setConnectionPreview}
                  commitConnectorFromPointer={commitConnectorFromPointer}
                />
                <EdgeDot
                  position="right"
                  objectId={object.id}
                  clientToWorldPoint={clientToWorldPoint}
                  dragRef={dragRef}
                  setConnectionPreview={setConnectionPreview}
                  commitConnectorFromPointer={commitConnectorFromPointer}
                />
                <EdgeDot
                  position="bottom"
                  objectId={object.id}
                  clientToWorldPoint={clientToWorldPoint}
                  dragRef={dragRef}
                  setConnectionPreview={setConnectionPreview}
                  commitConnectorFromPointer={commitConnectorFromPointer}
                />
                <EdgeDot
                  position="left"
                  objectId={object.id}
                  clientToWorldPoint={clientToWorldPoint}
                  dragRef={dragRef}
                  setConnectionPreview={setConnectionPreview}
                  commitConnectorFromPointer={commitConnectorFromPointer}
                />
              </>
            ) : null}
          </article>
        ))}
      </div>
    </div>
  );
}

function ConnectorLine({
  connector,
  objects,
  isSelected,
  onSelect,
}: {
  connector: { id: string; fromObjectId: string; toObjectId: string };
  objects: Record<string, CanvasObject>;
  isSelected: boolean;
  onSelect: () => void;
}): JSX.Element | null {
  const from = objects[connector.fromObjectId];
  const to = objects[connector.toObjectId];
  if (!from || !to) {
    return null;
  }
  const start = edgePoint(from, centerOf(to));
  const end = edgePoint(to, centerOf(from));
  const d = bezierPath(start, end);
  return (
    <path
      className={isSelected ? "is-selected" : undefined}
      d={d}
      fill="none"
      markerEnd="url(#workspace-arrow-head)"
      onPointerDown={(event) => {
        event.stopPropagation();
        onSelect();
      }}
    />
  );
}

function ConnectionPreview({
  fromObject,
  currentWorldPoint,
}: {
  fromObject: CanvasObject | undefined;
  currentWorldPoint: { x: number; y: number };
}): JSX.Element | null {
  if (!fromObject) {
    return null;
  }
  const start = edgePoint(fromObject, currentWorldPoint);
  const d = bezierPath(start, currentWorldPoint);
  return <path className="is-preview" d={d} fill="none" />;
}

function EdgeDot({
  position,
  objectId,
  clientToWorldPoint,
  dragRef,
  setConnectionPreview,
  commitConnectorFromPointer,
}: {
  position: "top" | "right" | "bottom" | "left";
  objectId: string;
  clientToWorldPoint: (clientX: number, clientY: number) => { x: number; y: number };
  dragRef: React.MutableRefObject<DragState | null>;
  setConnectionPreview: React.Dispatch<
    React.SetStateAction<{ fromObjectId: string; currentWorldPoint: { x: number; y: number } } | null>
  >;
  commitConnectorFromPointer: (fromObjectId: string, clientX: number, clientY: number) => void;
}): JSX.Element {
  function handlePointerDown(event: ReactPointerEvent<HTMLDivElement>): void {
    event.stopPropagation();
    const point = clientToWorldPoint(event.clientX, event.clientY);
    capturePointer(event.currentTarget, event.pointerId);
    dragRef.current = {
      kind: "connect",
      pointerId: event.pointerId,
      fromObjectId: objectId,
      currentWorldPoint: point,
    };
    setConnectionPreview({ fromObjectId: objectId, currentWorldPoint: point });
  }

  function handlePointerMove(event: ReactPointerEvent<HTMLDivElement>): void {
    const drag = dragRef.current;
    if (!drag || drag.kind !== "connect") return;
    const point = clientToWorldPoint(event.clientX, event.clientY);
    dragRef.current = { ...drag, currentWorldPoint: point };
    setConnectionPreview({ fromObjectId: drag.fromObjectId, currentWorldPoint: point });
  }

  function handlePointerUp(event: ReactPointerEvent<HTMLDivElement>): void {
    const drag = dragRef.current;
    if (!drag || drag.kind !== "connect") return;
    dragRef.current = null;
    releasePointer(event.currentTarget, event.pointerId);
    setConnectionPreview(null);
    commitConnectorFromPointer(drag.fromObjectId, event.clientX, event.clientY);
  }

  return (
    <div
      className={`workspace-canvas-edge-dot workspace-canvas-edge-dot-${position}`}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onPointerCancel={handlePointerUp}
    />
  );
}

function centerOf(object: CanvasObject): { x: number; y: number } {
  return {
    x: object.x + object.w / 2,
    y: object.y + object.h / 2,
  };
}

function edgePoint(target: CanvasObject, fromPoint: { x: number; y: number }): { x: number; y: number } {
  const cx = target.x + target.w / 2;
  const cy = target.y + target.h / 2;
  const dx = fromPoint.x - cx;
  const dy = fromPoint.y - cy;
  if (dx === 0 && dy === 0) {
    return { x: cx + target.w / 2, y: cy };
  }
  const absDx = Math.abs(dx);
  const absDy = Math.abs(dy);
  const halfW = target.w / 2;
  const halfH = target.h / 2;
  const scaleX = halfW / absDx;
  const scaleY = halfH / absDy;
  const scale = Math.min(scaleX, scaleY);
  return {
    x: cx + dx * scale,
    y: cy + dy * scale,
  };
}

function bezierPath(
  start: { x: number; y: number },
  end: { x: number; y: number },
): string {
  const dx = end.x - start.x;
  const dy = end.y - start.y;
  const isHorizontal = Math.abs(dx) > Math.abs(dy);
  const offset = Math.min(Math.abs(isHorizontal ? dx : dy) * 0.5, 120);
  let cp1x: number;
  let cp1y: number;
  let cp2x: number;
  let cp2y: number;
  if (isHorizontal) {
    cp1x = start.x + (dx > 0 ? offset : -offset);
    cp1y = start.y;
    cp2x = end.x - (dx > 0 ? offset : -offset);
    cp2y = end.y;
  } else {
    cp1x = start.x;
    cp1y = start.y + (dy > 0 ? offset : -offset);
    cp2x = end.x;
    cp2y = end.y - (dy > 0 ? offset : -offset);
  }
  return `M ${start.x} ${start.y} C ${cp1x} ${cp1y}, ${cp2x} ${cp2y}, ${end.x} ${end.y}`;
}

function screenToWorld(point: { x: number; y: number }, camera: CanvasCamera): { x: number; y: number } {
  return {
    x: (point.x - camera.x) / camera.zoom,
    y: (point.y - camera.y) / camera.zoom,
  };
}

function isEditableKeyboardTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false;
  }

  const tagName = target.tagName.toLowerCase();
  return (
    tagName === "input" ||
    tagName === "textarea" ||
    tagName === "select" ||
    target.isContentEditable ||
    Boolean(target.closest("[contenteditable='true'], [role='textbox']"))
  );
}

function capturePointer(element: HTMLElement, pointerId: number): void {
  if (typeof element.setPointerCapture === "function") {
    element.setPointerCapture(pointerId);
  }
}

function releasePointer(element: HTMLElement, pointerId: number): void {
  if (typeof element.hasPointerCapture === "function" && element.hasPointerCapture(pointerId)) {
    element.releasePointerCapture(pointerId);
  }
}

function finiteNumber(value: unknown, fallback: number): number {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

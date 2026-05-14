/**
 * excalidraw-adapter.ts
 *
 * Converts between Excalidraw scene format and our WorkspaceCanvasDocument format.
 * This allows Excalidraw drawings to be stored in our backend alongside native boards.
 */

import type { ExcalidrawElement } from "@excalidraw/excalidraw/element/types";

/** Our internal board document shape (simplified) */
export interface WorkspaceCanvasDocument {
  id: string;
  title: string;
  type: "native" | "excalidraw";
  objects: CanvasObject[];
  connectors: CanvasConnector[];
  camera: { x: number; y: number; zoom: number };
  createdAt: string;
  updatedAt: string;
}

interface CanvasObject {
  id: string;
  type: "note" | "text" | "shape";
  x: number;
  y: number;
  w: number;
  h: number;
  content?: string;
}

interface CanvasConnector {
  id: string;
  fromId: string;
  toId: string;
}

/** Convert Excalidraw scene elements to our board format */
export function excalidrawSceneToBoardDocument(
  elements: ExcalidrawElement[],
  boardId: string,
  title: string
): WorkspaceCanvasDocument {
  const objects: CanvasObject[] = [];
  const connectors: CanvasConnector[] = [];

  for (const el of elements) {
    if (el.type === "text" || el.type === "rectangle" || el.type === "ellipse" || el.type === "diamond") {
      objects.push({
        id: el.id,
        type: el.type === "text" ? "text" : "shape",
        x: el.x,
        y: el.y,
        w: el.width ?? 100,
        h: el.height ?? 100,
        content: (el as any).text ?? undefined,
      });
    } else if (el.type === "arrow" || el.type === "line") {
      // Arrows may have binding start/end — we store them as connectors
      const bindingStart = (el as any).startBinding?.elementId;
      const bindingEnd = (el as any).endBinding?.elementId;
      if (bindingStart && bindingEnd) {
        connectors.push({
          id: el.id,
          fromId: bindingStart,
          toId: bindingEnd,
        });
      }
    }
  }

  return {
    id: boardId,
    title,
    type: "excalidraw",
    objects,
    connectors,
    camera: { x: 0, y: 0, zoom: 1 },
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  };
}

/** Convert our board format to Excalidraw scene elements (best-effort) */
export function boardDocumentToExcalidrawScene(
  doc: WorkspaceCanvasDocument
): { elements: ExcalidrawElement[] } {
  const elements: ExcalidrawElement[] = [];

  for (const obj of doc.objects) {
    if (obj.type === "text") {
      elements.push({
        id: obj.id,
        type: "text",
        x: obj.x,
        y: obj.y,
        width: obj.w,
        height: obj.h,
        text: obj.content ?? "",
        fontSize: 20,
        fontFamily: 1,
        textAlign: "left",
        verticalAlign: "top",
        baseline: 18,
        version: 1,
        versionNonce: Date.now(),
        isDeleted: false,
        fillStyle: "solid",
        strokeWidth: 1,
        strokeStyle: "solid",
        roughness: 1,
        opacity: 100,
        angle: 0,
        groupIds: [],
        strokeColor: "#000000",
        backgroundColor: "transparent",
        seed: Math.floor(Math.random() * 100000),
        roundness: null,
        boundElements: null,
        updated: Date.now(),
        link: null,
        locked: false,
        originalText: obj.content ?? "",
        lineHeight: 1.25,
      } as unknown as ExcalidrawElement);
    } else if (obj.type === "shape") {
      elements.push({
        id: obj.id,
        type: "rectangle",
        x: obj.x,
        y: obj.y,
        width: obj.w,
        height: obj.h,
        version: 1,
        versionNonce: Date.now(),
        isDeleted: false,
        fillStyle: "solid",
        strokeWidth: 1,
        strokeStyle: "solid",
        roughness: 1,
        opacity: 100,
        angle: 0,
        groupIds: [],
        strokeColor: "#000000",
        backgroundColor: "#a5d8ff",
        seed: Math.floor(Math.random() * 100000),
        roundness: null,
        boundElements: null,
        updated: Date.now(),
        link: null,
        locked: false,
      } as unknown as ExcalidrawElement);
    }
  }

  return { elements };
}

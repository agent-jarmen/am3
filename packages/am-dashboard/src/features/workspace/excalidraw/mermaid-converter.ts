/**
 * mermaid-converter.ts
 *
 * Convert Mermaid diagram syntax to Excalidraw elements.
 * Uses @excalidraw/mermaid-to-excalidraw for the heavy lifting.
 */

import { parseMermaidToExcalidraw } from "@excalidraw/mermaid-to-excalidraw";
import { convertToExcalidrawElements } from "@excalidraw/excalidraw";
import type { ExcalidrawElement } from "@excalidraw/excalidraw/element/types";

export interface MermaidConvertResult {
  elements: ExcalidrawElement[];
  files: Record<string, unknown>;
}

/**
 * Parse a Mermaid diagram definition into Excalidraw elements.
 *
 * Example:
 *   const result = await convertMermaidToExcalidraw(`
 *     graph TD
 *       A[Start] --> B{Decision}
 *       B -->|Yes| C[Do thing]
 *       B -->|No| D[Do other thing]
 *   `);
 *   excalidrawAPI.updateScene({ elements: result.elements });
 */
export async function convertMermaidToExcalidraw(
  definition: string,
): Promise<MermaidConvertResult> {
  const { elements, files } = await parseMermaidToExcalidraw(definition, {
    themeVariables: { fontSize: "20px" },
  });

  // The parser returns "skeleton" elements; convert to fully qualified ones
  const excalidrawElements = convertToExcalidrawElements(
    elements,
    { regenerateIds: true },
  ) as unknown as ExcalidrawElement[];

  return { elements: excalidrawElements, files: files ?? {} };
}

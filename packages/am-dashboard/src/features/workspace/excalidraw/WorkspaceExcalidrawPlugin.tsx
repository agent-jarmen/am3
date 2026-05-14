/**
 * WorkspaceExcalidrawPlugin.tsx
 *
 * Excalidraw as a workspace whiteboard. Each drawing is a workspace board
 * persisted as Excalidraw scene JSON in the board's tldraw_document field.
 *
 * Features:
 *  - Auto-save on every scene change (debounced)
 *  - Mermaid-to-Excalidraw conversion panel (AI/agent-ready)
 *  - Dark theme, customized UI
 */

import React, { useCallback, useRef, useState } from "react";
import type { ExcalidrawImperativeAPI } from "@excalidraw/excalidraw/types";
import type { ExcalidrawElement } from "@excalidraw/excalidraw/element/types";
import type { AppState, BinaryFiles } from "@excalidraw/excalidraw/types";
import "@excalidraw/excalidraw/index.css";
import { convertMermaidToExcalidraw } from "./mermaid-converter";

interface WorkspaceExcalidrawPluginProps {
  initialElements?: ExcalidrawElement[];
  initialAppState?: Record<string, unknown>;
  onSave?: (elements: ExcalidrawElement[], appState: Record<string, unknown>) => void;
  title?: string;
}

const ExcalidrawLazy = React.lazy(async () => {
  const mod = await import("@excalidraw/excalidraw");
  return { default: mod.Excalidraw };
});

export const WorkspaceExcalidrawPlugin: React.FC<WorkspaceExcalidrawPluginProps> = ({
  initialElements,
  initialAppState,
  onSave,
  title = "Untitled Drawing",
}) => {
  const excalidrawRef = useRef<ExcalidrawImperativeAPI | null>(null);
  const [lastSaved, setLastSaved] = useState<Date | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [theme, setTheme] = useState<"light" | "dark">(
    (initialAppState?.theme as "light" | "dark") || "dark"
  );
  const [showMermaidPanel, setShowMermaidPanel] = useState(false);
  const [mermaidInput, setMermaidInput] = useState("");
  const [mermaidError, setMermaidError] = useState<string | null>(null);
  const [isConverting, setIsConverting] = useState(false);
  const pendingSaveRef = useRef(false);

  const triggerSave = useCallback(
    (elements: readonly ExcalidrawElement[], appState: AppState) => {
      if (appState.theme && appState.theme !== theme) {
        setTheme(appState.theme);
      }
      if (!onSave) return;
      pendingSaveRef.current = true;
      window.clearTimeout((triggerSave as unknown as { _timer?: number })._timer);
      (triggerSave as unknown as { _timer?: number })._timer = window.setTimeout(() => {
        if (pendingSaveRef.current) {
          pendingSaveRef.current = false;
          setIsSaving(true);
          onSave(elements as ExcalidrawElement[], appState as unknown as Record<string, unknown>);
          setLastSaved(new Date());
          setIsSaving(false);
        }
      }, 800);
    },
    [onSave]
  );

  const handleManualSave = useCallback(() => {
    const api = excalidrawRef.current;
    if (!api || !onSave) return;
    const elements = api.getSceneElements();
    const appState = api.getAppState();
    setIsSaving(true);
    onSave(elements as ExcalidrawElement[], appState as unknown as Record<string, unknown>);
    setLastSaved(new Date());
    setIsSaving(false);
  }, [onSave]);

  const handleMermaidConvert = useCallback(async () => {
    if (!mermaidInput.trim() || !excalidrawRef.current) return;
    setIsConverting(true);
    setMermaidError(null);
    try {
      const { elements } = await convertMermaidToExcalidraw(mermaidInput.trim());
      excalidrawRef.current.updateScene({ elements });
      setMermaidInput("");
      setShowMermaidPanel(false);
    } catch (err) {
      setMermaidError(err instanceof Error ? err.message : "Failed to parse Mermaid diagram");
    } finally {
      setIsConverting(false);
    }
  }, [mermaidInput]);

  const initialData = {
    elements: initialElements ?? [],
    appState: {
      viewBackgroundColor: theme === "dark" ? "#1a1a2e" : "#ffffff",
      theme,
      ...initialAppState,
    } as unknown as AppState,
  };

  return (
    <div className="workspace-excalidraw-plugin">
      <div className="workspace-excalidraw-toolbar">
        <h4>{title}</h4>
        <div className="workspace-excalidraw-actions">
          <button
            type="button"
            className="workspace-excalidraw-btn workspace-excalidraw-btn-secondary"
            onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
            title="Toggle theme"
          >
            {theme === "dark" ? "☀ Light" : "🌙 Dark"}
          </button>
          <button
            type="button"
            className="workspace-excalidraw-btn workspace-excalidraw-btn-secondary"
            onClick={() => setShowMermaidPanel((s) => !s)}
          >
            {showMermaidPanel ? "Close Mermaid" : "Mermaid → Draw"}
          </button>
          <button
            type="button"
            onClick={handleManualSave}
            className="workspace-excalidraw-btn"
            disabled={isSaving}
          >
            {isSaving ? "Saving…" : "Save"}
          </button>
          {lastSaved && (
            <span className="workspace-excalidraw-saved">
              Saved {lastSaved.toLocaleTimeString()}
            </span>
          )}
        </div>
      </div>

      {showMermaidPanel && (
        <div className="workspace-excalidraw-mermaid-panel">
          <textarea
            value={mermaidInput}
            onChange={(e) => setMermaidInput(e.target.value)}
            placeholder={`Paste Mermaid syntax here, e.g.:\ngraph TD\n  A[Start] --> B{Decision}\n  B -->|Yes| C[Action]`}
            rows={6}
          />
          {mermaidError && <div className="workspace-excalidraw-mermaid-error">{mermaidError}</div>}
          <div className="workspace-excalidraw-mermaid-actions">
            <button
              type="button"
              className="workspace-excalidraw-btn"
              onClick={handleMermaidConvert}
              disabled={isConverting || !mermaidInput.trim()}
            >
              {isConverting ? "Converting…" : "Convert to Drawing"}
            </button>
          </div>
        </div>
      )}

      <div className="workspace-excalidraw-canvas">
        <React.Suspense
          fallback={
            <div style={{ color: "var(--ink-muted)", padding: 20 }}>Loading Excalidraw…</div>
          }
        >
          <ExcalidrawLazy
            excalidrawAPI={(api) => {
              excalidrawRef.current = api;
            }}
            initialData={initialData}
            theme={theme}
            onChange={triggerSave}
            name={title}
            UIOptions={{
              canvasActions: {
                changeViewBackgroundColor: true,
                clearCanvas: true,
                export: { saveFileToDisk: true },
                loadScene: false,
                saveToActiveFile: false,
                toggleTheme: true,
              },
            }}
          />
        </React.Suspense>
      </div>
    </div>
  );
};

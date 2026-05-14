import { useEffect, useImperativeHandle, useRef, useState, forwardRef, useCallback } from "react";
import { Graph, NodeEvent, EdgeEvent, CanvasEvent } from "@antv/g6";
import type { IElementEvent } from "@antv/g6";
import type { WorkspaceGraphPayload } from "../workspace-types";
import { buildG6GraphData } from "./g6-adapter";
import { buildG6Options } from "./g6-config";

export type G6GraphRef = {
  fit: () => void;
  stopLayout: () => void;
  relayout: () => void;
  setShowLabels: (show: boolean) => void;
};

type G6GraphProps = {
  graph: WorkspaceGraphPayload;
};

export const G6Graph = forwardRef<G6GraphRef, G6GraphProps>(function G6Graph({ graph }, ref) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const graphInstanceRef = useRef<Graph | null>(null);
  const [selectedNode, setSelectedNode] = useState<{ title: string; subtitle: string | null; nodeType: string } | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<{ label: string; from: string; to: string } | null>(null);
  const [showLabels, setShowLabels] = useState(true);
  const [isLayoutStopped, setIsLayoutStopped] = useState(false);

  // Resize observer
  useEffect(() => {
    const target = containerRef.current;
    if (!target) return;

    function readSize() {
      const el = containerRef.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      const g = graphInstanceRef.current;
      if (g && g.rendered) {
        g.setSize(Math.max(320, Math.floor(rect.width || 760)), Math.max(340, Math.floor(rect.height || 460)));
      }
    }

    readSize();
    if (typeof ResizeObserver === "undefined") {
      window.addEventListener("resize", readSize);
      return () => window.removeEventListener("resize", readSize);
    }

    const observer = new ResizeObserver(readSize);
    observer.observe(target);
    return () => observer.disconnect();
  }, []);

  // Build / rebuild graph when data changes
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    // Destroy previous instance
    if (graphInstanceRef.current) {
      graphInstanceRef.current.destroy();
      graphInstanceRef.current = null;
    }

    const data = buildG6GraphData(graph);
    const g = new Graph(buildG6Options(container, data));
    graphInstanceRef.current = g;

    // Event listeners
    g.on(NodeEvent.CLICK, (evt: IElementEvent) => {
      if (evt.targetType !== "node") return;
      const nodeData = g.getNodeData(evt.target.id);
      const d = nodeData?.data as Record<string, unknown> | undefined;
      if (d) {
        setSelectedNode({
          title: String(d.title ?? ""),
          subtitle: (d.subtitle as string | null) ?? null,
          nodeType: String(d.nodeType ?? ""),
        });
      }
      setSelectedEdge(null);
    });

    g.on(EdgeEvent.CLICK, (evt: IElementEvent) => {
      if (evt.targetType !== "edge") return;
      const edgeData = g.getEdgeData(evt.target.id);
      const d = edgeData?.data as Record<string, unknown> | undefined;
      if (d) {
        const sourceEdge = d.sourceEdge as Record<string, string> | undefined;
        setSelectedEdge({
          label: String(d.label ?? ""),
          from: sourceEdge?.from_node_id ?? String(edgeData?.source ?? ""),
          to: sourceEdge?.to_node_id ?? String(edgeData?.target ?? ""),
        });
      }
      setSelectedNode(null);
    });

    g.on(CanvasEvent.CLICK, () => {
      setSelectedNode(null);
      setSelectedEdge(null);
    });

    g.render().catch(() => {
      // Graph render errors are non-fatal
    });

    // Auto-fit after initial layout
    const fitTimer = window.setTimeout(() => {
      (g as unknown as Record<string, (opts: unknown) => void>).fitView({ padding: 40, duration: 650 });
    }, 80);

    return () => {
      window.clearTimeout(fitTimer);
      g.destroy();
      graphInstanceRef.current = null;
    };
  }, [graph]);

  // Label toggle effect
  useEffect(() => {
    const g = graphInstanceRef.current;
    if (!g || !g.rendered) return;
    g.setNode({
      style: {
        label: showLabels,
      } as Record<string, unknown>,
    });
    g.draw();
  }, [showLabels]);

  // Imperative handle for toolbar
  useImperativeHandle(ref, () => ({
    fit: () => {
      const g = graphInstanceRef.current;
      if (!g) return;
      (g as unknown as Record<string, (opts: unknown) => void>).fitView({ padding: 40, duration: 650 });
    },
    stopLayout: () => {
      graphInstanceRef.current?.stopLayout();
      setIsLayoutStopped(true);
    },
    relayout: () => {
      const g = graphInstanceRef.current;
      if (!g) return;
      g.layout();
      setIsLayoutStopped(false);
    },
    setShowLabels: (show: boolean) => {
      setShowLabels(show);
    },
  }));

  const handleFit = useCallback(() => {
    const g = graphInstanceRef.current;
    if (!g) return;
    (g as unknown as Record<string, (opts: unknown) => void>).fitView({ padding: 40, duration: 650 });
  }, []);

  const handleToggleLayout = useCallback(() => {
    const g = graphInstanceRef.current;
    if (!g) return;
    if (isLayoutStopped) {
      g.layout();
      setIsLayoutStopped(false);
    } else {
      g.stopLayout();
      setIsLayoutStopped(true);
    }
  }, [isLayoutStopped]);

  const handleToggleLabels = useCallback(() => {
    setShowLabels((s) => !s);
  }, []);

  const gData = buildG6GraphData(graph);

  return (
    <div className="workspace-graph-visualizer" data-testid="workspace-graph-visualizer">
      <div className="workspace-graph-toolbar">
        <div>
          <strong>{graph.seed.title}</strong>
          <span>
            {gData.nodes.length} nodes / {gData.edges.length} visible edges
          </span>
        </div>
        <div className="workspace-graph-controls">
          <button type="button" onClick={handleFit}>
            Fit
          </button>
          <button type="button" onClick={handleToggleLayout}>
            {isLayoutStopped ? "Resume" : "Pause"}
          </button>
          <button type="button" onClick={handleToggleLabels}>
            {showLabels ? "Hide labels" : "Show labels"}
          </button>
        </div>
      </div>

      <div ref={containerRef} className="workspace-graph-canvas-frame" style={{ width: "100%", height: "100%" }} />

      {selectedNode || selectedEdge ? (
        <div className="workspace-graph-inspector">
          {selectedNode ? (
            <>
              <span className="panel-label">Selected Node</span>
              <strong>{selectedNode.title}</strong>
              <p>{selectedNode.subtitle ?? selectedNode.nodeType}</p>
            </>
          ) : selectedEdge ? (
            <>
              <span className="panel-label">Selected Edge</span>
              <strong>{selectedEdge.label}</strong>
              <p>
                {selectedEdge.from} to {selectedEdge.to}
              </p>
            </>
          ) : null}
        </div>
      ) : null}
    </div>
  );
});

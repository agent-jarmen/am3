import type { WorkspaceGraphEdge, WorkspaceGraphNode, WorkspaceGraphPayload } from "../workspace-types";

export type G6VisualizerNodeData = {
  id: string;
  title: string;
  nodeType: string;
  subtitle: string | null;
  color: string;
  val: number;
  isSeed: boolean;
  source: WorkspaceGraphNode;
};

export type G6VisualizerEdgeData = {
  id: string;
  relationType: string;
  label: string;
  sourceEdge: WorkspaceGraphEdge;
};

const NODE_COLORS: Record<string, string> = {
  board: "#c9a227",
  note: "#5eb3a8",
  entity: "#7b6ba8",
  memory_entity: "#5a8fc7",
  artifact: "#9ca3af",
  function: "#e8a87c",
  class: "#85dcb8",
  file: "#cf8bf3",
  chunk: "#f7b731",
  gitcommit: "#778ca3",
  gitfileversion: "#a29bfe",
  technology: "#fd79a8",
  concept: "#55efc4",
  turn: "#74b9ff",
  project: "#ffeaa7",
  finding: "#ff7675",
  business: "#fab1a0",
  report: "#dfe6e9",
  source: "#b2bec3",
  session: "#636e72",
  person: "#d63031",
  codetracerun: "#00b894",
  unknown: "#6b7280",
  default: "#6b7280",
};

/** Max label length before truncation. */
const MAX_LABEL_LEN = 22;

function truncateLabel(label: string, maxLen: number): string {
  if (label.length <= maxLen) return label;
  return label.slice(0, maxLen - 1) + "…";
}

/**
 * Convert backend graph neighborhoods into G6 v5 GraphData shape.
 *
 * G6 v5 separates rendering concerns: `data` holds business data,
 * `style` holds visual properties. We put everything we need for
 * style callbacks into `data` so the node/edge mappers can access it.
 */
export function buildG6GraphData(graph: WorkspaceGraphPayload) {
  const nodes = graph.nodes.map((node) => {
    const normalizedType = node.node_type.toLowerCase();
    const isSeed = graph.seed.seed_id === node.node_id;
    const color = NODE_COLORS[normalizedType] ?? NODE_COLORS.default;
    const val = isSeed ? 14 : normalizedType === "memory_entity" || normalizedType === "entity" ? 6 : 9;
    const radius = Math.max(4, Math.sqrt(val) * 2.8);

    const nodeData: G6VisualizerNodeData = {
      id: node.node_id,
      title: truncateLabel(node.title, MAX_LABEL_LEN),
      nodeType: node.node_type,
      subtitle: node.subtitle ?? null,
      color,
      val,
      isSeed,
      source: node,
    };

    return {
      id: node.node_id,
      data: nodeData as Record<string, unknown>,
      style: {
        size: radius * 2,
        fill: color,
        stroke: isSeed ? "#c9a227" : "rgba(156, 163, 175, 0.35)",
        lineWidth: isSeed ? 1.8 : 1,
        shadowColor: color,
        shadowBlur: 8,
        labelText: truncateLabel(node.title, MAX_LABEL_LEN),
        labelFill: isSeed ? "#e2e4ea" : "rgba(200, 202, 210, 0.85)",
        labelFontSize: 10,
        labelFontWeight: 600,
        labelPlacement: "bottom" as const,
        labelOffsetY: 6,
        labelBackground: true,
        labelBackgroundFill: "rgba(12, 12, 16, 0.7)",
        labelBackgroundRadius: 3,
        labelBackgroundPadding: [2, 4],
      },
    };
  });

  const knownNodeIds = new Set(nodes.map((n) => n.id));
  const edges = graph.edges
    .filter((edge) => knownNodeIds.has(edge.from_node_id) && knownNodeIds.has(edge.to_node_id))
    .map((edge) => {
      const edgeData: G6VisualizerEdgeData = {
        id: edge.edge_id,
        relationType: edge.relation_type,
        label: edge.label || edge.relation_type,
        sourceEdge: edge,
      };

      return {
        id: edge.edge_id,
        source: edge.from_node_id,
        target: edge.to_node_id,
        data: edgeData as Record<string, unknown>,
        style: {
          stroke: "rgba(156, 163, 175, 0.22)",
          lineWidth: 1.4,
          endArrow: true,
          endArrowSize: 4,
          endArrowOffset: 0.56,
          labelText: edge.label || edge.relation_type,
          labelFill: "rgba(156, 163, 175, 0.6)",
          labelFontSize: 9,
        },
      };
    });

  return { nodes, edges };
}

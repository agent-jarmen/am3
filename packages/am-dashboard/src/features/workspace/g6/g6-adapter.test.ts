import { describe, it, expect } from "vitest";
import { buildG6GraphData } from "./g6-adapter";
import type { WorkspaceGraphPayload } from "../workspace-types";

function makeMockGraph(): WorkspaceGraphPayload {
  return {
    status: "ok",
    seed: { seed_id: "seed-1", title: "Test Seed" },
    nodes: [
      { node_id: "seed-1", node_type: "note", title: "Seed Note", subtitle: "seed", metadata: {} },
      { node_id: "n2", node_type: "entity", title: "Entity A", metadata: {} },
      { node_id: "n3", node_type: "board", title: "Board B", metadata: {} },
      { node_id: "n4", node_type: "unknown_type", title: "Unknown", metadata: {} },
    ],
    edges: [
      { edge_id: "e1", from_node_id: "seed-1", to_node_id: "n2", relation_type: "links_to", label: "links", metadata: {} },
      { edge_id: "e2", from_node_id: "n2", to_node_id: "n3", relation_type: "contains", metadata: {} },
      // Dangling edge (n5 does not exist) — should be filtered out
      { edge_id: "e3", from_node_id: "n3", to_node_id: "n5", relation_type: "orphan", metadata: {} },
    ],
  };
}

describe("buildG6GraphData", () => {
  it("maps nodes with correct colors and sizes", () => {
    const graph = makeMockGraph();
    const data = buildG6GraphData(graph);

    expect(data.nodes).toHaveLength(4);

    const seedNode = data.nodes.find((n) => n.id === "seed-1");
    expect(seedNode).toBeDefined();
    expect(seedNode!.data!.color).toBe("#5eb3a8");
    expect(seedNode!.data!.isSeed).toBe(true);
    expect(seedNode!.data!.val).toBe(14);

    const entityNode = data.nodes.find((n) => n.id === "n2");
    expect(entityNode).toBeDefined();
    expect(entityNode!.data!.color).toBe("#7b6ba8");
    expect(entityNode!.data!.val).toBe(6);

    const boardNode = data.nodes.find((n) => n.id === "n3");
    expect(boardNode).toBeDefined();
    expect(boardNode!.data!.color).toBe("#c9a227");

    const unknownNode = data.nodes.find((n) => n.id === "n4");
    expect(unknownNode).toBeDefined();
    expect(unknownNode!.data!.color).toBe("#6b7280");
  });

  it("filters dangling edges", () => {
    const graph = makeMockGraph();
    const data = buildG6GraphData(graph);

    expect(data.edges).toHaveLength(2);
    expect(data.edges.map((e) => e.id)).toContain("e1");
    expect(data.edges.map((e) => e.id)).toContain("e2");
    expect(data.edges.map((e) => e.id)).not.toContain("e3");
  });

  it("maps edge labels", () => {
    const graph = makeMockGraph();
    const data = buildG6GraphData(graph);

    const e1 = data.edges.find((e) => e.id === "e1");
    expect(e1).toBeDefined();
    expect(e1!.data!.label).toBe("links");

    const e2 = data.edges.find((e) => e.id === "e2");
    expect(e2).toBeDefined();
    expect(e2!.data!.label).toBe("contains");
  });
});

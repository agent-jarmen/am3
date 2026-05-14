import type { GraphOptions } from "@antv/g6";
import type { GraphData } from "@antv/g6";

export function buildG6Options(
  container: string | HTMLElement,
  data: GraphData,
): GraphOptions {
  return {
    container,
    data,
    background: "transparent",
    animation: false,
    layout: {
      type: "d3-force",
      nodeStrength: -600,
      linkDistance: 140,
      iterations: 180,
      preventOverlap: false,
    },
    node: {
      type: "circle",
      style: {
        cursor: "pointer",
      },
      state: {
        selected: {
          stroke: "#e2e4ea",
          lineWidth: 2.5,
          shadowBlur: 12,
        },
        hover: {
          stroke: "#ffffff",
          lineWidth: 2,
          shadowBlur: 12,
        },
      },
    },
    edge: {
      type: "line",
      style: {
        stroke: "rgba(156, 163, 175, 0.22)",
        lineWidth: 1.4,
        endArrow: true,
        endArrowSize: 4,
        endArrowOffset: 0.56,
        labelFill: "rgba(156, 163, 175, 0.6)",
        labelFontSize: 9,
        cursor: "pointer",
      },
      state: {
        selected: {
          stroke: "rgba(156, 163, 175, 0.5)",
          lineWidth: 2.8,
          lineDash: [6, 4],
        },
      },
    },
    behaviors: [
      "drag-canvas",
      "zoom-canvas",
      "drag-element",
      "hover-activate",
      {
        type: "click-select",
        trigger: "click",
        degree: 0,
        state: "selected",
        unselectedState: undefined,
        cancelable: true,
        neighborState: undefined,
        onClick: undefined,
      },
    ],
  };
}

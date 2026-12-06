"use client";

import {
  Background,
  Controls,
  type Edge,
  MarkerType,
  type Node,
  ReactFlow,
} from "@xyflow/react";
import { useMemo } from "react";
import type { Graph, GraphNode } from "./api";

export function GraphCanvas({
  graph,
  onNode,
  selected,
}: {
  graph: Graph;
  onNode: (node: GraphNode) => void;
  selected: string | undefined;
}) {
  const { nodes, edges } = useMemo(() => {
    const columns = new Map<string, GraphNode[]>();
    for (const node of graph.nodes) {
      const family = ["class", "function", "method"].includes(node.kind)
        ? "symbol"
        : node.kind;
      const group = columns.get(family) ?? [];
      group.push(node);
      columns.set(family, group);
    }
    const ordered = Array.from(columns.values()).flat();
    const rowCapacity = Math.max(
      4,
      Math.min(8, Math.ceil(Math.sqrt(ordered.length * 1.7))),
    );
    const nodes: Node[] = ordered.map((node, index) => ({
      id: node.id,
      data: {
        label: <span title={node.label}>{node.label.split("/").at(-1)}</span>,
      },
      position: {
        x: (index % rowCapacity) * 200,
        y: Math.floor(index / rowCapacity) * 84,
      },
      className: "explorer-node",
      selected: node.id === selected,
      ariaLabel: `${node.kind} ${node.label}`,
    }));
    const edges: Edge[] = graph.edges.map((edge) => ({
      id: edge.id,
      source: edge.source,
      target: edge.target,
      markerEnd: { type: MarkerType.ArrowClosed, color: "#838d86" },
      style: {
        stroke: ["unresolved", "unmatched"].includes(edge.provenance)
          ? "#b8935a"
          : "#838d86",
        strokeDasharray:
          edge.provenance === "inferred"
            ? "5 4"
            : ["unresolved", "unmatched"].includes(edge.provenance)
              ? "2 4"
              : undefined,
      },
    }));
    return { nodes, edges };
  }, [graph, selected]);

  return (
    <ReactFlow
      nodes={nodes}
      edges={edges}
      onNodeClick={(_, node) => {
        const item = graph.nodes.find((entry) => entry.id === node.id);
        if (item) onNode(item);
      }}
      fitView
      minZoom={0.15}
      fitViewOptions={{ maxZoom: 1, padding: 0.15 }}
      className="dark fg-graph"
      nodesDraggable={false}
      nodesConnectable={false}
    >
      <Background gap={20} size={1} />
      <Controls showInteractive={false} />
    </ReactFlow>
  );
}

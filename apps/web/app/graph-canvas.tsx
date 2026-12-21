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
    // Topological layered layout by node family and dependency rank.
    const kindOrder: Record<string, number> = {
      framework: 0,
      module: 1,
      file: 2,
      class: 3,
      function: 4,
      method: 4,
      external: 5,
      reference: 5,
    };
    const inDegree = new Map<string, number>();
    const outMap = new Map<string, string[]>();
    for (const node of graph.nodes) {
      inDegree.set(node.id, 0);
      outMap.set(node.id, []);
    }
    for (const edge of graph.edges) {
      if (inDegree.has(edge.target) && outMap.has(edge.source)) {
        inDegree.set(edge.target, (inDegree.get(edge.target) ?? 0) + 1);
        outMap.get(edge.source)!.push(edge.target);
      }
    }
    const rank = new Map<string, number>();
    for (const node of graph.nodes) {
      const baseRank = kindOrder[node.kind] ?? 2;
      const degBoost = (inDegree.get(node.id) ?? 0) === 0 ? 0 : 1;
      rank.set(node.id, baseRank + (node.kind === "file" ? degBoost : 0));
    }
    const buckets = new Map<number, GraphNode[]>();
    for (const node of graph.nodes) {
      const r = rank.get(node.id) ?? 2;
      const list = buckets.get(r) ?? [];
      list.push(node);
      buckets.set(r, list);
    }
    const sortedRanks = Array.from(buckets.keys()).sort((a, b) => a - b);
    const nodes: Node[] = [];
    let currentY = 0;
    for (const r of sortedRanks) {
      const group = buckets
        .get(r)!
        .sort((a, b) => a.label.localeCompare(b.label));
      const perRow = Math.max(
        4,
        Math.min(7, Math.ceil(Math.sqrt(group.length * 1.8))),
      );
      group.forEach((node, idx) => {
        const col = idx % perRow;
        const row = Math.floor(idx / perRow);
        const shortLabel = node.label.split("/").at(-1) ?? node.label;
        nodes.push({
          id: node.id,
          data: {
            label: (
              <div title={`${node.kind}: ${node.label}`} className="text-left">
                <div
                  style={{
                    fontSize: "9px",
                    opacity: 0.7,
                    textTransform: "uppercase",
                  }}
                >
                  {node.kind}
                </div>
                <div>{shortLabel}</div>
              </div>
            ),
          },
          position: {
            x: col * 220,
            y: currentY + row * 86,
          },
          className: `explorer-node explorer-node--${node.kind}`,
          selected: node.id === selected,
          ariaLabel: `${node.kind} ${node.label}`,
        });
      });
      const rowsUsed = Math.ceil(group.length / perRow);
      currentY += rowsUsed * 86 + 44;
    }

    const showLabels = graph.edges.length <= 60;
    const edges: Edge[] = graph.edges.map((edge) => ({
      id: edge.id,
      source: edge.source,
      target: edge.target,
      label: showLabels ? edge.kind : undefined,
      labelStyle: { fontSize: 10, fill: "var(--ink)" },
      markerEnd: { type: MarkerType.ArrowClosed, color: "#9979dc" },
      style: {
        stroke: ["unresolved", "unmatched"].includes(edge.provenance)
          ? "#d3934c"
          : "var(--violet)",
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
      className="fg-graph"
      nodesDraggable={true}
      nodesConnectable={false}
    >
      <Background gap={20} size={1} />
      <Controls showInteractive={false} />
    </ReactFlow>
  );
}

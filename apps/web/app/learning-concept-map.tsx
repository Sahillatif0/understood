"use client";

import { useQuery } from "@tanstack/react-query";
import type { KeyboardEvent } from "react";
import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";
import { api } from "./api";
import type { LessonFocus } from "./contextual-lesson";
import "./learning-concept-map.css";

export type KnowledgeNode = {
  id: string;
  name: string;
  description: string;
  category: string;
  detected: boolean;
  mastery: string;
  attempts: number;
  due_at: string | null;
};

export type KnowledgeEdge = {
  concept_id: string;
  prerequisite_id: string;
};

export type RelatedConcepts = {
  source: string;
  target: string;
};

export type KnowledgeMapResponse = {
  nodes: KnowledgeNode[];
  edges: KnowledgeEdge[];
  related: RelatedConcepts[];
};

export type ConceptMapFilter = "all" | "detected" | "unavailable" | "review";

export type ConceptMapNodeModel = KnowledgeNode & {
  available: boolean;
  masteryLabel: string;
  layer: number;
  prerequisites: string[];
  dependents: string[];
  related: string[];
};

export type ConceptMapLayer = {
  index: number;
  nodes: ConceptMapNodeModel[];
};

export type ConceptMapModel = {
  nodes: ConceptMapNodeModel[];
  byId: Map<string, ConceptMapNodeModel>;
  layers: ConceptMapLayer[];
  prerequisiteEdges: KnowledgeEdge[];
  relatedEdges: RelatedConcepts[];
  counts: {
    total: number;
    detected: number;
    unavailable: number;
    review: number;
    prerequisiteEdges: number;
    relatedEdges: number;
  };
};

export type LearningConceptMapProps = {
  base: string;
  choose: (focus: LessonFocus) => void;
  title?: string;
  selectedId?: string | null;
  indexedConceptIds?: Iterable<string>;
};

type SvgConnector = {
  key: string;
  kind: "prerequisite" | "related";
  sourceId: string;
  targetId: string;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
};

const MASTERY_LABELS: Record<string, string> = {
  unassessed: "Not practiced yet",
  learning: "Learning",
  practicing: "Practicing",
  demonstrated: "Demonstrated in an exercise",
  retention_review_due: "Review due",
};

export function formatMasteryLabel(mastery: string): string {
  return MASTERY_LABELS[mastery] ?? mastery.replaceAll("_", " ");
}

export function formatDueDate(dueAt: string | null): string | null {
  if (!dueAt) return null;
  const parsed = new Date(dueAt);
  if (Number.isNaN(parsed.getTime())) return null;
  return parsed.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

export function isConceptAvailable(
  node: Pick<KnowledgeNode, "id" | "detected">,
  indexedConceptIds?: ReadonlySet<string>,
): boolean {
  if (!node.detected) return false;
  if (!indexedConceptIds) return true;
  return indexedConceptIds.has(node.id);
}

function uniqueSorted(values: Iterable<string>): string[] {
  return Array.from(new Set(values)).sort((a, b) => a.localeCompare(b));
}

export function buildConceptMapModel(
  data: KnowledgeMapResponse,
  indexedConceptIds?: Iterable<string>,
): ConceptMapModel {
  const indexedSet = indexedConceptIds ? new Set(indexedConceptIds) : undefined;
  const rawNodes = [...data.nodes].sort(
    (a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id),
  );
  const validIds = new Set(rawNodes.map((node) => node.id));

  const seenPrereq = new Set<string>();
  const prerequisiteEdges: KnowledgeEdge[] = [];
  const prerequisitesByNode = new Map<string, string[]>();
  const dependentsByNode = new Map<string, string[]>();

  for (const edge of data.edges) {
    if (
      !validIds.has(edge.concept_id) ||
      !validIds.has(edge.prerequisite_id) ||
      edge.concept_id === edge.prerequisite_id
    ) {
      continue;
    }
    const key = `${edge.prerequisite_id}->${edge.concept_id}`;
    if (seenPrereq.has(key)) continue;
    seenPrereq.add(key);
    prerequisiteEdges.push({
      concept_id: edge.concept_id,
      prerequisite_id: edge.prerequisite_id,
    });
    prerequisitesByNode.set(edge.concept_id, [
      ...(prerequisitesByNode.get(edge.concept_id) ?? []),
      edge.prerequisite_id,
    ]);
    dependentsByNode.set(edge.prerequisite_id, [
      ...(dependentsByNode.get(edge.prerequisite_id) ?? []),
      edge.concept_id,
    ]);
  }

  // Deduplicate undirected related edges and never duplicate a prerequisite edge.
  const seenRelated = new Set<string>();
  const relatedEdges: RelatedConcepts[] = [];
  const relatedByNode = new Map<string, string[]>();

  for (const rel of data.related) {
    if (
      !validIds.has(rel.source) ||
      !validIds.has(rel.target) ||
      rel.source === rel.target
    ) {
      continue;
    }
    const [source, target] =
      rel.source.localeCompare(rel.target) <= 0
        ? [rel.source, rel.target]
        : [rel.target, rel.source];
    if (
      seenPrereq.has(`${source}->${target}`) ||
      seenPrereq.has(`${target}->${source}`)
    ) {
      continue;
    }
    const key = `${source}--${target}`;
    if (seenRelated.has(key)) continue;
    seenRelated.add(key);
    relatedEdges.push({ source, target });
    relatedByNode.set(source, [...(relatedByNode.get(source) ?? []), target]);
    relatedByNode.set(target, [...(relatedByNode.get(target) ?? []), source]);
  }

  // Cycle-safe topological depth: layer = 0 for roots, max(parent layer) + 1 otherwise.
  const depthMemo = new Map<string, number>();
  const visiting = new Set<string>();
  const computeLayer = (id: string): number => {
    const cached = depthMemo.get(id);
    if (cached !== undefined) return cached;
    if (visiting.has(id)) return 0;
    visiting.add(id);
    const parents = prerequisitesByNode.get(id) ?? [];
    let layer = 0;
    for (const parent of parents) {
      layer = Math.max(layer, computeLayer(parent) + 1);
    }
    visiting.delete(id);
    depthMemo.set(id, layer);
    return layer;
  };

  const nodes: ConceptMapNodeModel[] = rawNodes.map((node) => ({
    ...node,
    available: isConceptAvailable(node, indexedSet),
    masteryLabel: formatMasteryLabel(node.mastery),
    layer: computeLayer(node.id),
    prerequisites: uniqueSorted(prerequisitesByNode.get(node.id) ?? []),
    dependents: uniqueSorted(dependentsByNode.get(node.id) ?? []),
    related: uniqueSorted(relatedByNode.get(node.id) ?? []),
  }));

  const byId = new Map(nodes.map((node) => [node.id, node]));
  const layerBuckets = new Map<number, ConceptMapNodeModel[]>();
  for (const node of nodes) {
    const bucket = layerBuckets.get(node.layer) ?? [];
    bucket.push(node);
    layerBuckets.set(node.layer, bucket);
  }

  const layers: ConceptMapLayer[] = Array.from(layerBuckets.entries())
    .sort(([a], [b]) => a - b)
    .map(([index, bucket]) => ({ index, nodes: bucket }));

  const detected = nodes.filter((node) => node.available).length;
  const review = nodes.filter(
    (node) => node.mastery === "retention_review_due",
  ).length;

  return {
    nodes,
    byId,
    layers,
    prerequisiteEdges,
    relatedEdges,
    counts: {
      total: nodes.length,
      detected,
      unavailable: nodes.length - detected,
      review,
      prerequisiteEdges: prerequisiteEdges.length,
      relatedEdges: relatedEdges.length,
    },
  };
}

export function matchesConceptFilter(
  node: ConceptMapNodeModel,
  filter: ConceptMapFilter,
): boolean {
  if (filter === "all") return true;
  if (filter === "detected") return node.available;
  if (filter === "unavailable") return !node.available;
  return node.mastery === "retention_review_due";
}

function getMasteryBadgeClass(mastery: string): string {
  if (mastery === "demonstrated") return "is-demonstrated";
  if (mastery === "retention_review_due") return "is-review";
  return "";
}

export function LearningConceptMap({
  base,
  choose,
  title = "Concept knowledge map",
  selectedId: controlledSelectedId,
  indexedConceptIds,
}: LearningConceptMapProps) {
  const headingId = useId();
  const inspectorId = useId();
  const arrowId = useId();
  const canvasRef = useRef<HTMLElement | null>(null);
  const nodeRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  const [filter, setFilter] = useState<ConceptMapFilter>("all");
  const [selectedId, setSelectedId] = useState<string | null>(
    controlledSelectedId ?? null,
  );
  const [svgSize, setSvgSize] = useState({ width: 0, height: 0 });
  const [connectors, setConnectors] = useState<SvgConnector[]>([]);

  useEffect(() => {
    if (controlledSelectedId !== undefined) {
      setSelectedId(controlledSelectedId);
    }
  }, [controlledSelectedId]);

  const query = useQuery({
    queryKey: [base, "knowledge-map"],
    queryFn: () => api<KnowledgeMapResponse>(`${base}/knowledge-map`),
  });

  const model = useMemo(() => {
    if (!query.data) return null;
    return buildConceptMapModel(query.data, indexedConceptIds);
  }, [indexedConceptIds, query.data]);

  const visibleLayers = useMemo(() => {
    if (!model) return [];
    return model.layers
      .map((layer) => ({
        ...layer,
        nodes: layer.nodes.filter((node) => matchesConceptFilter(node, filter)),
      }))
      .filter((layer) => layer.nodes.length > 0);
  }, [filter, model]);

  const orderedVisibleIds = useMemo(
    () => visibleLayers.flatMap((layer) => layer.nodes.map((node) => node.id)),
    [visibleLayers],
  );

  const activeSelectedId = useMemo(() => {
    if (!model) return null;
    if (selectedId === null) return null;
    if (model.byId.has(selectedId)) return selectedId;
    return model.nodes[0]?.id ?? null;
  }, [model, selectedId]);

  const selectedNode = useMemo(
    () =>
      activeSelectedId && model
        ? (model.byId.get(activeSelectedId) ?? null)
        : null,
    [activeSelectedId, model],
  );

  const connectedIds = useMemo(() => {
    const ids = new Set<string>();
    if (!selectedNode) return ids;
    ids.add(selectedNode.id);
    for (const id of selectedNode.prerequisites) ids.add(id);
    for (const id of selectedNode.dependents) ids.add(id);
    for (const id of selectedNode.related) ids.add(id);
    return ids;
  }, [selectedNode]);

  const measureConnectors = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas || !model) {
      setConnectors([]);
      return;
    }
    const canvasRect = canvas.getBoundingClientRect();
    const visibleSet = new Set(orderedVisibleIds);
    const next: SvgConnector[] = [];

    const anchorFor = (id: string, side: "left" | "right" | "center") => {
      const el = nodeRefs.current[id];
      if (!el) return null;
      const rect = el.getBoundingClientRect();
      const x =
        side === "left"
          ? rect.left - canvasRect.left + canvas.scrollLeft
          : side === "right"
            ? rect.right - canvasRect.left + canvas.scrollLeft
            : rect.left - canvasRect.left + canvas.scrollLeft + rect.width / 2;
      const y = rect.top - canvasRect.top + canvas.scrollTop + rect.height / 2;
      return { x, y };
    };

    for (const edge of model.prerequisiteEdges) {
      if (
        !visibleSet.has(edge.prerequisite_id) ||
        !visibleSet.has(edge.concept_id)
      ) {
        continue;
      }
      const from = anchorFor(edge.prerequisite_id, "right");
      const to = anchorFor(edge.concept_id, "left");
      if (!from || !to) continue;
      next.push({
        key: `p:${edge.prerequisite_id}->${edge.concept_id}`,
        kind: "prerequisite",
        sourceId: edge.prerequisite_id,
        targetId: edge.concept_id,
        x1: from.x,
        y1: from.y,
        x2: to.x,
        y2: to.y,
      });
    }

    for (const rel of model.relatedEdges) {
      if (!visibleSet.has(rel.source) || !visibleSet.has(rel.target)) {
        continue;
      }
      const from = anchorFor(rel.source, "center");
      const to = anchorFor(rel.target, "center");
      if (!from || !to) continue;
      next.push({
        key: `r:${rel.source}--${rel.target}`,
        kind: "related",
        sourceId: rel.source,
        targetId: rel.target,
        x1: from.x,
        y1: from.y,
        x2: to.x,
        y2: to.y,
      });
    }

    setSvgSize({
      width: Math.max(canvas.scrollWidth, canvas.clientWidth),
      height: Math.max(canvas.scrollHeight, canvas.clientHeight),
    });
    setConnectors(next);
  }, [model, orderedVisibleIds]);

  useEffect(() => {
    measureConnectors();
    const canvas = canvasRef.current;
    if (!canvas || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => measureConnectors());
    observer.observe(canvas);
    window.addEventListener("resize", measureConnectors);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", measureConnectors);
    };
  }, [measureConnectors]);

  const handleNodeKeyDown = (
    event: KeyboardEvent<HTMLButtonElement>,
    nodeId: string,
  ) => {
    if (event.key === "Escape") {
      event.preventDefault();
      setSelectedId(null);
      return;
    }
    const index = orderedVisibleIds.indexOf(nodeId);
    if (index === -1) return;

    let nextIndex = -1;
    if (event.key === "ArrowRight" || event.key === "ArrowDown") {
      nextIndex = (index + 1) % orderedVisibleIds.length;
    } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
      nextIndex =
        (index - 1 + orderedVisibleIds.length) % orderedVisibleIds.length;
    } else if (event.key === "Home") {
      nextIndex = 0;
    } else if (event.key === "End") {
      nextIndex = orderedVisibleIds.length - 1;
    }

    if (nextIndex !== -1) {
      event.preventDefault();
      const targetId = orderedVisibleIds[nextIndex];
      nodeRefs.current[targetId]?.focus();
      setSelectedId(targetId);
    }
  };

  const selectAndFocus = (nodeId: string) => {
    setSelectedId(nodeId);
    if (!orderedVisibleIds.includes(nodeId)) {
      setFilter("all");
    }
    requestAnimationFrame(() => {
      nodeRefs.current[nodeId]?.focus();
    });
  };

  if (query.isPending) {
    return (
      <section className="learn-cmap" aria-labelledby={headingId}>
        <div className="learn-cmap-header">
          <h3 id={headingId}>{title}</h3>
        </div>
        <p className="learn-cmap-status" role="status">
          Loading concept knowledge map…
        </p>
      </section>
    );
  }

  if (query.error) {
    return (
      <section className="learn-cmap" aria-labelledby={headingId}>
        <div className="learn-cmap-header">
          <h3 id={headingId}>{title}</h3>
        </div>
        <p className="learn-cmap-error" role="alert">
          Could not load the concept knowledge map. {query.error.message}
        </p>
      </section>
    );
  }

  if (!model || model.nodes.length === 0) {
    return (
      <section className="learn-cmap" aria-labelledby={headingId}>
        <div className="learn-cmap-header">
          <h3 id={headingId}>{title}</h3>
        </div>
        <p className="learn-cmap-status">
          No concepts are indexed for this snapshot yet.
        </p>
      </section>
    );
  }

  const filters: { id: ConceptMapFilter; label: string; count: number }[] = [
    { id: "all", label: "All concepts", count: model.counts.total },
    { id: "detected", label: "Detected", count: model.counts.detected },
    {
      id: "unavailable",
      label: "Unavailable prerequisite",
      count: model.counts.unavailable,
    },
    { id: "review", label: "Review due", count: model.counts.review },
  ];

  const rovingTabId =
    activeSelectedId && orderedVisibleIds.includes(activeSelectedId)
      ? activeSelectedId
      : orderedVisibleIds[0];

  const dueDate = selectedNode ? formatDueDate(selectedNode.due_at) : null;

  return (
    <section className="learn-cmap" aria-labelledby={headingId}>
      <div className="learn-cmap-header">
        <div>
          <h3 id={headingId}>{title}</h3>
          <p className="learn-cmap-subtitle">
            Explore indexed concepts, their prerequisites, and concepts that
            appear together in this snapshot. Use arrow keys to move across
            nodes, Enter to select, and Escape to clear selection.
          </p>
        </div>
      </div>

      <div className="learn-cmap-meta">
        <fieldset className="learn-cmap-filters" aria-label="Filter concepts">
          {filters.map((item) => (
            <button
              key={item.id}
              type="button"
              className="learn-cmap-filter-btn"
              aria-pressed={filter === item.id}
              onClick={() => setFilter(item.id)}
            >
              <span>{item.label}</span>
              <span className="learn-cmap-filter-count">{item.count}</span>
            </button>
          ))}
        </fieldset>

        <ul className="learn-cmap-legend" aria-label="Map legend">
          <li>
            <span className="learn-cmap-node-swatch" aria-hidden="true" />
            <span>Detected in snapshot</span>
          </li>
          <li>
            <span
              className="learn-cmap-node-swatch is-unavailable"
              aria-hidden="true"
            />
            <span>Unavailable prerequisite</span>
          </li>
          <li>
            <span className="learn-cmap-swatch" aria-hidden="true" />
            <span>Prerequisite</span>
          </li>
          <li>
            <span className="learn-cmap-swatch is-related" aria-hidden="true" />
            <span>Inferred co-occurrence</span>
          </li>
        </ul>
      </div>

      <p className="learn-cmap-disclaimer">
        Edges show declared prerequisites and inferred static co-occurrence
        only. Co-occurrence does not imply runtime execution order or causal
        dependency.
      </p>

      <div className="learn-cmap-layout">
        <section
          ref={canvasRef}
          className="learn-cmap-canvas"
          aria-label="Concept prerequisite layers"
        >
          {visibleLayers.length === 0 ? (
            <p className="learn-cmap-status" role="status">
              No concepts match this filter.
            </p>
          ) : (
            <>
              <svg
                className="learn-cmap-svg"
                width={svgSize.width}
                height={svgSize.height}
                aria-hidden="true"
              >
                <defs>
                  <marker
                    id={arrowId}
                    markerWidth="8"
                    markerHeight="8"
                    refX="7"
                    refY="4"
                    orient="auto"
                  >
                    <path d="M0,1 L7,4 L0,7 Z" fill="var(--cmap-accent)" />
                  </marker>
                </defs>
                {connectors.map((connector) => {
                  const isActive =
                    selectedNode !== null &&
                    (connector.sourceId === selectedNode.id ||
                      connector.targetId === selectedNode.id);
                  const isDimmed = selectedNode !== null && !isActive;
                  const className = [
                    "learn-cmap-edge-line",
                    connector.kind === "related" ? "is-related" : "",
                    isActive ? "is-active" : "",
                    isDimmed ? "is-dimmed" : "",
                  ]
                    .filter(Boolean)
                    .join(" ");
                  const midX = (connector.x1 + connector.x2) / 2;
                  const path =
                    connector.kind === "prerequisite"
                      ? `M ${connector.x1} ${connector.y1} C ${midX} ${connector.y1}, ${midX} ${connector.y2}, ${connector.x2} ${connector.y2}`
                      : `M ${connector.x1} ${connector.y1} L ${connector.x2} ${connector.y2}`;
                  return (
                    <path
                      key={connector.key}
                      d={path}
                      className={className}
                      markerEnd={
                        connector.kind === "prerequisite"
                          ? `url(#${arrowId})`
                          : undefined
                      }
                    />
                  );
                })}
              </svg>

              <div className="learn-cmap-layers">
                {visibleLayers.map((layer) => (
                  <div key={layer.index} className="learn-cmap-layer">
                    <p className="learn-cmap-layer-label">
                      {layer.index === 0
                        ? "Foundations"
                        : `Level ${layer.index + 1}`}
                    </p>
                    <ul className="learn-cmap-layer-list">
                      {layer.nodes.map((node) => {
                        const isSelected = selectedNode?.id === node.id;
                        const isConnected =
                          selectedNode !== null &&
                          !isSelected &&
                          connectedIds.has(node.id);
                        const isDimmed =
                          selectedNode !== null &&
                          !isSelected &&
                          !connectedIds.has(node.id);
                        const classes = [
                          "learn-cmap-node",
                          node.available ? "" : "is-unavailable",
                          isSelected ? "is-selected" : "",
                          isConnected ? "is-connected" : "",
                          isDimmed ? "is-dimmed" : "",
                        ]
                          .filter(Boolean)
                          .join(" ");

                        return (
                          <li key={node.id}>
                            <button
                              ref={(el) => {
                                nodeRefs.current[node.id] = el;
                              }}
                              type="button"
                              className={classes}
                              tabIndex={node.id === rovingTabId ? 0 : -1}
                              aria-pressed={isSelected}
                              aria-controls={inspectorId}
                              onClick={() => setSelectedId(node.id)}
                              onKeyDown={(event) =>
                                handleNodeKeyDown(event, node.id)
                              }
                            >
                              <span className="learn-cmap-node-title">
                                {node.name}
                              </span>
                              <span className="learn-cmap-badges">
                                <span
                                  className={`learn-cmap-badge ${node.available ? "is-detected" : "is-unavailable"}`}
                                >
                                  {node.available
                                    ? "Detected"
                                    : "Unavailable prerequisite"}
                                </span>
                                <span
                                  className={`learn-cmap-badge ${getMasteryBadgeClass(node.mastery)}`}
                                >
                                  {node.masteryLabel}
                                </span>
                              </span>
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                ))}
              </div>
            </>
          )}
        </section>

        <aside
          id={inspectorId}
          className="learn-cmap-inspector"
          aria-live="polite"
          aria-label="Selected concept details"
        >
          {!selectedNode ? (
            <p className="learn-cmap-status">
              Select a concept to inspect its status, progress, prerequisites,
              and inferred co-occurrences.
            </p>
          ) : (
            <>
              <div className="learn-cmap-inspector-head">
                <div className="learn-cmap-badges">
                  <span
                    className={`learn-cmap-badge ${selectedNode.available ? "is-detected" : "is-unavailable"}`}
                  >
                    {selectedNode.available
                      ? "Detected in snapshot"
                      : "Unavailable prerequisite"}
                  </span>
                  <span
                    className={`learn-cmap-badge ${getMasteryBadgeClass(selectedNode.mastery)}`}
                  >
                    {selectedNode.masteryLabel}
                  </span>
                </div>
                <h4>{selectedNode.name}</h4>
                <p className="learn-cmap-inspector-desc">
                  {selectedNode.description}
                </p>
              </div>

              <dl className="learn-cmap-facts">
                <div>
                  <dt>Category</dt>
                  <dd>{selectedNode.category.replaceAll("_", " ")}</dd>
                </div>
                <div>
                  <dt>Progress</dt>
                  <dd>{selectedNode.masteryLabel}</dd>
                </div>
                {selectedNode.attempts > 0 && (
                  <div>
                    <dt>Attempts</dt>
                    <dd>{selectedNode.attempts}</dd>
                  </div>
                )}
                {dueDate && (
                  <div>
                    <dt>Review due</dt>
                    <dd>{dueDate}</dd>
                  </div>
                )}
              </dl>

              {selectedNode.available ? (
                <button
                  type="button"
                  className="learn-cmap-action-btn"
                  onClick={() => choose({ id: selectedNode.id })}
                >
                  Open lesson
                </button>
              ) : (
                <p className="learn-cmap-unavailable-note">
                  This prerequisite is referenced by a concept in this snapshot,
                  but no indexed evidence for it was detected here. A
                  snapshot-grounded lesson is unavailable.
                </p>
              )}

              {selectedNode.prerequisites.length > 0 && (
                <div className="learn-cmap-group">
                  <h5>Prerequisites</h5>
                  <ul className="learn-cmap-rel-list">
                    {selectedNode.prerequisites.map((id) => {
                      const target = model.byId.get(id);
                      if (!target) return null;
                      return (
                        <li key={id}>
                          <button
                            type="button"
                            className="learn-cmap-rel-btn"
                            onClick={() => selectAndFocus(id)}
                          >
                            <span>{target.name}</span>
                            <span className="learn-cmap-rel-tag">
                              {target.available ? "Detected" : "Unavailable"}
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              )}

              {selectedNode.dependents.length > 0 && (
                <div className="learn-cmap-group">
                  <h5>Used as prerequisite by</h5>
                  <ul className="learn-cmap-rel-list">
                    {selectedNode.dependents.map((id) => {
                      const target = model.byId.get(id);
                      if (!target) return null;
                      return (
                        <li key={id}>
                          <button
                            type="button"
                            className="learn-cmap-rel-btn"
                            onClick={() => selectAndFocus(id)}
                          >
                            <span>{target.name}</span>
                            <span className="learn-cmap-rel-tag">
                              {target.masteryLabel}
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              )}

              {selectedNode.related.length > 0 && (
                <div className="learn-cmap-group">
                  <h5>Inferred co-occurrence</h5>
                  <p className="learn-cmap-group-note">
                    Found in the same file or symbol as this concept. This does
                    not imply execution order.
                  </p>
                  <ul className="learn-cmap-rel-list">
                    {selectedNode.related.map((id) => {
                      const target = model.byId.get(id);
                      if (!target) return null;
                      return (
                        <li key={id}>
                          <button
                            type="button"
                            className="learn-cmap-rel-btn"
                            onClick={() => selectAndFocus(id)}
                          >
                            <span>{target.name}</span>
                            <span className="learn-cmap-rel-tag">
                              Co-occurs
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              )}
            </>
          )}
        </aside>
      </div>
    </section>
  );
}

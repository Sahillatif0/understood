"use client";

import type { KeyboardEvent } from "react";
import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";
import "./learning-architecture.css";

export type RelationshipStatus =
  | "resolved"
  | "inferred"
  | "unmatched"
  | "unresolved";

export type ArchitectureComponent = {
  id: string;
  responsibility: string;
  member_files: string[];
  symbol_ids?: string[];
  evidence_ids?: string[];
  relationship_ids?: string[];
  provenance?: string;
};

export type ArchitectureRelationship = {
  id: string;
  kind: string;
  source_id: string;
  target_id: string | null;
  source_component_id?: string | null;
  target_component_id?: string | null;
  status: RelationshipStatus;
  evidence_ids?: string[];
  provenance?: string;
  detail: string;
};

export type ArchitectureFact = {
  id: string;
  path: string;
  kind?: string | null;
  label?: string | null;
};

export type ArchitectureEvidence = {
  id: string;
  path: string;
  start_line: number;
  end_line?: number;
  symbol_name?: string | null;
};

export type ProjectArchitecture = {
  provenance?: string;
  validation_status?: string;
  components: ArchitectureComponent[];
  relationships?: ArchitectureRelationship[];
  limitations?: string[];
};

export type LearningArchitectureProps = {
  architecture: ProjectArchitecture;
  facts?: ArchitectureFact[];
  evidence?: ArchitectureEvidence[];
  open: (path: string, line: number) => void;
  ask?: (question: string, source?: { path: string; line: number }) => void;
  title?: string;
  initialSelectedId?: string | null;
};

type StatusFilter = "all" | "resolved" | "inferred" | "attention";
type DrawableStatus = "resolved" | "inferred";

type ResolvedRelationship = {
  rel: ArchitectureRelationship;
  sourceComponentId: string | null;
  targetComponentId: string | null;
  isDrawable: boolean;
  isAmbiguousOrExternal: boolean;
};

type ComponentLink = {
  key: string;
  sourceId: string;
  targetId: string;
  relationships: ArchitectureRelationship[];
  status: DrawableStatus;
};

type NeighborEntry = {
  component: ArchitectureComponent;
  direction: "outgoing" | "incoming" | "both";
  status: DrawableStatus;
  count: number;
};

type SvgEdge = {
  key: string;
  d: string;
  status: DrawableStatus;
  highlighted: boolean;
  dimmed: boolean;
};

const FILE_PREVIEW_LIMIT = 8;

const STATUS_LABELS: Record<RelationshipStatus, string> = {
  resolved: "Resolved",
  inferred: "Inferred",
  unmatched: "Unmatched",
  unresolved: "Unresolved",
};

const STATUS_NOTES: Record<RelationshipStatus, string> = {
  resolved:
    "Static analysis matched this reference; runtime execution is not verified.",
  inferred:
    "Inferred from indexed evidence; verify the actual control flow in source.",
  unmatched: "No matching target was found in the indexed snapshot.",
  unresolved: "Target could not be statically resolved from indexed source.",
};

const DIRECTION_ARROWS: Record<NeighborEntry["direction"], string> = {
  outgoing: "→",
  incoming: "←",
  both: "↔",
};

const DIRECTION_LABELS: Record<NeighborEntry["direction"], string> = {
  outgoing: "Outgoing link to",
  incoming: "Incoming link from",
  both: "Bidirectional links with",
};

function formatProvenance(provenance?: string): string {
  if (!provenance) return "Indexed source";
  switch (provenance) {
    case "source_grouping":
      return "Grouped from indexed source";
    case "source_derived":
      return "Derived from indexed source";
    case "static":
      return "Static analysis";
    case "unresolved":
      return "Unresolved reference";
    default:
      return provenance.replaceAll("_", " ");
  }
}

function formatKind(kind: string): string {
  return kind.replaceAll("_", " ");
}

function isAttentionStatus(status: RelationshipStatus): boolean {
  return status === "unmatched" || status === "unresolved";
}

function matchesFilter(
  status: RelationshipStatus,
  filter: StatusFilter,
): boolean {
  if (filter === "all") return true;
  if (filter === "resolved") return status === "resolved";
  if (filter === "inferred") return status === "inferred";
  return isAttentionStatus(status);
}

function getFileBasename(path: string): string {
  const parts = path.split("/");
  return parts[parts.length - 1] || path;
}

export function LearningArchitecture({
  architecture,
  facts = [],
  evidence = [],
  open,
  ask,
  title = "Project architecture",
  initialSelectedId = null,
}: LearningArchitectureProps) {
  const headingId = useId();
  const legendId = useId();
  const inspectorId = useId();
  const resolvedMarkerId = useId();
  const inferredMarkerId = useId();
  const mapRef = useRef<HTMLDivElement | null>(null);
  const nodeRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  const components = architecture.components ?? [];
  const relationships = architecture.relationships ?? [];
  const limitations = architecture.limitations ?? [];

  const [selectedId, setSelectedId] = useState<string | null>(() => {
    if (
      initialSelectedId &&
      components.some((item) => item.id === initialSelectedId)
    ) {
      return initialSelectedId;
    }
    return components[0]?.id ?? null;
  });
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [showAllFiles, setShowAllFiles] = useState(false);
  const [svgSize, setSvgSize] = useState({ width: 0, height: 0 });
  const [svgEdges, setSvgEdges] = useState<SvgEdge[]>([]);

  // Preserve explicit null (e.g., after pressing Escape), while recovering if a
  // previously selected component disappeared after a snapshot change.
  const activeSelectedId = useMemo(() => {
    if (selectedId === null) return null;
    if (components.some((item) => item.id === selectedId)) {
      return selectedId;
    }
    return components[0]?.id ?? null;
  }, [components, selectedId]);

  const componentById = useMemo(() => {
    const map = new Map<string, ArchitectureComponent>();
    for (const comp of components) {
      map.set(comp.id, comp);
    }
    return map;
  }, [components]);

  const evidenceById = useMemo(() => {
    const map = new Map<string, ArchitectureEvidence>();
    for (const item of evidence) {
      map.set(item.id, item);
    }
    return map;
  }, [evidence]);

  const factPathById = useMemo(() => {
    const map = new Map<string, string>();
    for (const fact of facts) {
      map.set(fact.id, fact.path);
    }
    return map;
  }, [facts]);

  // Resolve each relationship's endpoints strictly to unique owning components.
  // Overlapping file memberships or missing targets stay null and are never
  // drawn as cross-component edges.
  const resolvedRelationships = useMemo<ResolvedRelationship[]>(() => {
    const uniqueOwner = (factId: string | null): string | null => {
      if (!factId) return null;
      const path = factPathById.get(factId);
      if (!path) return null;
      const owners = components.filter((c) => c.member_files.includes(path));
      return owners.length === 1 ? owners[0].id : null;
    };

    return relationships.map((rel) => {
      const sourceComponentId =
        rel.source_component_id !== undefined
          ? rel.source_component_id
          : uniqueOwner(rel.source_id);
      const targetComponentId =
        rel.target_id === null
          ? null
          : rel.target_component_id !== undefined
            ? rel.target_component_id
            : uniqueOwner(rel.target_id);
      const isDrawableStatus =
        rel.status === "resolved" || rel.status === "inferred";
      const isDrawable =
        rel.target_id !== null &&
        isDrawableStatus &&
        sourceComponentId !== null &&
        targetComponentId !== null &&
        sourceComponentId !== targetComponentId;
      const isAmbiguousOrExternal =
        rel.target_id !== null &&
        isDrawableStatus &&
        (sourceComponentId === null || targetComponentId === null);

      return {
        rel,
        sourceComponentId,
        targetComponentId,
        isDrawable,
        isAmbiguousOrExternal,
      };
    });
  }, [components, factPathById, relationships]);

  const resolvedById = useMemo(() => {
    const map = new Map<string, ResolvedRelationship>();
    for (const entry of resolvedRelationships) {
      map.set(entry.rel.id, entry);
    }
    return map;
  }, [resolvedRelationships]);

  // Attach relationships to each component for the inspector using explicit
  // relationship_ids plus uniquely resolved endpoints (falling back to shared
  // evidence_ids only when relationship_ids is absent).
  const componentRelationships = useMemo(() => {
    const map = new Map<string, ResolvedRelationship[]>();
    for (const comp of components) {
      const attached = new Map<string, ResolvedRelationship>();
      if (comp.relationship_ids && comp.relationship_ids.length > 0) {
        for (const relId of comp.relationship_ids) {
          const found = resolvedById.get(relId);
          if (found) attached.set(relId, found);
        }
      } else if (comp.evidence_ids && comp.evidence_ids.length > 0) {
        const evidenceSet = new Set(comp.evidence_ids);
        for (const entry of resolvedRelationships) {
          if (entry.rel.evidence_ids?.some((evId) => evidenceSet.has(evId))) {
            attached.set(entry.rel.id, entry);
          }
        }
      }
      for (const entry of resolvedRelationships) {
        if (
          entry.sourceComponentId === comp.id ||
          entry.targetComponentId === comp.id
        ) {
          attached.set(entry.rel.id, entry);
        }
      }
      map.set(comp.id, [...attached.values()]);
    }
    return map;
  }, [components, resolvedById, resolvedRelationships]);

  // Build directed component-to-component links strictly from uniquely
  // resolved cross-component relationships, filtered by the active status.
  const visibleLinks = useMemo<ComponentLink[]>(() => {
    const pairMap = new Map<
      string,
      {
        sourceId: string;
        targetId: string;
        relationships: ArchitectureRelationship[];
      }
    >();

    for (const entry of resolvedRelationships) {
      if (!entry.isDrawable) continue;
      if (!matchesFilter(entry.rel.status, statusFilter)) continue;
      const sourceId = entry.sourceComponentId;
      const targetId = entry.targetComponentId;
      if (!sourceId || !targetId) continue;

      const key = `${sourceId}->${targetId}`;
      const existing = pairMap.get(key);
      if (existing) {
        existing.relationships.push(entry.rel);
      } else {
        pairMap.set(key, {
          sourceId,
          targetId,
          relationships: [entry.rel],
        });
      }
    }

    const links: ComponentLink[] = [];
    for (const [key, entry] of pairMap.entries()) {
      const status: DrawableStatus = entry.relationships.some(
        (r) => r.status === "inferred",
      )
        ? "inferred"
        : "resolved";
      links.push({
        key,
        sourceId: entry.sourceId,
        targetId: entry.targetId,
        relationships: entry.relationships,
        status,
      });
    }
    return links;
  }, [resolvedRelationships, statusFilter]);

  const statusCounts = useMemo(() => {
    let resolved = 0;
    let inferred = 0;
    let attention = 0;
    for (const rel of relationships) {
      if (rel.status === "resolved") resolved += 1;
      else if (rel.status === "inferred") inferred += 1;
      else attention += 1;
    }
    return {
      total: relationships.length,
      resolved,
      inferred,
      attention,
    };
  }, [relationships]);

  const activeComponent = activeSelectedId
    ? (componentById.get(activeSelectedId) ?? null)
    : null;

  const activeRelationships = useMemo(() => {
    if (!activeComponent) return [];
    return componentRelationships.get(activeComponent.id) ?? [];
  }, [activeComponent, componentRelationships]);

  const filteredRelationships = useMemo(() => {
    return activeRelationships.filter((entry) =>
      matchesFilter(entry.rel.status, statusFilter),
    );
  }, [activeRelationships, statusFilter]);

  // Keep neighbors and highlighted nodes strictly synchronized with visibleLinks.
  const neighborMap = useMemo(() => {
    const map = new Map<string, NeighborEntry[]>();
    for (const comp of components) {
      map.set(comp.id, []);
    }

    const byPair = new Map<
      string,
      Map<
        string,
        {
          outgoing: number;
          incoming: number;
          hasInferred: boolean;
        }
      >
    >();
    const touch = (
      ownerId: string,
      otherId: string,
      dir: "outgoing" | "incoming",
      link: ComponentLink,
    ) => {
      let inner = byPair.get(ownerId);
      if (!inner) {
        inner = new Map();
        byPair.set(ownerId, inner);
      }
      const current = inner.get(otherId) ?? {
        outgoing: 0,
        incoming: 0,
        hasInferred: false,
      };
      if (dir === "outgoing") current.outgoing += link.relationships.length;
      else current.incoming += link.relationships.length;
      if (link.status === "inferred") current.hasInferred = true;
      inner.set(otherId, current);
    };

    for (const link of visibleLinks) {
      if (
        !componentById.has(link.sourceId) ||
        !componentById.has(link.targetId)
      )
        continue;
      touch(link.sourceId, link.targetId, "outgoing", link);
      touch(link.targetId, link.sourceId, "incoming", link);
    }

    for (const [ownerId, peers] of byPair.entries()) {
      const list = map.get(ownerId);
      if (!list) continue;
      for (const [peerId, info] of peers.entries()) {
        const peer = componentById.get(peerId);
        if (!peer) continue;
        const direction: NeighborEntry["direction"] =
          info.outgoing > 0 && info.incoming > 0
            ? "both"
            : info.outgoing > 0
              ? "outgoing"
              : "incoming";
        list.push({
          component: peer,
          direction,
          status: info.hasInferred ? "inferred" : "resolved",
          count: info.outgoing + info.incoming,
        });
      }
    }
    return map;
  }, [componentById, components, visibleLinks]);

  const activeNeighbors = activeComponent
    ? (neighborMap.get(activeComponent.id) ?? [])
    : [];

  const connectedIds = useMemo(() => {
    const set = new Set<string>();
    if (!activeSelectedId) return set;
    for (const neighbor of activeNeighbors) {
      set.add(neighbor.component.id);
    }
    return set;
  }, [activeNeighbors, activeSelectedId]);

  const recomputeEdges = useCallback(() => {
    const container = mapRef.current;
    if (!container || visibleLinks.length === 0) {
      setSvgEdges([]);
      setSvgSize({ width: 0, height: 0 });
      return;
    }
    const containerRect = container.getBoundingClientRect();
    if (containerRect.width === 0 || containerRect.height === 0) {
      setSvgEdges([]);
      return;
    }

    const nextEdges: SvgEdge[] = [];
    for (const link of visibleLinks) {
      const elA = nodeRefs.current[link.sourceId];
      const elB = nodeRefs.current[link.targetId];
      if (!elA || !elB) continue;
      const rectA = elA.getBoundingClientRect();
      const rectB = elB.getBoundingClientRect();

      const x1 = rectA.left - containerRect.left + rectA.width / 2;
      const y1 = rectA.top - containerRect.top + rectA.height / 2;
      const x2 = rectB.left - containerRect.left + rectB.width / 2;
      const y2 = rectB.top - containerRect.top + rectB.height / 2;

      const dx = x2 - x1;
      const dy = y2 - y1;
      const dist = Math.hypot(dx, dy);
      if (dist < 1) continue;

      const curve = Math.min(44, dist * 0.22);
      const nx = -dy / dist;
      const ny = dx / dist;
      const cx = (x1 + x2) / 2 + nx * curve;
      const cy = (y1 + y2) / 2 + ny * curve;

      // Split the quadratic curve at t=0.5 so markerMid places a directional
      // arrowhead at the visible midpoint between cards.
      const q1x = (x1 + cx) / 2;
      const q1y = (y1 + cy) / 2;
      const q2x = (cx + x2) / 2;
      const q2y = (cy + y2) / 2;
      const mx = (q1x + q2x) / 2;
      const my = (q1y + q2y) / 2;

      const highlighted =
        activeSelectedId !== null &&
        (link.sourceId === activeSelectedId ||
          link.targetId === activeSelectedId);
      const dimmed = activeSelectedId !== null && !highlighted;

      nextEdges.push({
        key: link.key,
        d: `M ${x1.toFixed(1)} ${y1.toFixed(1)} Q ${q1x.toFixed(1)} ${q1y.toFixed(1)} ${mx.toFixed(1)} ${my.toFixed(1)} Q ${q2x.toFixed(1)} ${q2y.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}`,
        status: link.status,
        highlighted,
        dimmed,
      });
    }

    setSvgSize({
      width: Math.round(containerRect.width),
      height: Math.round(containerRect.height),
    });
    setSvgEdges(nextEdges);
  }, [activeSelectedId, visibleLinks]);

  useEffect(() => {
    recomputeEdges();
    const container = mapRef.current;
    if (!container || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => recomputeEdges());
    observer.observe(container);
    window.addEventListener("resize", recomputeEdges);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", recomputeEdges);
    };
  }, [recomputeEdges]);

  const handleSelectComponent = (id: string) => {
    setSelectedId(id);
    setShowAllFiles(false);
  };

  const handleNodeKeyDown = (
    event: KeyboardEvent<HTMLButtonElement>,
    index: number,
  ) => {
    const count = components.length;
    if (count === 0) return;

    let nextIndex: number | null = null;
    if (event.key === "ArrowRight" || event.key === "ArrowDown") {
      nextIndex = (index + 1) % count;
    } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
      nextIndex = (index - 1 + count) % count;
    } else if (event.key === "Home") {
      nextIndex = 0;
    } else if (event.key === "End") {
      nextIndex = count - 1;
    } else if (event.key === "Escape") {
      setSelectedId(null);
      return;
    }

    if (nextIndex !== null) {
      event.preventDefault();
      const target = components[nextIndex];
      nodeRefs.current[target.id]?.focus();
      setSelectedId(target.id);
      setShowAllFiles(false);
    }
  };

  const handleSectionKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    if (event.key === "Escape" && activeSelectedId !== null) {
      setSelectedId(null);
    }
  };

  if (components.length === 0) {
    return (
      <section className="learn-arch" aria-labelledby={headingId}>
        <header className="learn-arch-header">
          <h3 id={headingId}>{title}</h3>
        </header>
        <p className="learn-arch-empty">
          No architecture components were derived for this snapshot.
        </p>
      </section>
    );
  }

  const displayedFiles = activeComponent
    ? showAllFiles
      ? activeComponent.member_files
      : activeComponent.member_files.slice(0, FILE_PREVIEW_LIMIT)
    : [];
  const hiddenFileCount = activeComponent
    ? Math.max(0, activeComponent.member_files.length - displayedFiles.length)
    : 0;

  return (
    <section
      className="learn-arch"
      aria-labelledby={headingId}
      onKeyDown={handleSectionKeyDown}
    >
      <header className="learn-arch-header">
        <div>
          <h3 id={headingId}>{title}</h3>
          <p className="learn-arch-subtitle">
            {components.length}{" "}
            {components.length === 1 ? "component" : "components"}
            {relationships.length > 0
              ? ` · ${relationships.length} indexed ${
                  relationships.length === 1 ? "relationship" : "relationships"
                }`
              : ""}
            {architecture.validation_status === "partial"
              ? " · partial coverage"
              : ""}
          </p>
        </div>

        <ul className="learn-arch-legend" id={legendId} aria-label="Link types">
          <li>
            <span
              className="learn-arch-swatch is-resolved"
              aria-hidden="true"
            />
            <span>Resolved</span>
          </li>
          <li>
            <span
              className="learn-arch-swatch is-inferred"
              aria-hidden="true"
            />
            <span>Inferred</span>
          </li>
        </ul>
      </header>

      {relationships.length > 0 && (
        <fieldset
          className="learn-arch-filters"
          aria-label="Filter relationships by status"
        >
          {(
            [
              ["all", `All (${statusCounts.total})`],
              ["resolved", `Resolved (${statusCounts.resolved})`],
              ["inferred", `Inferred (${statusCounts.inferred})`],
              [
                "attention",
                `Unmatched / unresolved (${statusCounts.attention})`,
              ],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              className="learn-arch-filter-btn"
              aria-pressed={statusFilter === value}
              onClick={() => setStatusFilter(value)}
            >
              {label}
            </button>
          ))}
        </fieldset>
      )}

      <div className="learn-arch-layout">
        <div
          className="learn-arch-map-wrap"
          ref={mapRef}
          aria-describedby={legendId}
        >
          {svgEdges.length > 0 && svgSize.width > 0 && (
            <svg
              className="learn-arch-svg"
              width={svgSize.width}
              height={svgSize.height}
              viewBox={`0 0 ${svgSize.width} ${svgSize.height}`}
              aria-hidden="true"
            >
              <defs>
                <marker
                  id={resolvedMarkerId}
                  viewBox="0 0 10 10"
                  refX="5"
                  refY="5"
                  markerWidth="6"
                  markerHeight="6"
                  orient="auto-start-reverse"
                >
                  <path
                    d="M 1 1 L 9 5 L 1 9 z"
                    className="learn-arch-arrow is-resolved"
                  />
                </marker>
                <marker
                  id={inferredMarkerId}
                  viewBox="0 0 10 10"
                  refX="5"
                  refY="5"
                  markerWidth="6"
                  markerHeight="6"
                  orient="auto-start-reverse"
                >
                  <path
                    d="M 1 1 L 9 5 L 1 9 z"
                    className="learn-arch-arrow is-inferred"
                  />
                </marker>
              </defs>
              {svgEdges.map((edge) => (
                <path
                  key={edge.key}
                  d={edge.d}
                  markerMid={`url(#${edge.status === "inferred" ? inferredMarkerId : resolvedMarkerId})`}
                  className={`learn-arch-edge is-${edge.status}${
                    edge.highlighted ? " is-highlighted" : ""
                  }${edge.dimmed ? " is-dimmed" : ""}`}
                />
              ))}
            </svg>
          )}

          <ul className="learn-arch-grid" aria-label="Architecture components">
            {components.map((component, index) => {
              const isSelected = activeSelectedId === component.id;
              const isConnected = connectedIds.has(component.id);
              const isDimmed =
                activeSelectedId !== null && !isSelected && !isConnected;
              const attached = componentRelationships.get(component.id) ?? [];
              const inferredCount = attached.filter(
                (entry) => entry.rel.status === "inferred",
              ).length;
              const attentionCount = attached.filter((entry) =>
                isAttentionStatus(entry.rel.status),
              ).length;
              const fileCount = component.member_files.length;
              const isTabStop =
                isSelected || (activeSelectedId === null && index === 0);

              return (
                <li key={component.id}>
                  <button
                    ref={(el) => {
                      nodeRefs.current[component.id] = el;
                    }}
                    type="button"
                    className={`learn-arch-node${
                      isSelected ? " is-selected" : ""
                    }${isConnected ? " is-connected" : ""}${
                      isDimmed ? " is-dimmed" : ""
                    }`}
                    aria-pressed={isSelected}
                    aria-controls={inspectorId}
                    tabIndex={isTabStop ? 0 : -1}
                    onClick={() => handleSelectComponent(component.id)}
                    onKeyDown={(event) => handleNodeKeyDown(event, index)}
                  >
                    <span className="learn-arch-node-title">
                      {component.responsibility}
                    </span>
                    <span className="learn-arch-node-meta">
                      {fileCount} {fileCount === 1 ? "file" : "files"}
                      {component.symbol_ids?.length
                        ? ` · ${component.symbol_ids.length} ${
                            component.symbol_ids.length === 1
                              ? "symbol"
                              : "symbols"
                          }`
                        : ""}
                    </span>
                    {attached.length > 0 && (
                      <span className="learn-arch-node-badges">
                        <span className="learn-arch-pill">
                          {attached.length}{" "}
                          {attached.length === 1 ? "link" : "links"}
                        </span>
                        {inferredCount > 0 && (
                          <span className="learn-arch-pill is-inferred">
                            {inferredCount} inferred
                          </span>
                        )}
                        {attentionCount > 0 && (
                          <span className="learn-arch-pill is-attention">
                            {attentionCount} unresolved
                          </span>
                        )}
                      </span>
                    )}
                  </button>
                </li>
              );
            })}
          </ul>
          <p className="learn-arch-map-hint">
            Use arrow keys to move between components and Escape to clear
            selection. Directed lines appear only when both endpoints map
            uniquely to distinct components; unresolved, unmatched, and
            ambiguous links are listed in the inspector.
          </p>
        </div>

        <aside
          id={inspectorId}
          className="learn-arch-inspector"
          aria-live="polite"
          aria-label="Selected component details"
        >
          {activeComponent ? (
            <>
              <div className="learn-arch-inspector-head">
                <p className="learn-arch-kicker">
                  {formatProvenance(activeComponent.provenance)}
                </p>
                <h4>{activeComponent.responsibility}</h4>
                {ask && (
                  <button
                    type="button"
                    className="action"
                    onClick={() => {
                      const source = (activeComponent.evidence_ids ?? [])
                        .map((id) => evidenceById.get(id))
                        .find(
                          (item) =>
                            item &&
                            activeComponent.member_files.includes(item.path),
                        );
                      ask(
                        `How does ${activeComponent.responsibility} work in this project?`,
                        source
                          ? { path: source.path, line: source.start_line }
                          : undefined,
                      );
                    }}
                  >
                    Ask about this component
                  </button>
                )}
              </div>

              {activeNeighbors.length > 0 && (
                <div className="learn-arch-block">
                  <h5>Connected components</h5>
                  <ul className="learn-arch-neighbors">
                    {activeNeighbors.map((neighbor) => (
                      <li key={neighbor.component.id}>
                        <button
                          type="button"
                          className="learn-arch-neighbor-btn"
                          aria-label={`${DIRECTION_LABELS[neighbor.direction]} ${neighbor.component.responsibility} (${STATUS_LABELS[neighbor.status]})`}
                          onClick={() =>
                            handleSelectComponent(neighbor.component.id)
                          }
                        >
                          <span className="learn-arch-neighbor-label">
                            <span aria-hidden="true">
                              {DIRECTION_ARROWS[neighbor.direction]}
                            </span>{" "}
                            {neighbor.component.responsibility}
                          </span>
                          <span
                            className={`learn-arch-status is-${neighbor.status}`}
                          >
                            {STATUS_LABELS[neighbor.status]}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="learn-arch-block">
                <h5>Member files ({activeComponent.member_files.length})</h5>
                {activeComponent.member_files.length === 0 ? (
                  <p className="learn-arch-muted">
                    No member files listed for this component.
                  </p>
                ) : (
                  <>
                    <ul className="learn-arch-files">
                      {displayedFiles.map((path) => (
                        <li key={path}>
                          <button
                            type="button"
                            className="learn-arch-file-btn"
                            title={path}
                            onClick={() => open(path, 1)}
                          >
                            <span className="learn-arch-file-name">
                              {getFileBasename(path)}
                            </span>
                            <span className="learn-arch-file-path">{path}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                    {activeComponent.member_files.length >
                      FILE_PREVIEW_LIMIT && (
                      <button
                        type="button"
                        className="learn-arch-more-btn"
                        aria-expanded={showAllFiles}
                        onClick={() => setShowAllFiles((prev) => !prev)}
                      >
                        {showAllFiles
                          ? "Show fewer files"
                          : `Show ${hiddenFileCount} more ${
                              hiddenFileCount === 1 ? "file" : "files"
                            }`}
                      </button>
                    )}
                  </>
                )}
              </div>

              <div className="learn-arch-block">
                <h5>
                  Relationships ({filteredRelationships.length}
                  {statusFilter !== "all"
                    ? ` of ${activeRelationships.length}`
                    : ""}
                  )
                </h5>
                {relationships.length === 0 ? (
                  <p className="learn-arch-muted">
                    No relationship records were provided for this snapshot.
                  </p>
                ) : filteredRelationships.length === 0 ? (
                  <p className="learn-arch-muted">
                    No relationships match the current filter for this
                    component.
                  </p>
                ) : (
                  <ul className="learn-arch-rel-list">
                    {filteredRelationships.map((entry) => {
                      const { rel } = entry;
                      const seenCitations = new Set<string>();
                      const citations: ArchitectureEvidence[] = [];
                      for (const evId of rel.evidence_ids ?? []) {
                        const ev = evidenceById.get(evId);
                        if (!ev) continue;
                        const citeKey = `${ev.path}:${ev.start_line}`;
                        if (seenCitations.has(citeKey)) continue;
                        seenCitations.add(citeKey);
                        citations.push(ev);
                      }

                      return (
                        <li
                          key={rel.id}
                          className={`learn-arch-rel-item is-${rel.status}`}
                        >
                          <div className="learn-arch-rel-top">
                            <span className="learn-arch-rel-kind">
                              {formatKind(rel.kind)}
                            </span>
                            <span
                              className={`learn-arch-status is-${rel.status}`}
                            >
                              {STATUS_LABELS[rel.status]}
                            </span>
                          </div>
                          <p className="learn-arch-rel-detail">{rel.detail}</p>
                          <p className="learn-arch-rel-note">
                            {STATUS_NOTES[rel.status]}
                          </p>
                          {rel.target_id === null && (
                            <p className="learn-arch-rel-note">
                              Target is not resolved to an indexed node.
                            </p>
                          )}
                          {entry.isAmbiguousOrExternal && (
                            <p className="learn-arch-rel-note">
                              Not drawn on the map because at least one endpoint
                              belongs to multiple components or lies outside
                              mapped components.
                            </p>
                          )}
                          {citations.length > 0 && (
                            <div className="learn-arch-rel-citations">
                              {citations.map((ev) => (
                                <button
                                  key={`${ev.path}:${ev.start_line}`}
                                  type="button"
                                  className="learn-arch-cite-btn"
                                  onClick={() => open(ev.path, ev.start_line)}
                                >
                                  {ev.path}:{ev.start_line}
                                </button>
                              ))}
                            </div>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            </>
          ) : (
            <div className="learn-arch-empty-inspector">
              <h4>Select a component</h4>
              <p className="learn-arch-muted">
                Choose any component in the map to inspect its source files and
                indexed relationships.
              </p>
            </div>
          )}
        </aside>
      </div>

      {limitations.length > 0 && (
        <details className="learn-arch-limitations">
          <summary>Architecture limitations ({limitations.length})</summary>
          <ul>
            {limitations.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

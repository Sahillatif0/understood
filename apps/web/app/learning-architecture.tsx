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
  status: RelationshipStatus;
  evidence_ids?: string[];
  provenance?: string;
  detail: string;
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
  open: (path: string, line: number) => void;
  title?: string;
  initialSelectedId?: string | null;
};

type StatusFilter = "all" | "resolved" | "inferred" | "attention";

type ComponentLink = {
  key: string;
  aId: string;
  bId: string;
  relationshipIds: string[];
  status: RelationshipStatus;
  hasInferred: boolean;
  hasAttention: boolean;
  hasResolved: boolean;
};

type SvgEdge = {
  key: string;
  d: string;
  status: RelationshipStatus;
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

function aggregateStatus(statuses: RelationshipStatus[]): RelationshipStatus {
  if (statuses.includes("unresolved")) return "unresolved";
  if (statuses.includes("unmatched")) return "unmatched";
  if (statuses.includes("inferred")) return "inferred";
  return "resolved";
}

function getFileBasename(path: string): string {
  const parts = path.split("/");
  return parts[parts.length - 1] || path;
}

export function LearningArchitecture({
  architecture,
  open,
  title = "Project architecture",
  initialSelectedId = null,
}: LearningArchitectureProps) {
  const headingId = useId();
  const legendId = useId();
  const inspectorId = useId();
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

  // Keep selection valid if architecture prop updates.
  const activeSelectedId = useMemo(() => {
    if (selectedId && components.some((item) => item.id === selectedId)) {
      return selectedId;
    }
    return components[0]?.id ?? null;
  }, [components, selectedId]);

  const relationshipById = useMemo(() => {
    const map = new Map<string, ArchitectureRelationship>();
    for (const rel of relationships) {
      map.set(rel.id, rel);
    }
    return map;
  }, [relationships]);

  const componentById = useMemo(() => {
    const map = new Map<string, ArchitectureComponent>();
    for (const comp of components) {
      map.set(comp.id, comp);
    }
    return map;
  }, [components]);

  // Index relationships attached to each component using explicit relationship_ids
  // (falling back to shared evidence_ids only when relationship_ids is absent).
  const componentRelationships = useMemo(() => {
    const map = new Map<string, ArchitectureRelationship[]>();
    for (const comp of components) {
      const attached = new Map<string, ArchitectureRelationship>();
      if (comp.relationship_ids && comp.relationship_ids.length > 0) {
        for (const relId of comp.relationship_ids) {
          const found = relationshipById.get(relId);
          if (found) attached.set(found.id, found);
        }
      } else if (comp.evidence_ids && comp.evidence_ids.length > 0) {
        const evidenceSet = new Set(comp.evidence_ids);
        for (const rel of relationships) {
          if (rel.evidence_ids?.some((evId) => evidenceSet.has(evId))) {
            attached.set(rel.id, rel);
          }
        }
      }
      map.set(comp.id, [...attached.values()]);
    }
    return map;
  }, [components, relationshipById, relationships]);

  // Derive component-to-component links strictly from shared indexed relationships.
  const componentLinks = useMemo<ComponentLink[]>(() => {
    const pairMap = new Map<
      string,
      { aId: string; bId: string; relIds: Set<string> }
    >();
    const relToComponents = new Map<string, string[]>();

    for (const comp of components) {
      const rels = componentRelationships.get(comp.id) ?? [];
      for (const rel of rels) {
        const list = relToComponents.get(rel.id);
        if (list) list.push(comp.id);
        else relToComponents.set(rel.id, [comp.id]);
      }
    }

    for (const [relId, compIds] of relToComponents.entries()) {
      if (compIds.length < 2) continue;
      for (let i = 0; i < compIds.length; i += 1) {
        for (let j = i + 1; j < compIds.length; j += 1) {
          const aId = compIds[i];
          const bId = compIds[j];
          const [firstId, secondId] = aId < bId ? [aId, bId] : [bId, aId];
          const key = `${firstId}::${secondId}`;
          const existing = pairMap.get(key);
          if (existing) {
            existing.relIds.add(relId);
          } else {
            pairMap.set(key, {
              aId: firstId,
              bId: secondId,
              relIds: new Set([relId]),
            });
          }
        }
      }
    }

    const links: ComponentLink[] = [];
    for (const [key, entry] of pairMap.entries()) {
      const ids = [...entry.relIds];
      const statuses = ids
        .map((id) => relationshipById.get(id)?.status)
        .filter((s): s is RelationshipStatus => Boolean(s));
      links.push({
        key,
        aId: entry.aId,
        bId: entry.bId,
        relationshipIds: ids,
        status: aggregateStatus(statuses),
        hasInferred: statuses.includes("inferred"),
        hasAttention: statuses.some(isAttentionStatus),
        hasResolved: statuses.includes("resolved"),
      });
    }
    return links;
  }, [componentRelationships, components, relationshipById]);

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
    return activeRelationships.filter((rel) =>
      matchesFilter(rel.status, statusFilter),
    );
  }, [activeRelationships, statusFilter]);

  const neighborMap = useMemo(() => {
    const map = new Map<
      string,
      { component: ArchitectureComponent; link: ComponentLink }[]
    >();
    for (const comp of components) {
      map.set(comp.id, []);
    }
    for (const link of componentLinks) {
      const a = componentById.get(link.aId);
      const b = componentById.get(link.bId);
      if (!a || !b) continue;
      map.get(a.id)?.push({ component: b, link });
      map.get(b.id)?.push({ component: a, link });
    }
    return map;
  }, [componentById, componentLinks, components]);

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

  const visibleLinks = useMemo(() => {
    if (statusFilter === "all") return componentLinks;
    return componentLinks.filter((link) => {
      if (statusFilter === "resolved") return link.hasResolved;
      if (statusFilter === "inferred") return link.hasInferred;
      return link.hasAttention;
    });
  }, [componentLinks, statusFilter]);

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
      const elA = nodeRefs.current[link.aId];
      const elB = nodeRefs.current[link.bId];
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

      const highlighted =
        activeSelectedId !== null &&
        (link.aId === activeSelectedId || link.bId === activeSelectedId);
      const dimmed = activeSelectedId !== null && !highlighted;

      nextEdges.push({
        key: link.key,
        d: `M ${x1.toFixed(1)} ${y1.toFixed(1)} Q ${cx.toFixed(1)} ${cy.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}`,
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
    if (event.key === "Escape" && selectedId !== null) {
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
          <li>
            <span
              className="learn-arch-swatch is-attention"
              aria-hidden="true"
            />
            <span>Unmatched / unresolved</span>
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
              {svgEdges.map((edge) => (
                <path
                  key={edge.key}
                  d={edge.d}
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
                (rel) => rel.status === "inferred",
              ).length;
              const attentionCount = attached.filter((rel) =>
                isAttentionStatus(rel.status),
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
            Use arrow keys to move between components. Lines connect components
            that share indexed relationship evidence.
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
              </div>

              {activeNeighbors.length > 0 && (
                <div className="learn-arch-block">
                  <h5>Shares indexed relationships with</h5>
                  <ul className="learn-arch-neighbors">
                    {activeNeighbors.map(({ component: neighbor, link }) => (
                      <li key={neighbor.id}>
                        <button
                          type="button"
                          className="learn-arch-neighbor-btn"
                          onClick={() => handleSelectComponent(neighbor.id)}
                        >
                          <span>{neighbor.responsibility}</span>
                          <span
                            className={`learn-arch-status is-${link.status}`}
                          >
                            {STATUS_LABELS[link.status]}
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
                    {filteredRelationships.map((rel) => (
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
                      </li>
                    ))}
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

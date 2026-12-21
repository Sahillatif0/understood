"use client";

import { useQuery } from "@tanstack/react-query";
import { useId, useMemo, useState } from "react";
import { api, revisionLabel, type Version } from "./api";
import type { LessonFocus } from "./contextual-lesson";
import { useDevelopment } from "./development";
import { filterChange } from "./source-behavior";
import { SourcePreview } from "./source-preview";
import {
  type Depth,
  DepthSelect,
  FilterContrast,
  type FilterLesson,
  filterSummary,
  hasProgress,
  lessonFinished,
} from "./teaching";
import "./learning-changes.css";

type Citation = {
  id: string;
  side: "before" | "after";
  path: string;
  version_id: string;
  start_line: number;
  end_line: number;
  content: string;
};

type Capability = {
  id: string;
  side: "before" | "after";
  responsibility: string;
};

type Annotation = {
  what_changed: string;
  before: string;
  after: string;
  implementation: string;
  significance: string;
  uncertainty: string;
  before_ids: string[];
  after_ids: string[];
};

type ChangeGroup = {
  teaching?: FilterLesson;
  id: string;
  title: string;
  kind: string;
  paths: Record<string, string>;
  symbols: Record<string, [string, string][]>;
  routes: Record<string, [string, string, string][]>;
  capability_changes?: string[];
  dependency_changes: number;
  capabilities: Capability[];
  concepts: { id: string; name: string; evidence_id: string; line?: number }[];
  diffs: Record<string, { text: string; truncated: boolean }>;
  evidence: Citation[];
  limitations: string[];
};

type StudyFilter = "all" | "lessons" | "concepts" | "behavior" | "tests";

export type LearningChangesProps = {
  /** Repository ID used to fetch snapshot comparisons from the development API. */
  repositoryId: string;
  /** Currently selected/active snapshot version. */
  current: Version;
  /** Available indexed snapshots for choosing a baseline or target revision. */
  snapshots?: Version[];
  /** Latest published version ID (passed to SourcePreview for freshness context). */
  latestPublishedId?: string;
  /** Optional controlled target snapshot ID; defaults to current.id. */
  target?: string;
  /** Optional controlled baseline snapshot ID; defaults to the API's previous snapshot. */
  baseline?: string;
  /** Optional callback when the learner switches the target snapshot. */
  onTargetChange?: (versionId: string) => void;
  /** Optional callback when the learner switches the baseline snapshot. */
  onBaselineChange?: (versionId: string) => void;
  /** Preferred explanation depth for guided change summaries. */
  depth?: Depth;
  /** Open a file location in the parent source explorer. */
  openSource?: (path: string, line: number, versionId?: string) => void;
  /** Open a capability walkthrough in the parent workspace. */
  openCapability?: (versionId: string, capabilityId: string) => void;
  /** Open a concept lesson grounded in a specific snapshot evidence location. */
  studyConcept?: (versionId: string, focus: LessonFocus) => void;
  /** Open a guided filter-reversal lesson from the comparison. */
  teach?: (lesson: FilterLesson) => void;
  /** Optional navigation to the full Changes diff view. */
  openChanges?: () => void;
  /** Optional navigation back to the main Learn path/library. */
  openLearningPath?: () => void;
};

const KIND_LABELS: Record<string, string> = {
  new: "New interface",
  modified: "Modified implementation",
  removed: "Removed interface",
  refactor: "Source cleanup",
  architecture: "Architecture & dependencies",
  tests: "Tests",
  support: "Supporting changes",
  unmapped: "Implementation changes",
};

const BEHAVIOR_KINDS = new Set(["new", "modified", "removed", "architecture"]);

export function fileBasename(path: string): string {
  const parts = path.split(/[/\\]/);
  return parts[parts.length - 1] || path;
}

export function resolveEffectiveBaseline(
  baselineId: string,
  effectiveTarget: string,
): string {
  return baselineId && baselineId !== effectiveTarget ? baselineId : "";
}

export function resolveEffectiveStudyFilter(
  filter: StudyFilter,
  counts: Record<StudyFilter, number>,
): StudyFilter {
  return filter === "all" || counts[filter] > 0 ? filter : "all";
}

export function citationVersionForFile(
  status: string,
  baselineId: string | null | undefined,
  targetId: string,
): string | undefined {
  if (status === "removed") return baselineId || undefined;
  return targetId;
}

export function resolveConceptEvidence(
  group: Pick<ChangeGroup, "evidence">,
  concept: Pick<ChangeGroup["concepts"][number], "evidence_id">,
  allGroups: ReadonlyArray<Pick<ChangeGroup, "evidence">> = [],
): Citation | undefined {
  const local = group.evidence.find(
    (entry) => entry.id === concept.evidence_id,
  );
  if (local) return local;
  for (const candidate of allGroups) {
    const match = candidate.evidence.find(
      (entry) => entry.id === concept.evidence_id,
    );
    if (match) return match;
  }
  return undefined;
}

export function formatCommitDate(value: string | null): string | null {
  if (!value) return null;
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return null;
  return new Intl.DateTimeFormat("en-US", {
    dateStyle: "medium",
    timeZone: "UTC",
  }).format(parsed);
}

function detectBehavior(group: ChangeGroup) {
  for (const [path, diff] of Object.entries(group.diffs)) {
    if (diff.truncated || !path.endsWith(".py")) continue;
    const detected = filterChange(diff.text);
    if (detected) return { ...detected, path };
  }
  return undefined;
}

export function groupTitle(
  group: ChangeGroup,
  behavior?: ReturnType<typeof detectBehavior>,
) {
  if (behavior) return behavior.title;
  if (group.title !== "Other implementation changes") return group.title;
  const files = Object.keys(group.paths);
  if (files.length === 1) return `Changes in ${fileBasename(files[0])}`;
  return "Source changes";
}

export function groupMetadataSummary(group: ChangeGroup): string {
  const symbols = Object.entries(group.symbols).flatMap(([kind, entries]) =>
    entries.map(([, name]) => ({ kind, name })),
  );
  const files = Object.keys(group.paths);
  if (symbols.length === 1) {
    const label = symbols[0].kind;
    if (files.length === 1) {
      return `${label[0].toUpperCase()}${label.slice(1)} ${symbols[0].name} changed in ${fileBasename(files[0])}.`;
    }
    if (files.length > 1) {
      return `${label[0].toUpperCase()}${label.slice(1)} ${symbols[0].name} changed across ${files.length} files.`;
    }
    return `${label[0].toUpperCase()}${label.slice(1)} ${symbols[0].name} changed in indexed source.`;
  }
  if (files.length === 1 && symbols.length > 0) {
    return `${symbols.length} changed symbols in ${fileBasename(files[0])}.`;
  }
  if (files.length === 0)
    return "Indexed change group with no listed file paths.";
  return `${files.length} changed ${files.length === 1 ? "file" : "files"} in indexed source.`;
}

export function matchesStudyFilter(
  group: ChangeGroup,
  filter: StudyFilter,
): boolean {
  if (filter === "all") return true;
  if (filter === "lessons") return Boolean(group.teaching);
  if (filter === "concepts") return group.concepts.length > 0;
  if (filter === "behavior") return BEHAVIOR_KINDS.has(group.kind);
  return group.kind === "tests" || group.kind === "support";
}

export function formatGenerationNote(
  status: string,
  cacheHit: boolean,
): { text: string; warn: boolean } | null {
  if (status === "unavailable") {
    return {
      text: "AI explanations are unavailable for this comparison. Summaries below come strictly from indexed source evidence.",
      warn: false,
    };
  }
  if (status === "failed") {
    return {
      text: "Explanation generation failed. Source-grounded change facts and lessons remain available.",
      warn: true,
    };
  }
  if (status === "partial") {
    return {
      text: cacheHit
        ? "Saved partial AI explanations · check remaining evidence gaps below."
        : "Partial AI explanations · check remaining evidence gaps below.",
      warn: false,
    };
  }
  if (cacheHit) {
    return {
      text: "Saved AI explanations paired with indexed source evidence.",
      warn: false,
    };
  }
  return null;
}

export function LearningChanges({
  repositoryId,
  current,
  snapshots = [],
  latestPublishedId,
  target: controlledTarget,
  baseline: controlledBaseline,
  onTargetChange,
  onBaselineChange,
  depth = "simple",
  openSource,
  openCapability,
  studyConcept,
  teach,
  openChanges,
  openLearningPath,
}: LearningChangesProps) {
  const headingId = useId();
  const [uncontrolledTarget, setUncontrolledTarget] = useState(current.id);
  const [uncontrolledBaseline, setUncontrolledBaseline] = useState("");
  const [studyFilter, setStudyFilter] = useState<StudyFilter>("all");
  const [localDepth, setLocalDepth] = useState<Depth>();
  const [selectedCitation, setSelectedCitation] = useState<Citation>();

  const targetId = controlledTarget ?? uncontrolledTarget;
  const baselineId = controlledBaseline ?? uncontrolledBaseline;

  const options = useMemo(() => {
    const unique = new Map<string, Version>();
    unique.set(current.id, current);
    const sorted = [...snapshots].sort((a, b) =>
      b.published_at.localeCompare(a.published_at),
    );
    for (const item of sorted) {
      if (!unique.has(item.id)) unique.set(item.id, item);
    }
    return [...unique.values()];
  }, [current, snapshots]);

  const effectiveTarget = options.some((item) => item.id === targetId)
    ? targetId
    : current.id;
  const effectiveBaseline = resolveEffectiveBaseline(
    baselineId,
    effectiveTarget,
  );

  const setBaselineId = (next: string) => {
    setSelectedCitation(undefined);
    const safeNext = next === effectiveTarget ? "" : next;
    if (onBaselineChange) onBaselineChange(safeNext);
    else setUncontrolledBaseline(safeNext);
  };

  const setTargetId = (next: string) => {
    setSelectedCitation(undefined);
    if (next === effectiveBaseline) {
      if (onBaselineChange) onBaselineChange("");
      else setUncontrolledBaseline("");
    }
    if (onTargetChange) onTargetChange(next);
    else setUncontrolledTarget(next);
  };

  const comparison = useDevelopment(
    repositoryId,
    effectiveTarget,
    effectiveBaseline,
  );
  const data = comparison.data;
  const groups = (data?.groups ?? []) as ChangeGroup[];
  const model = data?.generation;
  const revisionById = useMemo(() => {
    const map = new Map<string, Version>();
    for (const item of options) map.set(item.id, item);
    return map;
  }, [options]);

  const chosenTarget = revisionById.get(effectiveTarget) ?? current;
  const chosenBaseline = data?.baseline_id
    ? revisionById.get(data.baseline_id)
    : undefined;

  const activeCitation =
    selectedCitation &&
    data?.state === "changes" &&
    [data.baseline_id, data.target_id].includes(selectedCitation.version_id)
      ? selectedCitation
      : undefined;

  const summaryStats = useMemo(() => {
    const files = new Set<string>();
    const concepts = new Set<string>();
    let lessonCount = 0;
    let testGroups = 0;
    for (const group of groups) {
      for (const path of Object.keys(group.paths)) files.add(path);
      for (const concept of group.concepts) concepts.add(concept.id);
      if (group.teaching) lessonCount += 1;
      if (group.kind === "tests") testGroups += 1;
    }
    return {
      groups: groups.length,
      files: files.size,
      concepts: concepts.size,
      lessons: lessonCount,
      testGroups,
    };
  }, [groups]);

  const filterCounts = useMemo(
    () => ({
      all: groups.length,
      lessons: groups.filter((group) => matchesStudyFilter(group, "lessons"))
        .length,
      concepts: groups.filter((group) => matchesStudyFilter(group, "concepts"))
        .length,
      behavior: groups.filter((group) => matchesStudyFilter(group, "behavior"))
        .length,
      tests: groups.filter((group) => matchesStudyFilter(group, "tests"))
        .length,
    }),
    [groups],
  );

  const effectiveFilter = resolveEffectiveStudyFilter(
    studyFilter,
    filterCounts,
  );

  const visibleGroups = useMemo(
    () => groups.filter((group) => matchesStudyFilter(group, effectiveFilter)),
    [groups, effectiveFilter],
  );

  const featuredLesson = groups.find((group) => group.teaching)?.teaching;
  const activeDepth = localDepth ?? depth;
  const generationNote = model
    ? formatGenerationNote(model.status, model.cache_hit)
    : null;
  const allLimitations = [
    ...new Set([...(data?.limitations ?? []), ...(model?.limitations ?? [])]),
  ];

  function openConceptFromGroup(
    group: ChangeGroup,
    concept: ChangeGroup["concepts"][number],
  ) {
    const evidence = resolveConceptEvidence(group, concept, groups);
    if (!evidence) return;
    if (studyConcept) {
      studyConcept(evidence.version_id, {
        id: concept.id,
        path: evidence.path,
        line: concept.line ?? evidence.start_line,
      });
    } else if (openSource) {
      openSource(
        evidence.path,
        concept.line ?? evidence.start_line,
        evidence.version_id,
      );
    } else {
      setSelectedCitation(evidence);
    }
  }

  return (
    <section className="learn-changes" aria-labelledby={headingId}>
      <header className="learn-changes-header">
        <div className="learn-changes-heading">
          <p className="learn-changes-kicker">Learn from changes</p>
          <h2 id={headingId}>Study what changed in this project</h2>
          <p className="learn-changes-subtitle">
            {chosenBaseline
              ? `Grounded summaries comparing ${revisionLabel(chosenBaseline)} → ${revisionLabel(chosenTarget)}.`
              : `Reviewing indexed changes for ${revisionLabel(chosenTarget)}.`}
          </p>
        </div>
        <div className="learn-changes-header-actions">
          {openChanges && (
            <button type="button" className="action" onClick={openChanges}>
              Open full diff view
            </button>
          )}
          {openLearningPath && (
            <button type="button" className="action" onClick={openLearningPath}>
              Back to learning path
            </button>
          )}
        </div>
      </header>

      {options.length > 1 && (
        <fieldset
          className="learn-changes-controls"
          aria-label="Snapshot comparison selectors"
        >
          <legend className="sr-only">Snapshot comparison selectors</legend>
          <label className="learn-changes-select-field">
            Baseline snapshot
            <select
              className="action"
              value={effectiveBaseline}
              onChange={(event) => setBaselineId(event.target.value)}
            >
              <option value="">
                {chosenBaseline && !effectiveBaseline
                  ? revisionLabel(chosenBaseline, true)
                  : "Previous indexed snapshot"}
              </option>
              {options.map((item) => (
                <option
                  key={item.id}
                  value={item.id}
                  disabled={item.id === effectiveTarget}
                >
                  {revisionLabel(item, true)}
                </option>
              ))}
            </select>
          </label>
          <span className="learn-changes-arrow" aria-hidden="true">
            →
          </span>
          <label className="learn-changes-select-field">
            Target snapshot
            <select
              className="action"
              value={effectiveTarget}
              onChange={(event) => setTargetId(event.target.value)}
            >
              {options.map((item) => (
                <option key={item.id} value={item.id}>
                  {revisionLabel(item, true)}
                </option>
              ))}
            </select>
          </label>
        </fieldset>
      )}

      {comparison.isPending && (
        <div className="learn-changes-panel" role="status">
          <p className="learn-changes-status-note">
            Loading indexed snapshot comparison and learning links…
          </p>
        </div>
      )}

      {comparison.error && (
        <div className="learn-changes-alert" role="alert">
          <strong>Could not load snapshot comparison</strong>
          <span>{comparison.error.message}</span>
          <div className="learn-changes-empty-actions">
            <button
              type="button"
              className="action"
              onClick={() => {
                void comparison.refetch();
              }}
            >
              Retry comparison
            </button>
            {openLearningPath && (
              <button
                type="button"
                className="action"
                onClick={openLearningPath}
              >
                Explore learning path
              </button>
            )}
          </div>
        </div>
      )}

      {data?.state === "first_use" && (
        <div className="learn-changes-panel">
          <h3>No earlier snapshot to compare yet</h3>
          <p className="learn-changes-status-note">
            Only one indexed snapshot exists for this project. Refresh after
            making changes to unlock side-by-side change summaries and guided
            lessons.
          </p>
          <div className="learn-changes-empty-actions">
            {openLearningPath && (
              <button
                type="button"
                className="action fg-primary"
                onClick={openLearningPath}
              >
                Follow the learning path
              </button>
            )}
            {openChanges && (
              <button type="button" className="action" onClick={openChanges}>
                Inspect history in Changes
              </button>
            )}
          </div>
          <RecentCommitList
            root={comparison.root}
            versionId={effectiveTarget}
          />
        </div>
      )}

      {data?.state === "no_change" && (
        <div className="learn-changes-panel">
          <h3>No indexed source differences</h3>
          <p className="learn-changes-status-note">
            The selected snapshots have identical indexed source, so there are
            no behavior changes to teach from this pair.
            {options.length > 1
              ? " Pick a different baseline snapshot above to study an earlier change."
              : " Re-index after your next change to compare snapshots."}
          </p>
          <div className="learn-changes-empty-actions">
            {openLearningPath && (
              <button
                type="button"
                className="action"
                onClick={openLearningPath}
              >
                Continue learning path
              </button>
            )}
            {openChanges && (
              <button type="button" className="action" onClick={openChanges}>
                Open Changes
              </button>
            )}
          </div>
        </div>
      )}

      {data?.state === "staging_only" && (
        <div className="learn-changes-panel">
          <h3>Staging-only change detected</h3>
          <p className="learn-changes-status-note">
            The staged Git patch changed, while the indexed source and observed
            implementation stayed identical. There are no new behavior lessons
            from indexed source yet.
          </p>
          <div className="learn-changes-empty-actions">
            {openChanges && (
              <button type="button" className="action" onClick={openChanges}>
                Inspect staged patch in Changes
              </button>
            )}
            {openLearningPath && (
              <button
                type="button"
                className="action"
                onClick={openLearningPath}
              >
                Explore learning path
              </button>
            )}
          </div>
        </div>
      )}

      {data?.state === "changes" && (
        <>
          <ul
            className="learn-changes-summary-strip"
            aria-label="Comparison overview"
          >
            <li className="learn-changes-metric">
              <strong>{summaryStats.groups}</strong>
              <span>Change groups</span>
            </li>
            <li className="learn-changes-metric">
              <strong>{summaryStats.files}</strong>
              <span>Changed files</span>
            </li>
            <li className="learn-changes-metric">
              <strong>{summaryStats.concepts}</strong>
              <span>Linked concepts</span>
            </li>
            <li className="learn-changes-metric">
              <strong>{summaryStats.lessons}</strong>
              <span>Guided lessons</span>
            </li>
            <li className="learn-changes-metric">
              <strong>{summaryStats.testGroups}</strong>
              <span>Test groups</span>
            </li>
          </ul>

          {featuredLesson && (
            <section
              className="learn-changes-lesson-feature"
              aria-label="Guided lesson from this change"
            >
              <p className="learn-changes-kicker">Featured guided lesson</p>
              <h3>{featuredLesson.title}</h3>
              <FilterContrast lesson={featuredLesson} />
              <p className="learn-changes-summary">
                {filterSummary(featuredLesson, activeDepth)}
              </p>
              <div className="learn-changes-lesson-actions">
                {teach ? (
                  <button
                    type="button"
                    className="action fg-primary"
                    onClick={() => teach(featuredLesson)}
                  >
                    {lessonFinished(featuredLesson)
                      ? "Review completed lesson"
                      : hasProgress(featuredLesson)
                        ? "Resume guided lesson"
                        : "Open guided lesson"}
                  </button>
                ) : (
                  <button
                    type="button"
                    className="action"
                    onClick={() => {
                      const citation =
                        featuredLesson.evidence.find(
                          (item) => item.side === "after",
                        ) ?? featuredLesson.evidence[0];
                      if (citation) setSelectedCitation(citation);
                    }}
                  >
                    Inspect lesson evidence
                  </button>
                )}
                <DepthSelect
                  label="Lesson summary depth"
                  value={activeDepth}
                  change={setLocalDepth}
                />
              </div>
            </section>
          )}

          {generationNote && (
            <p
              className={`learn-changes-status-note${generationNote.warn ? " is-warn" : ""}`}
              role={generationNote.warn ? "status" : undefined}
            >
              {generationNote.text}
            </p>
          )}

          {data.stale_walkthroughs.length > 0 && (
            <div className="learn-changes-alert" role="status">
              <strong>Earlier walkthrough evidence changed</strong>
              <span>
                Re-check the current implementation for{" "}
                {data.stale_walkthroughs.map((item) => item.name).join(", ")}{" "}
                before relying on the earlier walkthrough.
              </span>
            </div>
          )}

          <fieldset
            className="learn-changes-filters"
            aria-label="Filter change summaries"
          >
            <legend className="sr-only">Filter change summaries</legend>
            {(
              [
                ["all", "All changes"],
                ["lessons", "With lessons"],
                ["concepts", "With concepts"],
                ["behavior", "Behavior & architecture"],
                ["tests", "Tests & support"],
              ] as const
            )
              .filter(([value]) => value === "all" || filterCounts[value] > 0)
              .map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  className="learn-changes-filter-btn"
                  aria-pressed={effectiveFilter === value}
                  onClick={() => setStudyFilter(value)}
                >
                  {label} ({filterCounts[value]})
                </button>
              ))}
          </fieldset>

          {visibleGroups.length === 0 ? (
            <div className="learn-changes-panel">
              <p className="learn-changes-status-note">
                No change groups match this filter. Switch back to All changes
                to review every summary in this comparison.
              </p>
              <div className="learn-changes-empty-actions">
                <button
                  type="button"
                  className="action"
                  onClick={() => setStudyFilter("all")}
                >
                  Show all changes
                </button>
              </div>
            </div>
          ) : (
            <ul className="learn-changes-list">
              {visibleGroups.map((group) => {
                const annotation: Annotation | undefined =
                  model?.annotations[group.id];
                const behavior = detectBehavior(group);
                const title = groupTitle(group, behavior);
                const summary =
                  annotation?.what_changed ||
                  (group.teaching &&
                    filterSummary(group.teaching, activeDepth)) ||
                  behavior?.after ||
                  groupMetadataSummary(group);
                const hasGroundedAnnotation = Boolean(annotation);
                const beforeText = annotation?.before || behavior?.before;
                const afterText = annotation?.after || behavior?.after;
                const citations = group.evidence.slice(0, 4);
                const files = Object.entries(group.paths).slice(0, 4);
                const routes = Object.entries(group.routes).flatMap(
                  ([kind, entries]) =>
                    entries.map(([path, method, route]) => ({
                      key: `${kind}:${path}:${method}:${route}`,
                      label: `${method} ${route} (${kind})`,
                    })),
                );

                return (
                  <li className="learn-changes-card" key={group.id}>
                    <div className="learn-changes-card-head">
                      <div>
                        <p className="learn-changes-kicker">
                          {KIND_LABELS[group.kind] ?? "Implementation changes"}
                        </p>
                        <h3>{title}</h3>
                      </div>
                      <div className="learn-changes-badges">
                        <span
                          className={`learn-changes-badge${hasGroundedAnnotation ? " is-grounded" : ""}`}
                        >
                          {hasGroundedAnnotation
                            ? "Grounded explanation"
                            : "Indexed source facts"}
                        </span>
                        {group.teaching && (
                          <span className="learn-changes-badge is-grounded">
                            Guided lesson
                          </span>
                        )}
                        {group.concepts.length > 0 && (
                          <span className="learn-changes-badge">
                            {group.concepts.length}{" "}
                            {group.concepts.length === 1
                              ? "concept"
                              : "concepts"}
                          </span>
                        )}
                      </div>
                    </div>

                    <p className="learn-changes-summary">{summary}</p>

                    {(beforeText || afterText) && (
                      <dl
                        className="learn-changes-contrast"
                        aria-label="Before and after summary"
                      >
                        {beforeText && (
                          <div>
                            <dt>Before</dt>
                            <dd>{beforeText}</dd>
                          </div>
                        )}
                        {afterText && (
                          <div>
                            <dt>After</dt>
                            <dd>{afterText}</dd>
                          </div>
                        )}
                      </dl>
                    )}

                    {annotation?.uncertainty && (
                      <p className="learn-changes-uncertainty">
                        <strong>Evidence gap:</strong> {annotation.uncertainty}
                      </p>
                    )}

                    {(annotation?.implementation ||
                      annotation?.significance ||
                      routes.length > 0 ||
                      group.dependency_changes > 0 ||
                      group.limitations.length > 0) && (
                      <details className="learn-changes-details">
                        <summary>
                          Implementation notes & evidence limits
                        </summary>
                        <div className="learn-changes-details-body">
                          {annotation?.implementation && (
                            <p>
                              <strong>Implementation:</strong>{" "}
                              {annotation.implementation}
                            </p>
                          )}
                          {annotation?.significance && (
                            <p>
                              <strong>Why it may matter:</strong>{" "}
                              {annotation.significance}
                            </p>
                          )}
                          {group.dependency_changes > 0 && (
                            <p>
                              {group.dependency_changes} indexed dependency{" "}
                              {group.dependency_changes === 1
                                ? "change"
                                : "changes"}
                              .
                            </p>
                          )}
                          {routes.map((route) => (
                            <p key={route.key}>{route.label}</p>
                          ))}
                          {[...new Set(group.limitations)].map((item) => (
                            <p key={item}>{item}</p>
                          ))}
                        </div>
                      </details>
                    )}

                    <div className="learn-changes-links-grid">
                      <div className="learn-changes-link-group">
                        <h4>Source evidence</h4>
                        <div className="learn-changes-chip-list">
                          {citations.length > 0
                            ? citations.map((citation) => (
                                <button
                                  key={citation.id}
                                  type="button"
                                  className="learn-changes-link-btn"
                                  title={citation.path}
                                  onClick={() => setSelectedCitation(citation)}
                                >
                                  <code>
                                    {fileBasename(citation.path)}:
                                    {citation.start_line}
                                  </code>
                                  <span className="learn-changes-side-tag">
                                    {citation.side === "before"
                                      ? "Before"
                                      : "After"}
                                  </span>
                                </button>
                              ))
                            : files.map(([path, status]) => {
                                const versionId = citationVersionForFile(
                                  status,
                                  data.baseline_id,
                                  data.target_id,
                                );
                                return (
                                  <button
                                    key={path}
                                    type="button"
                                    className="learn-changes-link-btn"
                                    title={path}
                                    disabled={!openSource || !versionId}
                                    onClick={() =>
                                      versionId &&
                                      openSource?.(path, 1, versionId)
                                    }
                                  >
                                    <code>{fileBasename(path)}</code>
                                    <span className="learn-changes-side-tag">
                                      {status}
                                    </span>
                                  </button>
                                );
                              })}
                          {openSource &&
                            files.length === 1 &&
                            citations.length > 0 &&
                            (() => {
                              const preferred =
                                citations.find(
                                  (item) => item.side === "after",
                                ) ?? citations[0];
                              return (
                                <button
                                  type="button"
                                  className="learn-changes-link-btn"
                                  onClick={() =>
                                    openSource(
                                      preferred.path,
                                      preferred.start_line,
                                      preferred.version_id,
                                    )
                                  }
                                >
                                  Open in source ↗
                                </button>
                              );
                            })()}
                        </div>
                      </div>

                      {(group.concepts.length > 0 ||
                        group.teaching ||
                        group.capabilities.length > 0) && (
                        <div className="learn-changes-link-group">
                          <h4>Related lessons & walkthroughs</h4>
                          <div className="learn-changes-chip-list">
                            {group.teaching && teach && (
                              <button
                                type="button"
                                className="learn-changes-link-btn"
                                onClick={() => {
                                  if (group.teaching) teach(group.teaching);
                                }}
                              >
                                {lessonFinished(group.teaching)
                                  ? "Review lesson"
                                  : hasProgress(group.teaching)
                                    ? "Resume lesson"
                                    : "Start lesson"}{" "}
                                ↗
                              </button>
                            )}
                            {group.concepts.map((concept) => {
                              const evidence = resolveConceptEvidence(
                                group,
                                concept,
                                groups,
                              );
                              return (
                                <button
                                  key={`${group.id}:${concept.id}:${concept.evidence_id}:${concept.line ?? ""}`}
                                  type="button"
                                  className="learn-changes-link-btn"
                                  disabled={!evidence}
                                  title={
                                    evidence
                                      ? `${evidence.path}:${concept.line ?? evidence.start_line}`
                                      : "No source evidence available for this concept"
                                  }
                                  onClick={() =>
                                    openConceptFromGroup(group, concept)
                                  }
                                >
                                  Study {concept.name}
                                </button>
                              );
                            })}
                            {openCapability &&
                              group.capabilities.slice(0, 2).map((cap) => {
                                const versionId =
                                  cap.side === "before"
                                    ? data.baseline_id
                                    : data.target_id;
                                if (!versionId) return null;
                                return (
                                  <button
                                    key={`${cap.side}:${cap.id}`}
                                    type="button"
                                    className="learn-changes-link-btn"
                                    onClick={() =>
                                      openCapability(versionId, cap.id)
                                    }
                                  >
                                    Explore {cap.responsibility}
                                  </button>
                                );
                              })}
                          </div>
                        </div>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}

          {allLimitations.length > 0 && (
            <details className="learn-changes-details">
              <summary>Coverage and limitations</summary>
              <div className="learn-changes-details-body">
                {allLimitations.map((item) => (
                  <p key={item}>{item}</p>
                ))}
              </div>
            </details>
          )}
        </>
      )}

      {activeCitation && (
        <SourcePreview
          root={comparison.root}
          citation={activeCitation}
          latestPublishedId={latestPublishedId}
          version={revisionById.get(activeCitation.version_id)}
          close={() => setSelectedCitation(undefined)}
        />
      )}
    </section>
  );
}

function RecentCommitList({
  root,
  versionId,
}: {
  root: string;
  versionId: string;
}) {
  const history = useQuery({
    queryKey: [`${root}/${versionId}/history`],
    queryFn: () =>
      api<{
        revisions: Array<{ sha: string; title: string; date: string | null }>;
      }>(`${root}/${versionId}/history`),
    retry: false,
    staleTime: 60_000,
  });

  if (history.isPending) {
    return (
      <p className="learn-changes-status-note" role="status">
        Loading recent Git commits…
      </p>
    );
  }
  if (history.isError || !history.data?.revisions.length) {
    return null;
  }
  return (
    <section aria-label="Recent Git commits">
      <h4 className="learn-changes-kicker">Recent Git commits</h4>
      <ul className="learn-changes-commits">
        {history.data.revisions.slice(0, 6).map((rev) => {
          const formattedDate = formatCommitDate(rev.date);
          return (
            <li key={rev.sha}>
              <span>
                <code>{rev.sha.slice(0, 8)}</code>
                <span>{rev.title}</span>
              </span>
              {rev.date && formattedDate && (
                <time dateTime={rev.date}>{formattedDate}</time>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

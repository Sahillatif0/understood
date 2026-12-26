"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, revisionLabel, type Version } from "./api";
import {
  type Annotation,
  type Capability,
  type Citation,
  changeGroupTitle,
  detectChangeBehavior,
  fileBasename,
  formatCommitDate,
  type ChangeGroup as Group,
  KIND_LABELS as kinds,
  matchesStudyFilter,
  type Patch,
  resolveEffectiveStudyFilter,
  type StudyFilter,
} from "./change-helpers";
import type { LessonFocus } from "./contextual-lesson";
import { FolderDiagram, fieldGuideAssets, GuideIcon } from "./field-guide";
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

type Comparison = {
  baseline_id: string | null;
  target_id: string;
  state: "first_use" | "no_change" | "staging_only" | "changes";
  groups: Group[];
  git_patches?: { staged: Patch[]; unstaged: Patch[] };
  limitations: string[];
  stale_walkthroughs: { id: string; name: string; path: string }[];
  generation: {
    status: string;
    cache_hit: boolean;
    annotations: Record<string, Annotation>;
    limitations: string[];
  };
};

function changeTitle(group: Group) {
  const behavior = changeBehavior(group);
  return changeGroupTitle(group, behavior);
}

function changeBehavior(group: Group) {
  return detectChangeBehavior(group);
}
export function useDevelopment(
  repositoryId: string,
  target: string,
  baseline: string,
  enabled = true,
) {
  const root = `/repositories/${repositoryId}/versions`;
  const key = ["development", repositoryId, target, baseline];
  const url = `${root}/${target}/development${baseline ? `?baseline=${baseline}` : ""}`;
  const query = useQuery({
    queryKey: key,
    queryFn: () => api<Comparison>(url),
    staleTime: Infinity,
    enabled,
  });
  return { ...query, key, url, root };
}

export function DevelopmentBrief({
  openDemoRules,
  repositoryId,
  current,
  latestPublishedId,
  snapshots,
  detailed,
  target,
  baseline,
  chooseTarget,
  chooseBaseline,
  showChanges,
  openCapability,
  openKnowledge,
  studyConcept,
  teach,
  depth,
  openSource,
  askSource,
}: {
  openDemoRules?: () => void;
  repositoryId: string;
  current: Version;
  latestPublishedId?: string;
  snapshots: Version[];
  detailed: boolean;
  target: string;
  baseline: string;
  chooseTarget: (id: string) => void;
  chooseBaseline: (id: string) => void;
  showChanges: () => void;
  openCapability: (version: string, id: string) => void;
  openKnowledge: () => void;
  studyConcept: (version: string, focus: LessonFocus) => void;
  teach: (lesson: FilterLesson) => void;
  depth: Depth;
  openSource?: (path: string, line: number, versionId?: string) => void;
  askSource?: (
    question: string,
    depth: Depth,
    source: { path: string; line: number },
    versionId: string,
  ) => void;
}) {
  const client = useQueryClient();
  const [citation, setCitation] = useState<Citation>();
  const [localDepth, setLocalDepth] = useState<Depth>();
  const [studyFilter, setStudyFilter] = useState<StudyFilter>("all");
  const activeDepth = localDepth ?? depth;
  const comparison = useDevelopment(repositoryId, target, baseline);
  const { root, key, url } = comparison;
  const generate = useMutation({
    mutationFn: ({ endpoint }: { endpoint: string; cacheKey: string[] }) =>
      api<Comparison>(endpoint, { method: "POST" }),
    onSuccess: (data, request) => client.setQueryData(request.cacheKey, data),
  });
  const data = comparison.data;
  const model = data?.generation;
  const options = [
    current,
    ...snapshots
      .filter((item) => item.id !== current.id)
      .sort((a, b) => b.published_at.localeCompare(a.published_at)),
  ];
  const selectedCitation =
    citation &&
    data &&
    [data.baseline_id, data.target_id].includes(citation.version_id)
      ? citation
      : undefined;
  const allGroups = data?.groups ?? [];
  const highlights = allGroups.filter((group) =>
    ["new", "modified", "removed", "architecture"].includes(group.kind),
  );
  const filterCounts: Record<StudyFilter, number> = {
    all: allGroups.length,
    lessons: allGroups.filter((group) => matchesStudyFilter(group, "lessons"))
      .length,
    concepts: allGroups.filter((group) => matchesStudyFilter(group, "concepts"))
      .length,
    behavior: allGroups.filter((group) => matchesStudyFilter(group, "behavior"))
      .length,
    tests: allGroups.filter((group) => matchesStudyFilter(group, "tests"))
      .length,
  };
  const effectiveFilter = resolveEffectiveStudyFilter(
    studyFilter,
    filterCounts,
  );
  const visibleDetailedGroups = allGroups.filter((group) =>
    matchesStudyFilter(group, effectiveFilter),
  );
  const groups = detailed
    ? visibleDetailedGroups
    : (highlights.length ? highlights : allGroups).slice(0, 3);
  const changedFileCount = new Set(
    allGroups.flatMap((group) => Object.keys(group.paths)),
  ).size;
  const lessonCount = filterCounts.lessons;
  const testGroupCount = allGroups.filter(
    (group) => group.kind === "tests",
  ).length;
  const totalConceptCount = new Set(
    allGroups.flatMap((group) => group.concepts.map((c) => c.id)),
  ).size;
  const conceptById = new Map<string, Group["concepts"][number]>();
  const currentEvidence = new Set(
    data?.groups.flatMap((group) =>
      group.evidence
        .filter((item) => item.side === "after")
        .map((item) => item.id),
    ),
  );
  for (const item of (data?.groups ?? []).flatMap((group) => group.concepts)) {
    const previous = conceptById.get(item.id);
    if (
      !previous ||
      (currentEvidence.has(item.evidence_id) &&
        !currentEvidence.has(previous.evidence_id))
    ) {
      conceptById.set(item.id, item);
    }
  }
  const concepts = [...conceptById.values()].slice(0, 5);
  const recommendation = highlights
    .flatMap((group) => group.capabilities)
    .find((item) => item.side === "after");
  const revision = (id: string | null | undefined) =>
    options.find((item) => item.id === id);
  const chosenTarget = revision(target);
  const chosenBaseline = revision(data?.baseline_id);
  const lead = groups[0];
  const lesson = data?.groups.find((group) => group.teaching)?.teaching;
  const annotation = lead && model?.annotations[lead.id];
  const leadBehavior = lead && changeBehavior(lead);
  const leadCitation =
    lead?.evidence.find(
      (item) =>
        item.side === "after" &&
        (!leadBehavior || item.path === leadBehavior.path),
    ) ?? lead?.evidence[0];
  const leadFiles = lead ? Object.keys(lead.paths) : [];
  const headline =
    annotation?.what_changed.replace(/\.$/, "") ??
    leadBehavior?.title ??
    (lead?.title === "Other implementation changes" &&
    leadFiles.length === 1 ? (
      <>
        Changes in <em>{leadFiles[0].split("/").at(-1)}</em>
      </>
    ) : lead ? (
      changeTitle(lead)
    ) : (
      "Changes"
    ));
  const indexedDay = chosenTarget
    ? new Intl.DateTimeFormat("en-US", {
        dateStyle: "medium",
        timeZone: "UTC",
      }).format(new Date(chosenTarget.published_at))
    : "";
  function learn(item: Group["concepts"][number]) {
    const evidence = data?.groups
      .flatMap((group) => group.evidence)
      .find((entry) => entry.id === item.evidence_id);
    if (evidence)
      studyConcept(evidence.version_id, {
        id: item.id,
        path: evidence.path,
        line: item.line ?? evidence.start_line,
      });
  }
  function metadata(group: Group) {
    const symbols = Object.entries(group.symbols).flatMap(([kind, entries]) =>
      entries.map(([, name]) => ({ kind, name })),
    );
    if (symbols.length === 1)
      return `${symbols[0].kind[0].toUpperCase()}${symbols[0].kind.slice(1)} ${symbols[0].name}.`;
    const files = Object.keys(group.paths);
    return files.length === 1 && symbols.length > 0
      ? `${symbols.length} changed symbols in ${files[0].split("/").at(-1)}.`
      : `${files.length} changed ${files.length === 1 ? "file" : "files"}.`;
  }

  const selectors = (
    <div className="fg-snapshot-controls">
      <span className="fg-compare-label">Compare</span>
      <label className="field">
        <span className="sr-only">Compare against</span>
        <select
          className="action"
          aria-label="Compare against"
          value={baseline}
          onChange={(event) => chooseBaseline(event.target.value)}
        >
          <option value="">
            {chosenBaseline && !baseline
              ? revisionLabel(chosenBaseline, true)
              : "Previous indexed snapshot"}
          </option>
          {options.map((item) => (
            <option key={item.id} value={item.id} disabled={item.id === target}>
              {revisionLabel(item, true)}
            </option>
          ))}
        </select>
        {chosenBaseline && (
          <small className="fg-selected-branch">
            {chosenBaseline.branch ?? "Detached HEAD"}
          </small>
        )}
      </label>
      <span className="fg-compare-arrow" aria-hidden="true">
        →
      </span>
      <label className="field">
        <span className="sr-only">Target snapshot</span>
        <select
          className="action"
          aria-label="Target snapshot"
          value={target}
          onChange={(event) => {
            const next = event.target.value;
            if (next === baseline) chooseBaseline("");
            chooseTarget(next);
          }}
        >
          {options.map((item) => (
            <option key={item.id} value={item.id}>
              {revisionLabel(item, true)}
            </option>
          ))}
        </select>
        {chosenTarget && (
          <small className="fg-selected-branch">
            {chosenTarget.branch ?? "Detached HEAD"}
          </small>
        )}
      </label>
      {data?.baseline_id && data.baseline_id !== target && (
        <button
          type="button"
          className="action fg-swap-snapshots"
          title="Swap baseline and target snapshots"
          onClick={() => {
            const previousBaseline = data.baseline_id;
            if (!previousBaseline) return;
            chooseBaseline(target);
            chooseTarget(previousBaseline);
          }}
        >
          ⇄ Swap
        </button>
      )}
    </div>
  );
  return (
    <section
      className={
        detailed ? "fg-development fg-comparison" : "fg-development fg-briefing"
      }
    >
      {!detailed && lesson && !lessonFinished(lesson) && (
        <section className="fg-editorial-entry">
          <p className="fg-kicker">Learn from this change</p>
          <h2>{lesson.title}</h2>
          <FilterContrast lesson={lesson} />
          <button
            type="button"
            className="action fg-primary"
            onClick={() => teach(lesson)}
          >
            {hasProgress(lesson)
              ? "Resume guided lesson"
              : "Open guided lesson"}
          </button>
          <details className="fg-teaching-check">
            <summary>Read the rule in more detail</summary>
            <DepthSelect
              label="Briefing depth"
              value={localDepth ?? depth}
              change={setLocalDepth}
            />
            <p>{filterSummary(lesson, localDepth ?? depth)}</p>
          </details>
        </section>
      )}
      {detailed ? (
        <>
          <div className="fg-change-intro">
            <h1 tabIndex={-1}>{headline}</h1>
            {lesson && (
              <>
                <FilterContrast lesson={lesson} />
                <button
                  type="button"
                  className="action"
                  onClick={() => teach(lesson)}
                >
                  Compare rules in a lesson
                </button>
                <details className="fg-teaching-check">
                  <summary>Read the rule in more detail</summary>
                  <DepthSelect
                    label="Comparison depth"
                    value={localDepth ?? depth}
                    change={setLocalDepth}
                  />
                  <p>{filterSummary(lesson, localDepth ?? depth)}</p>
                </details>
              </>
            )}
            {(annotation?.significance || !lead?.teaching) && (
              <p>
                {annotation?.significance ||
                  leadBehavior?.after ||
                  (lead
                    ? metadata(lead)
                    : "Compare two revisions to see what changed in the code.")}
              </p>
            )}
          </div>
          {(!openDemoRules || data?.state !== "first_use") && selectors}
          {!openDemoRules && data?.state !== "first_use" && (
            <details className="fg-commit-picker-details">
              <summary>Index another commit to compare</summary>
              <FirstUseCommitHistory
                repositoryId={repositoryId}
                base={root}
                versionId={target}
                indexedShas={new Set(options.map((item) => item.commit_sha))}
                onIndexed={(versionId) => {
                  if (versionId && versionId !== target) {
                    chooseBaseline(versionId);
                  }
                }}
              />
            </details>
          )}
        </>
      ) : (
        <details className="fg-brief-compare">
          <summary>
            <span aria-hidden="true" />
            Snapshots{" "}
            <code>
              {chosenBaseline && revisionLabel(chosenBaseline)}
              {data?.baseline_id ? " → " : ""}
              {chosenTarget && revisionLabel(chosenTarget)}
            </code>
          </summary>
          {selectors}
        </details>
      )}
      {comparison.isPending && (
        <p role="status">Comparing indexed snapshots…</p>
      )}
      {comparison.error && (
        <div role="alert" className="fg-change-error">
          <p className="text-warn">{comparison.error.message}</p>
          <button
            type="button"
            className="action mt-2"
            onClick={() => {
              void comparison.refetch();
            }}
          >
            Retry
          </button>
        </div>
      )}
      {data?.state === "first_use" && openDemoRules && (
        <div className="space-y-3">
          <p>
            To compare the two demo revisions, load the sample rules and index
            the update in Tracked Rules.
          </p>
          <button type="button" className="action fg-primary" onClick={openDemoRules}>
            Review sample rules
          </button>
        </div>
      )}
      {data?.state === "first_use" && !openDemoRules && (
        <div className="space-y-3">
          <p>
            Only one revision is indexed so far.{" "}
            {detailed
              ? "Choose an earlier commit below to compare it with this revision."
              : "Open Changes to index an earlier commit."}
          </p>
          {detailed && (
            <FirstUseCommitHistory
              repositoryId={repositoryId}
              base={root}
              versionId={target}
              indexedShas={new Set(options.map((item) => item.commit_sha))}
              onIndexed={(versionId) => {
                if (versionId && versionId !== target) {
                  chooseBaseline(versionId);
                }
              }}
            />
          )}
        </div>
      )}
      {data?.state === "no_change" && (
        <p>
          The selected snapshots have the same indexed source. There are no
          behavior changes to explain.
        </p>
      )}
      {data?.state === "staging_only" && (
        <section className="space-y-2">
          <h2 className="font-semibold">Staging-only change</h2>
          <p>
            The staged patch changed. Indexed source and observed implementation
            are unchanged.
          </p>
          {detailed &&
            (["staged", "unstaged"] as const).map((side) => (
              <details key={side}>
                <summary className="cursor-pointer">
                  {side === "staged"
                    ? "Target staged patch"
                    : "Target unstaged patch"}
                </summary>
                {(data.git_patches?.[side] ?? []).map((patch) => (
                  <pre className="my-2 overflow-auto text-xs" key={patch.path}>
                    {patch.text}
                  </pre>
                ))}
              </details>
            ))}
        </section>
      )}
      {data?.state === "changes" && (
        <>
          {detailed && (
            <div className="fg-change-overview">
              <ul
                className="fg-change-metrics"
                aria-label="Comparison overview"
              >
                <li>
                  <strong>{allGroups.length}</strong>
                  <span>Groups</span>
                </li>
                <li>
                  <strong>{changedFileCount}</strong>
                  <span>Files</span>
                </li>
                <li>
                  <strong>{totalConceptCount}</strong>
                  <span>Concepts</span>
                </li>
                <li>
                  <strong>{lessonCount}</strong>
                  <span>Lessons</span>
                </li>
                <li>
                  <strong>{testGroupCount}</strong>
                  <span>Tests</span>
                </li>
              </ul>
              <div className="fg-change-toolbar">
                <fieldset
                  className="fg-change-filters"
                  aria-label="Filter changes"
                >
                  <legend className="sr-only">Filter changes</legend>
                  {(
                    [
                      ["all", "All"],
                      ["behavior", "Behavior"],
                      ["lessons", "Lessons"],
                      ["concepts", "Concepts"],
                      ["tests", "Tests & support"],
                    ] as const
                  )
                    .filter(
                      ([value]) => value === "all" || filterCounts[value] > 0,
                    )
                    .map(([value, label]) => (
                      <button
                        key={value}
                        type="button"
                        className={
                          effectiveFilter === value
                            ? "action fg-primary"
                            : "action"
                        }
                        aria-pressed={effectiveFilter === value}
                        onClick={() => setStudyFilter(value)}
                      >
                        {label} ({filterCounts[value]})
                      </button>
                    ))}
                </fieldset>
                <DepthSelect
                  label="Depth"
                  value={activeDepth}
                  change={setLocalDepth}
                />
              </div>
            </div>
          )}
          <div className="fg-generation-row">
            <h2 className="sr-only">
              {detailed ? "Functional changes" : "Worth understanding today"}
            </h2>
            {detailed &&
              highlights.length > 0 &&
              model &&
              !model.cache_hit &&
              ["not_requested", "failed"].includes(model.status) && (
                <button
                  type="button"
                  className="action"
                  disabled={generate.isPending}
                  onClick={() =>
                    generate.mutate({ endpoint: url, cacheKey: key })
                  }
                >
                  {generate.isPending ? "Generating…" : "Explain changes"}
                </button>
              )}
          </div>
          {model?.status === "unavailable" && (
            <p className="fg-generation-state">
              AI explanations are unavailable for this comparison.
            </p>
          )}
          {model?.cache_hit && (
            <p className="text-sm text-muted">
              Saved {model.status === "partial" ? "partial " : ""}explanations
            </p>
          )}
          {!model?.cache_hit && model?.status === "partial" && (
            <p role="status" className="text-sm text-muted">
              Partial explanation · see remaining evidence gaps.
            </p>
          )}
          {model?.status === "failed" && (
            <p role="status" className="text-sm text-warn">
              Explanation generation failed. Indexed changes are still
              available.
            </p>
          )}
          {generate.error && (
            <p className="text-warn" role="alert">
              {generate.error.message}
            </p>
          )}
          {model?.limitations.map((item) => (
            <p key={item} className="text-sm text-muted">
              {item}
            </p>
          ))}
          {detailed ? (
            <div className="fg-change-layout">
              <div className="fg-change-story">
                {groups.map((group, index) => {
                  const annotation = model?.annotations[group.id];
                  return (
                    <section
                      className="fg-change-group"
                      id={`change-group-${group.id}`}
                      key={group.id}
                    >
                      {index === 0 && indexedDay && (
                        <time className="fg-change-date">{indexedDay}</time>
                      )}
                      <p className="fg-kicker">
                        {kinds[group.kind] ?? "Implementation changes"}
                      </p>
                      <h3>{changeTitle(group)}</h3>
                      <p>{annotation?.what_changed ?? metadata(group)}</p>
                      <GroupDetail
                        group={group}
                        annotation={annotation}
                        illustration={index === 0}
                        beforeRevision={revision(data.baseline_id)}
                        afterRevision={chosenTarget}
                        onCitation={setCitation}
                        openCapability={(item) => {
                          const version =
                            item.side === "before"
                              ? data.baseline_id
                              : data.target_id;
                          if (version) openCapability(version, item.id);
                        }}
                        openSource={openSource}
                        askSource={askSource}
                        activeDepth={activeDepth}
                      />
                    </section>
                  );
                })}
                {options.filter((item) => item.id !== target).length > 0 && (
                  <section className="fg-related">
                    <h3>Compare with another baseline</h3>
                    <div>
                      {options
                        .filter((item) => item.id !== target)
                        .slice(0, 3)
                        .map((item) => {
                          const isActive = item.id === data.baseline_id;
                          return (
                            <button
                              type="button"
                              className={
                                isActive ? "action fg-primary" : "action"
                              }
                              aria-pressed={isActive}
                              key={item.id}
                              onClick={() => chooseBaseline(item.id)}
                            >
                              {revisionLabel(item, true)}
                            </button>
                          );
                        })}
                    </div>
                  </section>
                )}
              </div>
              <aside className="fg-evidence" aria-label="Change evidence">
                {groups.length > 1 && (
                  <section aria-label="Jump to change group">
                    <h2>
                      <GuideIcon name="Changes" /> On this page
                    </h2>
                    <div className="fg-rail-outline">
                      {groups.map((item) => (
                        <a
                          key={item.id}
                          className="fg-rail-link"
                          href={`#change-group-${item.id}`}
                        >
                          {changeTitle(item)}
                        </a>
                      ))}
                    </div>
                  </section>
                )}
                {(() => {
                  const allCapabilities = Array.from(
                    new Map(
                      groups
                        .flatMap((group) => group.capabilities)
                        .map((item) => [`${item.side}-${item.id}`, item]),
                    ).values(),
                  );
                  const allFiles = Array.from(
                    new Map(
                      groups.flatMap((group) => Object.entries(group.paths)),
                    ).entries(),
                  );
                  const hiddenFiles = Math.max(0, allFiles.length - 8);
                  return (
                    <section>
                      <h2>
                        <GuideIcon name="Understand" />{" "}
                        {allCapabilities.length
                          ? "Affected capabilities"
                          : "Changed files"}
                      </h2>
                      {allCapabilities.map((item) => (
                        <button
                          className="fg-rail-link"
                          type="button"
                          key={`${item.side}-${item.id}`}
                          onClick={() => {
                            const version =
                              item.side === "before"
                                ? data.baseline_id
                                : data.target_id;
                            if (version) openCapability(version, item.id);
                          }}
                        >
                          {item.responsibility}
                        </button>
                      ))}
                      {allFiles.slice(0, 8).map(([path, status]) => (
                        <div className="fg-rail-file" key={path}>
                          <code>{path}</code>
                          <span>{status}</span>
                        </div>
                      ))}
                      {hiddenFiles > 0 && (
                        <p className="text-xs text-muted">
                          +{hiddenFiles} more changed{" "}
                          {hiddenFiles === 1 ? "file" : "files"}
                        </p>
                      )}
                    </section>
                  );
                })()}
                <section>
                  <h2>
                    <GuideIcon name="Knowledge" /> Engineering concepts
                  </h2>
                  {concepts.length ? (
                    <div className="fg-rail-concepts">
                      {concepts.map((item) => (
                        <button
                          type="button"
                          className="fg-rail-link"
                          key={item.id}
                          onClick={() => learn(item)}
                        >
                          {item.name} <span aria-hidden="true">↗</span>
                        </button>
                      ))}
                      {/* biome-ignore lint/performance/noImgElement: local supplied illustration */}
                      <img
                        src={`${fieldGuideAssets}/illustrations/concept-cubes.svg`}
                        alt=""
                      />
                    </div>
                  ) : (
                    <p>No connected concept in this comparison.</p>
                  )}
                  {data?.target_id === current.id && concepts.length > 0 && (
                    <button
                      type="button"
                      className="action mt-2"
                      onClick={openKnowledge}
                    >
                      Explore concepts
                    </button>
                  )}
                </section>
                <section>
                  <h2>
                    <GuideIcon name="Changes" /> Test evidence
                  </h2>
                  {(() => {
                    const testEvidence = groups
                      .filter((item) => item.kind === "tests")
                      .flatMap((item) => item.evidence)
                      .slice(0, 4);
                    return testEvidence.length > 0 ? (
                      testEvidence.map((item) => (
                        <button
                          type="button"
                          className="fg-rail-link"
                          key={item.id}
                          onClick={() => setCitation(item)}
                        >
                          <span title={item.path}>
                            {item.path.split("/").at(-1)}:{item.start_line}
                          </span>
                          <small>
                            {item.side === "before" ? "Before" : "After"}
                          </small>
                        </button>
                      ))
                    ) : (
                      <p>No test files changed in this comparison.</p>
                    );
                  })()}
                </section>
              </aside>
            </div>
          ) : (
            lead && (
              <>
                <section className="fg-today-feature">
                  <div>
                    <p className="fg-kicker">{kinds[lead.kind]}</p>
                    <h2>{headline}</h2>
                    <p>
                      {annotation?.significance ||
                        (lead.teaching &&
                          filterSummary(lead.teaching, "simple")) ||
                        leadBehavior?.after ||
                        metadata(lead)}
                    </p>
                    <button
                      type="button"
                      className="action fg-primary"
                      onClick={showChanges}
                    >
                      Read the change <span aria-hidden="true">↗</span>
                    </button>
                    {leadCitation && (
                      <button
                        type="button"
                        className="fg-source-link"
                        onClick={() => setCitation(leadCitation)}
                      >
                        View change evidence ↗
                      </button>
                    )}
                  </div>
                  <FolderDiagram
                    paths={
                      leadBehavior
                        ? [leadBehavior.path]
                        : Object.keys(lead.paths)
                    }
                    label="Source in this change"
                    showPath
                  />
                </section>
                <div className="fg-today-columns">
                  <section>
                    <h2>Development log</h2>
                    <div className="fg-today-timeline">
                      {[
                        ...groups,
                        ...data.groups.filter(
                          (item) =>
                            item.kind === "tests" && !groups.includes(item),
                        ),
                      ]
                        .slice(0, 3)
                        .map((item) => (
                          <div key={item.id}>
                            <span className="fg-timeline-dot" />
                            {item === lead && chosenTarget && (
                              <time dateTime={chosenTarget.published_at}>
                                {indexedDay}
                              </time>
                            )}
                            <button type="button" onClick={showChanges}>
                              {changeTitle(item)}
                            </button>
                            <p>
                              {model?.annotations[item.id]?.what_changed ||
                                metadata(item)}
                            </p>
                          </div>
                        ))}
                    </div>
                  </section>
                  <section>
                    <h2>Learn from this change</h2>
                    {concepts.map((item) => (
                      <button
                        type="button"
                        className="fg-learn-row"
                        key={item.id}
                        onClick={() => learn(item)}
                      >
                        <GuideIcon name="Knowledge" />
                        {item.name}
                        <span aria-hidden="true">↗</span>
                      </button>
                    ))}
                    {!concepts.length && (
                      <p>No concepts linked to this comparison.</p>
                    )}
                  </section>
                </div>
              </>
            )
          )}
        </>
      )}
      {data && data.stale_walkthroughs.length > 0 && (
        <p className="text-sm text-muted">
          Earlier walkthrough evidence changed for{" "}
          {data.stale_walkthroughs.map((item) => item.name).join(", ")}. Review
          the current implementation before relying on the earlier explanation.
        </p>
      )}
      {!detailed && data && recommendation && (
        <button
          type="button"
          className="action"
          onClick={() => openCapability(data.target_id, recommendation.id)}
        >
          Explore {recommendation.responsibility}
        </button>
      )}
      {selectedCitation && (
        <SourcePreview
          root={root}
          citation={selectedCitation}
          latestPublishedId={latestPublishedId}
          version={revision(selectedCitation.version_id)}
          close={() => setCitation(undefined)}
        />
      )}
    </section>
  );
}

function GroupDetail({
  group,
  annotation,
  illustration,
  beforeRevision,
  afterRevision,
  onCitation,
  openCapability,
  openSource,
  askSource,
  activeDepth,
}: {
  group: Group;
  annotation?: Annotation;
  illustration: boolean;
  beforeRevision?: Version;
  afterRevision?: Version;
  onCitation: (citation: Citation) => void;
  openCapability: (capability: Capability) => void;
  openSource?: (path: string, line: number, versionId?: string) => void;
  askSource?: (
    question: string,
    depth: Depth,
    source: { path: string; line: number },
    versionId: string,
  ) => void;
  activeDepth: Depth;
}) {
  const behavior = changeBehavior(group);
  const [wrapSource, setWrapSource] = useState(true);
  return (
    <>
      <div className={illustration ? "fg-change-composition" : ""}>
        <div className="fg-diff-body">
          {group.evidence.length > 0 && (
            <button
              type="button"
              className="fg-wrap-source"
              aria-pressed={wrapSource}
              onClick={() => setWrapSource(!wrapSource)}
            >
              Wrap source lines
            </button>
          )}
          <div className="fg-before-after">
            {(["before", "after"] as const).map((side) => {
              const selected = annotation?.[`${side}_ids`];
              const version =
                side === "before" ? beforeRevision : afterRevision;
              const evidence = group.evidence.filter(
                (item) =>
                  item.side === side &&
                  (!selected || selected.includes(item.id)),
              );
              const excerpt =
                evidence.find((item) => item.path === behavior?.path) ??
                evidence[0];
              return (
                <section key={side} className="fg-code-note" data-side={side}>
                  <h4>
                    {side === "before" ? "Before" : "After"}{" "}
                    <code>{version && revisionLabel(version)}</code>
                  </h4>
                  {(annotation?.[side] || behavior?.[side]) && (
                    <p>{annotation?.[side] || behavior?.[side]}</p>
                  )}
                  {!evidence.length && (
                    <p className="text-sm text-muted">
                      No source excerpt in this snapshot for this group.
                    </p>
                  )}
                  {excerpt && (
                    <CodeEvidence
                      citation={excerpt}
                      diff={group.diffs[excerpt.path]?.text}
                      wrap={wrapSource}
                    />
                  )}
                  {evidence.slice(0, selected ? 6 : 4).map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      className="fg-source-link"
                      onClick={() => onCitation(item)}
                    >
                      {item.path}:{item.start_line}
                    </button>
                  ))}
                  {excerpt && (openSource || askSource) && (
                    <div className="fg-code-note-actions">
                      {openSource && (
                        <button
                          type="button"
                          className="fg-source-link"
                          onClick={() =>
                            openSource(
                              excerpt.path,
                              excerpt.start_line,
                              excerpt.version_id,
                            )
                          }
                        >
                          Open in source ↗
                        </button>
                      )}
                      {askSource && (
                        <button
                          type="button"
                          className="fg-source-link"
                          onClick={() =>
                            askSource(
                              `Explain the ${side} source for ${changeTitle(group)} in this snapshot. What can it establish?`,
                              activeDepth,
                              {
                                path: excerpt.path,
                                line: excerpt.start_line,
                              },
                              excerpt.version_id,
                            )
                          }
                        >
                          Ask about {side} source
                        </button>
                      )}
                    </div>
                  )}
                </section>
              );
            })}
          </div>
          {Object.keys(group.diffs).length > 0 && (
            <details
              className="fg-full-diff"
              open={activeDepth === "technical"}
            >
              <summary>
                {(() => {
                  const diffPaths = Object.keys(group.diffs);
                  const first = diffPaths[0]
                    ? fileBasename(diffPaths[0])
                    : undefined;
                  return (
                    <>
                      See full {diffPaths.length === 1 ? "diff" : "diffs"}{" "}
                      <code>{first}</code>
                      {diffPaths.length > 1 && ` +${diffPaths.length - 1} more`}
                    </>
                  );
                })()}
              </summary>
              {Object.entries(group.diffs).map(([path, diff]) => (
                <div className="my-2" key={path}>
                  <p className="text-sm">
                    {path}
                    {diff.truncated ? " · truncated" : ""}
                  </p>
                  <DiffBlock text={diff.text} />
                </div>
              ))}
            </details>
          )}
        </div>
        {illustration && (
          <FolderDiagram
            paths={Object.keys(group.paths)}
            label="Changed source"
          />
        )}
      </div>
      <section className="fg-impact">
        <h3>Impact</h3>
        {annotation && (
          <div className="space-y-2">
            <p>
              <strong>Implementation</strong> {annotation.implementation}
            </p>
            {annotation.significance && (
              <p>
                <strong>Why it may matter</strong> {annotation.significance}
              </p>
            )}
            {annotation.uncertainty && (
              <p className="text-muted">
                <strong>Unresolved</strong> {annotation.uncertainty}
              </p>
            )}
          </div>
        )}
        {Object.entries(group.routes).flatMap(([kind, routes]) =>
          routes.map(([path, method, route]) => (
            <p
              key={JSON.stringify([kind, path, method, route])}
              className="text-sm text-muted"
            >
              {method} {route} · {kind}
            </p>
          )),
        )}
        {group.dependency_changes > 0 && (
          <p className="text-sm text-muted">
            {group.dependency_changes} indexed dependency changes
          </p>
        )}
        {group.limitations.map((item) => (
          <p key={item} className="text-sm text-muted">
            {item}
          </p>
        ))}
        {group.capabilities.map((item) => (
          <button
            key={`${item.side}-${item.id}`}
            type="button"
            className="action mr-2"
            onClick={() => openCapability(item)}
          >
            {item.side === "before" ? "Earlier" : "Current"} ·{" "}
            {item.responsibility}
          </button>
        ))}
        {!annotation &&
          !group.capabilities.length &&
          !group.dependency_changes && (
            <p>No further impact established in indexed evidence.</p>
          )}
      </section>
    </>
  );
}

function DiffBlock({ text }: { text: string }) {
  const seen = new Map<string, number>();
  const lines = text
    .trimEnd()
    .split("\n")
    .map((line) => {
      const count = (seen.get(line) ?? 0) + 1;
      seen.set(line, count);
      const kind =
        line.startsWith("+") && !line.startsWith("+++")
          ? "add"
          : line.startsWith("-") && !line.startsWith("---")
            ? "del"
            : line.startsWith("@@")
              ? "hunk"
              : line.startsWith("+++") || line.startsWith("---")
                ? "meta"
                : "ctx";
      return { key: `${count}:${line}`, line, kind };
    });
  return (
    // biome-ignore lint/a11y/noNoninteractiveTabindex: keyboard access to the scrollable diff
    <pre tabIndex={0} className="fg-diff-lines max-h-80 overflow-auto text-xs">
      {lines.map(({ key, line, kind }) => (
        <span key={key} className="fg-diff-line" data-kind={kind}>
          {line || " "}
        </span>
      ))}
    </pre>
  );
}

function CodeEvidence({
  citation,
  diff,
  wrap,
}: {
  citation: Citation;
  diff?: string;
  wrap: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const markers = new Set<number>();
  let oldLine = 0;
  let newLine = 0;
  for (const line of diff?.split("\n") ?? []) {
    const hunk = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(line);
    if (hunk) {
      oldLine = Number(hunk[1]);
      newLine = Number(hunk[2]);
    } else if (line.startsWith("+") && !line.startsWith("+++")) {
      if (citation.side === "after") markers.add(newLine);
      newLine++;
    } else if (line.startsWith("-") && !line.startsWith("---")) {
      if (citation.side === "before") markers.add(oldLine);
      oldLine++;
    } else if (line.startsWith(" ")) {
      oldLine++;
      newLine++;
    }
  }
  const rows = citation.content.trimEnd().split("\n");
  const first = rows.findIndex((_, index) =>
    markers.has(index + citation.start_line),
  );
  const hasDiffOverlap = !diff || first >= 0;
  const start = expanded ? 0 : Math.max(0, first - 1);
  const visibleRows = expanded ? rows : rows.slice(start, start + 7);
  const canExpand = rows.length > 7;
  return (
    <div>
      {!hasDiffOverlap && (
        <p className="text-xs text-muted">
          No diff hunk overlaps this excerpt; showing top of citation.
        </p>
      )}
      {/* biome-ignore lint/a11y/noNoninteractiveTabindex: keyboard access to the scrollable source excerpt */}
      <pre className="fg-excerpt" data-wrap={wrap} tabIndex={0}>
        {visibleRows.map((text, index) => {
          const line = citation.start_line + start + index;
          return (
            <span key={line} data-changed={markers.has(line)}>
              <span aria-hidden="true">{line}</span>
              <code>{text || " "}</code>
            </span>
          );
        })}
      </pre>
      {canExpand && (
        <button
          type="button"
          className="fg-source-link"
          onClick={() => setExpanded((prev) => !prev)}
        >
          {expanded
            ? "Show compact excerpt (7 lines)"
            : `Show full excerpt (${rows.length} lines)`}
        </button>
      )}
    </div>
  );
}

function FirstUseCommitHistory({
  repositoryId,
  base,
  versionId,
  indexedShas,
  onIndexed,
}: {
  repositoryId: string;
  base: string;
  versionId: string;
  indexedShas: ReadonlySet<string>;
  onIndexed?: (newVersionId: string | null) => void;
}) {
  const client = useQueryClient();
  const [manualSha, setManualSha] = useState("");
  const [activeSha, setActiveSha] = useState<string | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [jobMessage, setJobMessage] = useState<string | null>(null);

  const history = useQuery({
    queryKey: [`${base}/${versionId}/history`],
    queryFn: () =>
      api<{
        revisions: Array<{ sha: string; title: string; date: string | null }>;
      }>(`${base}/${versionId}/history`),
    retry: false,
    staleTime: 60_000,
  });

  const jobQuery = useQuery({
    queryKey: ["ingestion-job", jobId],
    queryFn: () =>
      api<{
        id: string;
        status: string;
        stage: string;
        version_id: string | null;
        error_message: string | null;
      }>(`/ingestion-jobs/${jobId}`),
    enabled: Boolean(jobId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status === "succeeded" || status === "failed") return false;
      return 1500;
    },
  });

  const indexCommit = useMutation({
    mutationFn: (sha: string) =>
      api<{ repository_id: string; job_id: string }>(
        `/repositories/${repositoryId}/reindex`,
        {
          method: "POST",
          body: JSON.stringify({ ref: sha }),
        },
      ),
    onMutate: (sha) => {
      setActiveSha(sha);
      setJobMessage(null);
    },
    onSuccess: (result) => {
      setJobId(result.job_id);
      setManualSha("");
    },
    onError: (err) => {
      setActiveSha(null);
      setJobMessage(
        err instanceof Error ? err.message : "Could not queue commit indexing.",
      );
    },
  });

  const jobStatus = jobQuery.data?.status;
  useEffect(() => {
    if (!jobId) return;
    if (jobStatus === "succeeded") {
      const newVersionId = jobQuery.data?.version_id ?? null;
      setJobId(null);
      setActiveSha(null);
      setJobMessage("Commit indexed. Refreshing snapshots…");
      void client.invalidateQueries({ queryKey: ["repositories"] });
      void client.invalidateQueries({
        queryKey: [`/repositories/${repositoryId}`],
      });
      onIndexed?.(newVersionId);
    } else if (jobStatus === "failed") {
      const errorText = jobQuery.data?.error_message ?? "Indexing failed.";
      setJobId(null);
      setActiveSha(null);
      setJobMessage(errorText);
    }
  }, [
    client,
    jobId,
    jobQuery.data?.error_message,
    jobQuery.data?.version_id,
    jobStatus,
    onIndexed,
    repositoryId,
  ]);

  const busy = indexCommit.isPending || Boolean(jobId);

  return (
    <section className="fg-commit-picker" aria-label="Choose a commit to index">
      <div className="fg-commit-picker-head">
        <h2 className="text-sm font-semibold">Choose a commit to index</h2>
        <form
          className="fg-commit-sha-form"
          onSubmit={(event) => {
            event.preventDefault();
            const trimmed = manualSha.trim();
            if (trimmed && !/\s/.test(trimmed)) {
              indexCommit.mutate(trimmed);
            } else {
              setJobMessage("Enter a commit SHA, branch name, or tag.");
            }
          }}
        >
          <input
            type="text"
            className="action"
            value={manualSha}
            onChange={(event) => setManualSha(event.target.value)}
            placeholder="Paste commit SHA or branch…"
            aria-label="Commit SHA or branch to index"
            maxLength={200}
            disabled={busy}
          />
          <button
            type="submit"
            className="action"
            disabled={busy || !manualSha.trim()}
          >
            Index ref
          </button>
        </form>
      </div>
      {(busy || jobMessage) && (
        <p className="text-xs text-muted" role="status">
          {busy
            ? `Indexing commit ${activeSha ? activeSha.slice(0, 7) : ""} (${jobQuery.data?.stage ?? "queued"})…`
            : jobMessage}
        </p>
      )}
      {history.isPending && (
        <p className="text-xs text-muted" role="status">
          Loading recent Git commits…
        </p>
      )}
      {history.isError && (
        <p className="text-xs text-muted">
          Could not load recent commits automatically. You can still paste a
          40-character SHA above.
        </p>
      )}
      {history.data?.revisions.length ? (
        <ul className="fg-commit-list">
          {history.data.revisions.map((rev) => {
            const alreadyIndexed = indexedShas.has(rev.sha);
            return (
              <li key={rev.sha} className="fg-commit-row">
                <span className="fg-commit-meta">
                  <code className="text-accent">{rev.sha.slice(0, 8)}</code>
                  <span>{rev.title}</span>
                  {rev.date && formatCommitDate(rev.date) && (
                    <time className="text-muted" dateTime={rev.date}>
                      {formatCommitDate(rev.date)}
                    </time>
                  )}
                </span>
                {alreadyIndexed ? (
                  <span className="fg-commit-indexed">Indexed</span>
                ) : (
                  <button
                    type="button"
                    className="action"
                    disabled={busy}
                    onClick={() => indexCommit.mutate(rev.sha)}
                  >
                    {busy && activeSha === rev.sha
                      ? "Indexing…"
                      : "Index commit"}
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      ) : null}
    </section>
  );
}

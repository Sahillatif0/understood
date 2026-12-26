"use client";

import {
  type UseQueryResult,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, type Graph, revisionLabel, type Version } from "./api";
import type { LessonFocus } from "./contextual-lesson";
import { FieldTrace, type TraceCitation, type TraceStep } from "./field-trace";
import { GraphCanvas } from "./graph-canvas";
import { useConcepts } from "./knowledge";
import { CapabilityMap } from "./navigation-observations";
import { PersonalTeacher } from "./personal-teacher";
import { sweepDiscovery } from "./project-sweep";
import { SearchPanel } from "./search-panel";
import {
  connectedJourney,
  sourceBehavior,
  teachingObservation,
} from "./source-behavior";
import type { Depth } from "./teaching";
import { GuidedJourney, type JourneyStep } from "./teaching-journey";
import {
  type Evidence,
  Understanding as LegacyUnderstanding,
  type Project,
  SourceEvidence,
} from "./understand";
import { ProjectVisualDecisions } from "./visual-decision";

type Citation = TraceCitation;

// Documentation is presented as a project author's example, not a runtime trace.
export function documentedJourney(text: string) {
  const lines = text.split("\n");
  let inFence = false;
  for (let i = 0; i < lines.length; i++) {
    if (/^\s*(```|~~~)/.test(lines[i])) {
      inFence = !inFence;
      continue;
    }
    if (
      inFence ||
      !/^#{1,4}\s+.*\b(follow|workflow|journey|how it works)\b/i.test(lines[i])
    )
      continue;
    const steps: { text: string; line: number }[] = [];
    for (let j = i + 1; j < lines.length && !/^#{1,4}\s/.test(lines[j]); j++) {
      if (/^\s*(```|~~~)/.test(lines[j])) break;
      const match = lines[j].match(/^\s*(\d+)\.\s+(.+)/);
      if (!match) {
        if (steps.length) break;
        continue;
      }
      if (Number(match[1]) !== steps.length + 1) break;
      const plain = match[2]
        .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
        .replace(/[*`]/g, "");
      steps.push({ text: plain, line: j + 1 });
      if (steps.length === 6) break;
    }
    if (steps.length >= 2)
      return { title: lines[i].replace(/^#+\s*/, ""), steps };
  }
  return null;
}

function DocumentedWalkthrough({
  base,
  open,
}: {
  base: string;
  open: (path: string, line: number) => void;
}) {
  const readme = useQuery({
    queryKey: [base, "documented-walkthrough"],
    queryFn: async () => {
      const file = await api<{ id: string }>(`${base}/file-at?path=README.md`);
      return api<{ text: string }>(
        `${base}/files/${file.id}?start=1&lines=400`,
      );
    },
    retry: false,
  });
  const journey = readme.data && documentedJourney(readme.data.text);
  const caution = readme.data?.text
    .split("\n")
    .map((line, index) => ({ line, index }))
    .find(
      ({ line }) =>
        /^>\s/.test(line) &&
        /\b(prototype|simulat(?:ed|ion)|mock)\b/i.test(line),
    );
  if (!journey) return null;
  return (
    <section
      className="fg-lesson-reading space-y-4"
      aria-label="A journey from the project guide"
    >
      <h2>A journey through the project</h2>
      <p>
        The project guide describes this example. It is documentation, so the
        actual behavior may differ.
      </p>
      {caution && (
        <p>
          {caution.line.replace(/^>\s*/, "").replace(/[*`]/g, "")}{" "}
          <button
            type="button"
            className="fg-source-link"
            onClick={() => open("README.md", caution.index + 1)}
          >
            Read this note in the project guide
          </button>
        </p>
      )}
      <h3>{journey.title}</h3>
      <ol className="list-decimal space-y-4 pl-6">
        {journey.steps.map((step) => (
          <li key={step.line}>
            <p>{step.text}</p>
            <button
              type="button"
              className="fg-source-link"
              onClick={() => open("README.md", step.line)}
            >
              Read this step in the project guide
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}

type Feature = {
  id: string;
  name: string;
  description: string;
  component_ids: string[];
  evidence_ids: string[];
  trace_target: string | null;
  trace_choices: string[];
  entry_point_symbol_ids?: string[];
  unresolved_boundaries: string[];
  annotation: {
    status: "annotated" | "insufficient_evidence";
    technical_explanation: string;
    limitations: string[];
    evidence_ids: string[];
  } | null;
};
type Component = {
  id: string;
  responsibility: string;
  member_files: string[];
  languages: string[];
  evidence_ids: string[];
};
type Relationship = {
  id: string;
  source_id: string;
  target_id: string | null;
  status: string;
  detail: string;
  evidence_ids: string[];
};
type Proposal = {
  id: string;
  name: string;
  workflow: string;
  teaching_subject: string;
  evidence_ids: string[];
  limitation: string;
};
type Artifact = {
  scope?: string;
  interpretation?: {
    status: string;
    cached?: boolean;
    usage?: { requests?: number };
    coverage?: {
      selected_files: number;
      indexed_files: number;
      selected_excerpts: number;
      batch: number;
      batches: number;
      paths: string[];
    };
    data?: {
      purpose: string;
      purpose_evidence_ids: string[];
      proposals: Proposal[];
      groups: { proposal_id: string; behaviors: string[] }[];
    } | null;
  };
  evidence_hash?: string;
  generation_status: string;
  status: string;
  evidence: Citation[];
  limitations: string[];
  fact_layer: {
    facts: {
      id: string;
      path: string;
      kind: string;
      route?: string;
      method?: string;
      symbol_id?: string;
    }[];
  };
  data: {
    project: {
      purpose: { text: string; evidence: Evidence } | null;
      documented_journey?: { steps: string[]; evidence: Evidence } | null;
      repository_summary: {
        file_count: number;
        languages: Record<string, number>;
        manifests: string[];
        entry_points: string[];
      };
      limitations: string[];
    };
    features: Feature[];
    architecture: { components: Component[]; relationships: Relationship[] };
  } | null;
};
type Claim = { text: string; evidence_ids: string[]; support: string };
type Walkthrough = {
  reuse_signature?: string;
  relationships?: {
    source: string;
    target: string;
    kind: string;
    provenance: string;
    path?: string;
    line?: number;
    target_path?: string;
  }[];
  status: string;
  cache_hit: boolean;
  evidence: Citation[];
  limitations: string[];
  aspects: {
    id: string;
    description: string;
    kind: string;
    evidence_ids: string[];
  }[];
  data: {
    title: string;
    summary: Claim;
    steps: {
      id: string;
      title: string;
      simple_explanation: string;
      technical_explanation: string;
      why_it_matters: string;
      evidence_ids: string[];
      concepts: string[];
      support: string;
    }[];
    success_paths: Claim[];
    failure_paths: Claim[];
    engineering_decisions: Claim[];
    concepts: string[];
    coverage: {
      aspect_id: string;
      status: string;
      explanation: string;
      evidence_ids: string[];
    }[];
    limitations: string[];
  } | null;
};
type OpenSource = (path: string, line: number) => void;

function EvidenceLinks({
  evidence,
  ids,
  open,
}: {
  evidence: Citation[];
  ids?: string[];
  open: OpenSource;
}) {
  return (
    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-2">
      {evidence
        .filter((item) => !ids || ids.includes(item.id))
        .map((item) => (
          <button
            type="button"
            key={item.id}
            onClick={() => open(item.path, item.start_line)}
            className="break-all text-left font-mono text-xs text-accent underline"
          >
            {item.path}:{item.start_line}–{item.end_line}
            {item.symbol_name && ` · ${item.symbol_name}`}
          </button>
        ))}
    </div>
  );
}

function ProposedBehavior({
  base,
  item,
  evidence,
  open,
  subordinate = false,
  batch,
  scope,
}: {
  base: string;
  item: Proposal;
  evidence: Citation[];
  open: OpenSource;
  subordinate?: boolean;
  batch: number;
  scope: string;
}) {
  const supporting = evidence.filter((source) =>
    item.evidence_ids.includes(source.id),
  );
  const primary =
    supporting.find((source) => source.symbol_name) ?? supporting[0];
  const Title = subordinate ? "h4" : "h3";
  return (
    <section className="fg-journey">
      <Title>{item.name}</Title>
      <p>{item.workflow}</p>
      <p>{item.teaching_subject}</p>
      <p>Limit: {item.limitation}</p>
      <SearchPanel
        key={`${base}:${item.id}`}
        base={base}
        proposal={item.id}
        proposalBatch={batch}
        proposalScope={scope}
        open={open}
      />
      {primary && (
        <button
          type="button"
          className="action"
          onClick={() => open(primary.path, primary.start_line)}
        >
          Investigate technically
        </button>
      )}
      <details className="my-2">
        <summary>View supporting source</summary>
        <EvidenceLinks evidence={supporting} open={open} />
      </details>
    </section>
  );
}

function Limitations({ items }: { items: string[] }) {
  return (
    items.length > 0 && (
      <details className="rounded-lg border border-line p-3 text-sm text-muted">
        <summary className="cursor-pointer">
          Evidence limits ({new Set(items).size})
        </summary>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          {[...new Set(items)].map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </details>
    )
  );
}

function GuideReadError({
  resource,
  query,
}: {
  resource: string;
  query: Pick<UseQueryResult, "error" | "isFetching" | "refetch">;
}) {
  return (
    <div className="space-y-2">
      <p role="alert" className="text-warn">
        Could not load {resource}: {query.error?.message}
      </p>
      <button
        type="button"
        className="action"
        disabled={query.isFetching}
        onClick={() => void query.refetch()}
      >
        Retry {resource}
      </button>
    </div>
  );
}

export function CodeGuide({
  base,
  version,
  feature,
  select,
  open,
  legacy,
  studyConcept,
  defaultDepth = "simple",
}: {
  base: string;
  version: Version;
  feature?: string;
  select: (id?: string) => void;
  open: OpenSource;
  legacy?: Project;
  studyConcept: (focus: LessonFocus) => void;
  defaultDepth?: Depth;
}) {
  const path = `${base}/intelligence/project`;
  const [area, setArea] = useState({ base, batch: 0, scope: "" });
  const [guideView, setGuideView] = useState<
    "overview" | "explore" | "technical"
  >("overview");
  const stopDiscovery = useRef(false);
  const [sweepProgress, setSweepProgress] = useState<{
    base: string;
    scope: string;
    completed: number;
    total: number;
    requests: number;
    message: string;
  }>();
  useEffect(() => {
    const currentBase = base;
    return () => {
      if (currentBase) stopDiscovery.current = true;
    };
  }, [base]);
  const batch = area.base === base ? area.batch : 0;
  const scope = area.base === base ? area.scope : "";
  const queryKey = [path, scope, batch];
  const client = useQueryClient();
  const areas = useQuery({
    queryKey: [base, "source-areas"],
    queryFn: () =>
      api<{ areas: { path: string; files: number }[]; truncated: boolean }>(
        `${base}/intelligence/areas`,
      ),
    staleTime: Infinity,
  });
  const root = useQuery({
    queryKey: [path, "", 0],
    queryFn: () => api<Artifact>(`${path}?batch=0`),
    staleTime: Infinity,
  });
  const project = useQuery({
    queryKey,
    queryFn: () =>
      api<Artifact>(
        `${path}?${new URLSearchParams({ batch: String(batch), scope })}`,
      ),
    staleTime: Infinity,
  });
  const annotate = useMutation({
    mutationFn: () => api<Artifact>(`${path}?batch=0`, { method: "POST" }),
    onSuccess: (result) => client.setQueryData([path, "", 0], result),
  });
  const propose = useMutation({
    mutationFn: ({
      requestPath,
      sample,
      sampleScope,
    }: {
      requestPath: string;
      sample: number;
      sampleScope: string;
    }) =>
      api<Artifact>(
        `${requestPath}?${new URLSearchParams({ propose: "true", batch: String(sample), scope: sampleScope })}`,
        {
          method: "POST",
        },
      ),
    onSuccess: (result, request) =>
      client.setQueryData(
        [request.requestPath, request.sampleScope, request.sample],
        result,
      ),
  });
  const sweep = useMutation({
    retry: false,
    mutationFn: async ({
      requestPath,
      sampleScope,
      total,
      generate,
    }: {
      requestPath: string;
      sampleScope: string;
      total: number;
      generate: boolean;
    }) => {
      stopDiscovery.current = false;
      const query = (sample: number) =>
        new URLSearchParams({ batch: String(sample), scope: sampleScope });
      await sweepDiscovery<Artifact>({
        scope: sampleScope,
        total,
        generate,
        read: async (sample, fresh) =>
          (!fresh
            ? client.getQueryData<Artifact>([requestPath, sampleScope, sample])
            : undefined) ??
          (await api<Artifact>(`${requestPath}?${query(sample)}`)),
        analyze: async (sample) => {
          const params = query(sample);
          params.set("propose", "true");
          return api<Artifact>(`${requestPath}?${params}`, { method: "POST" });
        },
        save: (sample, result) =>
          client.setQueryData([requestPath, sampleScope, sample], result),
        stopped: () => stopDiscovery.current,
        progress: (state) =>
          setSweepProgress({ base, scope: sampleScope, ...state }),
      });
    },
  });
  if (root.isPending)
    return <p role="status">Reading indexed project evidence…</p>;
  if (root.error) return <GuideReadError resource="Code Guide" query={root} />;
  const artifact = root.data;
  const discovery = project.data;
  const sampleCount = discovery?.interpretation?.coverage?.batches ?? 0;
  if (!artifact?.data)
    return (
      <Limitations
        items={
          artifact?.limitations ?? ["No indexed project view is available."]
        }
      />
    );
  const { data, evidence } = artifact;
  const earlierSamples = client
    .getQueriesData<Artifact>({ queryKey: [path] })
    .flatMap(([key, value]) => {
      const priorScope = key[1];
      const index = key[2];
      if (
        typeof priorScope !== "string" ||
        typeof index !== "number" ||
        (index === batch && priorScope === scope) ||
        !value?.interpretation?.data
      )
        return [];
      return [
        {
          index,
          scope: priorScope,
          artifact: value,
          proposals: value.interpretation.data.proposals,
        },
      ];
    })
    .sort((a, b) => a.index - b.index);
  const selected = data.features.find((item) => item.id === feature);
  if (selected)
    return (
      <>
        <CapabilityPicker
          features={data.features}
          selected={selected.id}
          select={select}
        />
        <FeatureDetail
          key={selected.id}
          base={base}
          version={version}
          feature={selected}
          evidence={evidence}
          open={open}
          back={() => select()}
          studyConcept={studyConcept}
          architecture={data.architecture}
          defaultDepth={defaultDepth}
        />
      </>
    );
  if (feature && legacy?.features.some((item) => item.id === feature)) {
    return (
      <LegacyUnderstanding
        base={base}
        feature={feature}
        project={legacy}
        select={select}
      />
    );
  }
  const {
    purpose,
    documented_journey: journey,
    repository_summary: inventory,
  } = data.project;
  const projectStops: JourneyStep[] = [
    {
      id: "purpose",
      title: "Meet the project",
      simple:
        purpose?.text ??
        "The index does not establish the project's overall purpose. Start with a capability whose source is available.",
      detailed:
        purpose?.text ?? "No indexed documentation establishes the purpose.",
      technical:
        purpose?.text ?? "No purpose claim is available for this revision.",
      basis: purpose ? "Indexed source" : "Evidence incomplete",
      source: purpose
        ? { path: purpose.evidence.path, start_line: purpose.evidence.start }
        : undefined,
    },
  ];
  const exampleConnection = data.architecture.relationships.find(
    (item) => item.target_id && ["resolved", "inferred"].includes(item.status),
  );
  if (data.architecture.components.length)
    projectStops.push({
      id: "connections",
      title: "Find the working parts",
      simple:
        "The project has several working parts. Open the technical view to see what the available source connects, and where the connections are still unknown.",
      detailed: exampleConnection
        ? exampleConnection.detail
        : "The indexed components are available, but this guide cannot establish a connection between them.",
      technical: exampleConnection
        ? `${exampleConnection.status}: ${exampleConnection.detail}`
        : "See the architecture for unavailable or unresolved endpoints.",
      basis: "Static relationship",
      source: evidence.find((item) =>
        exampleConnection?.evidence_ids.includes(item.id),
      ),
    });
  if (journey) {
    for (const [index, step] of journey.steps.entries()) {
      projectStops.push({
        id: `workflow-${index}`,
        title: step.replace(/\s*\(.*$/, "").slice(0, 44),
        simple: step,
        detailed: step,
        technical: step,
        basis: "Documented workflow · not verified at runtime",
        source: {
          path: journey.evidence.path,
          start_line: journey.evidence.start,
        },
      });
    }
  }
  return (
    <div className="fg-understand-overview space-y-6">
      <div
        className="flex flex-wrap gap-2 border-b border-line pb-3"
        role="tablist"
        aria-label="Code Guide sections"
      >
        <button
          type="button"
          role="tab"
          aria-selected={guideView === "overview"}
          className={`action ${guideView === "overview" ? "fg-primary" : ""}`}
          onClick={() => setGuideView("overview")}
        >
          Overview &amp; Capabilities ({data.features.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={guideView === "explore"}
          className={`action ${guideView === "explore" ? "fg-primary" : ""}`}
          onClick={() => setGuideView("explore")}
        >
          Guided Exploration
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={guideView === "technical"}
          className={`action ${guideView === "technical" ? "fg-primary" : ""}`}
          onClick={() => setGuideView("technical")}
        >
          Technical &amp; Source
        </button>
      </div>
      {guideView === "explore" && (
        <div className="space-y-6">
          <ProjectVisualDecisions key={base} base={base} open={open} />
          <GuidedJourney
            title="Learn this project"
            id={`${base}:${artifact.evidence_hash ?? "project"}:workflow-1`}
            steps={projectStops}
            defaultDepth={defaultDepth}
            open={open}
            investigate={() => setGuideView("technical")}
          />
          <DocumentedWalkthrough base={base} open={open} />
          <section
            className="fg-project-notes space-y-4"
            aria-label="Explore what this project can do"
          >
            <h2>Explore what this project can do</h2>
            <p>
              Discover possible features from the indexed implementation, then
              choose one to learn how it works. The list may be incomplete, and
              each suggestion needs source review.
            </p>
            {areas.error && (
              <GuideReadError resource="project areas" query={areas} />
            )}
            {Boolean(areas.data?.areas.length) && (
              <label className="field">
                Part of the project
                <select
                  value={scope}
                  disabled={
                    propose.isPending || annotate.isPending || sweep.isPending
                  }
                  onChange={(event) =>
                    setArea({ base, scope: event.target.value, batch: 0 })
                  }
                >
                  <option value="">Whole project</option>
                  {areas.data?.areas.map((item) => (
                    <option key={item.path} value={item.path}>
                      {item.path} ({item.files} files)
                    </option>
                  ))}
                </select>
              </label>
            )}
            {areas.data?.truncated && (
              <p className="text-sm text-muted">
                Some indexed areas are not shown in this list.
              </p>
            )}
            {project.isPending && (
              <p role="status">Reading this part of the project…</p>
            )}
            {project.error && (
              <GuideReadError resource="this project area" query={project} />
            )}
            {discovery?.interpretation?.status === "unavailable" && (
              <p className="text-sm text-muted">
                Feature suggestions are unavailable for this source area. Check
                the provider, source-sharing settings and available request
                limits. You can still open indexed source and technical
                capabilities.
              </p>
            )}
            {discovery?.interpretation?.coverage && (
              <p className="text-sm text-muted">
                This look samples{" "}
                {discovery?.interpretation.coverage.selected_files} of{" "}
                {discovery?.interpretation.coverage.indexed_files} indexed
                files. It cannot list everything the project can do.
              </p>
            )}
            {discovery?.interpretation?.coverage &&
              discovery?.interpretation.coverage.batches > 1 && (
                <div>
                  <label className="field">
                    Explore another part of the source
                    <select
                      value={batch}
                      disabled={
                        propose.isPending ||
                        annotate.isPending ||
                        sweep.isPending
                      }
                      onChange={(event) =>
                        setArea({
                          base,
                          scope,
                          batch: Number(event.target.value),
                        })
                      }
                    >
                      {Array.from(
                        { length: discovery?.interpretation.coverage.batches },
                        (_, index) => `Source sample ${index + 1}`,
                      ).map((label, index) => (
                        <option value={index} key={label}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <p className="text-sm text-muted">
                    Choosing another sample does not start an AI request.
                  </p>
                  <details>
                    <summary>Files in this sample</summary>
                    <ul>
                      {discovery?.interpretation.coverage.paths.map((file) => (
                        <li key={file}>{file}</li>
                      ))}
                    </ul>
                  </details>
                </div>
              )}
            {discovery?.interpretation?.coverage &&
              discovery.interpretation.coverage.batches > 1 && (
                <div className="space-y-2">
                  <p className="text-sm text-muted">
                    Explore this area in up to{" "}
                    {discovery.interpretation.coverage.batches} AI requests.
                    Indexed excerpts are sent to your configured provider only
                    when you choose to start and sharing is allowed. You can
                    stop after the current request.
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      className="action primary"
                      disabled={
                        sweep.isPending ||
                        propose.isPending ||
                        annotate.isPending ||
                        discovery.interpretation.status === "unavailable"
                      }
                      onClick={() =>
                        sweep.mutate({
                          requestPath: path,
                          sampleScope: scope,
                          total: sampleCount,
                          generate: true,
                        })
                      }
                    >
                      Explore this area
                    </button>
                    <button
                      type="button"
                      className="action"
                      disabled={
                        sweep.isPending ||
                        propose.isPending ||
                        annotate.isPending
                      }
                      onClick={() =>
                        sweep.mutate({
                          requestPath: path,
                          sampleScope: scope,
                          total: sampleCount,
                          generate: false,
                        })
                      }
                    >
                      Open saved suggestions
                    </button>
                    {sweep.isPending && (
                      <button
                        type="button"
                        className="action"
                        onClick={() => {
                          stopDiscovery.current = true;
                        }}
                      >
                        Stop after this sample
                      </button>
                    )}
                  </div>
                  {sweepProgress?.base === base &&
                    sweepProgress.scope === scope && (
                      <p role="status" className="text-sm">
                        {sweepProgress.message} {sweepProgress.completed} of{" "}
                        {sweepProgress.total} samples · {sweepProgress.requests}{" "}
                        analysis requests.
                      </p>
                    )}
                  {sweep.error && (
                    <p role="alert" className="text-warn">
                      Could not finish reading this area. No automatic retry was
                      made. Your saved suggestions are still available.
                    </p>
                  )}
                </div>
              )}
            {discovery && !discovery.interpretation?.data && (
              <button
                type="button"
                className="action"
                disabled={propose.isPending || sweep.isPending}
                onClick={() =>
                  propose.mutate({
                    requestPath: path,
                    sample: batch,
                    sampleScope: scope,
                  })
                }
              >
                {propose.isPending
                  ? "Looking for features…"
                  : "Suggest features from source"}
              </button>
            )}
            {propose.error &&
              propose.variables?.requestPath === path &&
              propose.variables.sampleScope === scope &&
              propose.variables.sample === batch && (
                <p role="alert">{propose.error.message}</p>
              )}
            {!discovery?.interpretation?.data &&
              propose.isSuccess &&
              propose.variables?.requestPath === path &&
              propose.variables.sampleScope === scope &&
              propose.variables.sample === batch && (
                <p role="status">
                  Suggestions are{" "}
                  {discovery?.interpretation?.status ?? "unavailable"}.
                </p>
              )}
            {discovery?.interpretation?.data && (
              <>
                <p>
                  <strong>AI proposals · Review against source</strong>
                </p>
                {discovery?.interpretation.data.purpose && (
                  <>
                    <p>{discovery?.interpretation.data.purpose}</p>
                    <EvidenceLinks
                      evidence={discovery.evidence}
                      ids={discovery?.interpretation.data.purpose_evidence_ids}
                      open={open}
                    />
                  </>
                )}
                {discovery?.interpretation.data.groups.map((group) => {
                  const proposals =
                    discovery?.interpretation?.data?.proposals ?? [];
                  const item = proposals.find(
                    (proposal) => proposal.id === group.proposal_id,
                  );
                  if (!item) return null;
                  return (
                    <div key={item.id}>
                      <ProposedBehavior
                        base={base}
                        batch={batch}
                        scope={scope}
                        item={item}
                        evidence={discovery.evidence}
                        open={open}
                      />
                      {group.behaviors.length > 0 && (
                        <details className="mb-4 pl-3">
                          <summary>Related proposed behaviors</summary>
                          {proposals
                            .filter((proposal) =>
                              group.behaviors.includes(proposal.id),
                            )
                            .map((behavior) => (
                              <ProposedBehavior
                                key={behavior.id}
                                base={base}
                                batch={batch}
                                scope={scope}
                                item={behavior}
                                evidence={discovery.evidence}
                                open={open}
                                subordinate
                              />
                            ))}
                        </details>
                      )}
                    </div>
                  );
                })}
              </>
            )}
            {earlierSamples.length > 0 && (
              <section
                className="space-y-3"
                aria-label="Features from other source samples"
              >
                <h3>More things this project may do</h3>
                <p className="text-sm text-muted">
                  These suggestions may overlap and need source review. Open one
                  to learn more.
                </p>
                {earlierSamples.map(
                  ({
                    index,
                    scope: earlierScope,
                    artifact: earlier,
                    proposals,
                  }) => (
                    <div key={`${earlierScope}:${index}`}>
                      {proposals.map((item) => (
                        <details key={item.id} className="fg-project-notes">
                          <summary>{item.name}</summary>
                          <ProposedBehavior
                            base={base}
                            batch={index}
                            scope={earlierScope}
                            item={item}
                            evidence={earlier.evidence}
                            open={open}
                            subordinate
                          />
                        </details>
                      ))}
                    </div>
                  ),
                )}
              </section>
            )}
          </section>
        </div>
      )}
      {guideView === "overview" && (
        <>
          <section className="space-y-3" id="project-overview" tabIndex={-1}>
            <h2 className="text-xl font-semibold">Project overview</h2>
            {purpose ? (
              <>
                <p className="max-w-prose leading-7">{purpose.text}</p>
                <p className="text-xs text-muted">
                  Purpose described in the repository documentation
                </p>
                <SourceEvidence evidence={purpose.evidence} />
                <button
                  className="action"
                  type="button"
                  onClick={() =>
                    open(purpose.evidence.path, purpose.evidence.start)
                  }
                >
                  Open project documentation
                </button>
              </>
            ) : (
              <p className="text-muted">
                No project description was found in the indexed documentation.
              </p>
            )}
            <p className="text-sm text-muted">
              {inventory.file_count} indexed{" "}
              {inventory.file_count === 1 ? "file" : "files"} ·{" "}
              {Object.keys(inventory.languages).join(", ") ||
                "language unavailable"}
            </p>
            {inventory.entry_points.length > 0 && (
              <details>
                <summary className="cursor-pointer text-sm">
                  Indexed entry points
                </summary>
                <ul>
                  {inventory.entry_points.map((file) => (
                    <li key={file}>
                      <button
                        type="button"
                        className="text-sm text-accent underline"
                        onClick={() => open(file, 1)}
                      >
                        {file}
                      </button>
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </section>
          <section className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-xl font-semibold">Capabilities</h2>
              {data.features.length > 0 &&
                ["not_requested", "failed", "unavailable"].includes(
                  artifact.generation_status,
                ) && (
                  <button
                    type="button"
                    className="action"
                    disabled={annotate.isPending}
                    onClick={() => annotate.mutate()}
                  >
                    {annotate.isPending
                      ? "Generating descriptions…"
                      : "Generate descriptions"}
                  </button>
                )}
            </div>
            {annotate.error && (
              <p role="alert" className="text-warn">
                {annotate.error.message}
              </p>
            )}
            <p className="text-sm text-muted">
              {artifact.generation_status === "not_requested"
                ? "Based on the indexed source code"
                : `Capability descriptions · ${artifact.generation_status}`}
            </p>
            {data.features.length === 0 && (
              <p className="text-muted">
                No capability was established for this revision. Open Technical
                &amp; Source to inspect the code directly.
              </p>
            )}
            <ul className="guide-capabilities">
              {data.features.map((item) => (
                <li key={item.id} className="py-3">
                  <button
                    type="button"
                    className="text-left font-semibold text-accent hover:underline"
                    onClick={() => select(item.id)}
                  >
                    {item.name}
                  </button>
                  {item.description !== item.name && (
                    <p className="mt-1 text-sm text-muted">
                      {item.description}
                    </p>
                  )}
                  {item.annotation && (
                    <p className="mt-1 text-xs text-muted">
                      {item.annotation.status === "annotated"
                        ? "Generated from cited source"
                        : "Implementation evidence was insufficient for a description"}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
      {guideView === "technical" && (
        <div className="space-y-6" id="project-technical">
          <Architecture
            artifact={artifact}
            open={open}
            select={select}
            base={base}
          />
          <section>
            <h2 className="text-xl font-semibold">Technology and source</h2>
            <p className="mt-2 text-sm text-muted">
              Indexed component responsibilities come from the implementation.
              Dependency manifests show declared technology.
            </p>
            {inventory.manifests.length > 0 && (
              <ul className="mt-2 space-y-1">
                {inventory.manifests.map((path) => (
                  <li key={path}>
                    <button
                      type="button"
                      className="text-sm text-accent underline"
                      onClick={() => open(path, 1)}
                    >
                      {path}
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <details className="mt-3">
              <summary className="cursor-pointer text-sm">
                All project evidence
              </summary>
              <EvidenceLinks evidence={evidence} open={open} />
            </details>
          </section>
          <Limitations
            items={[...artifact.limitations, ...data.project.limitations]}
          />
        </div>
      )}
    </div>
  );
}

function CapabilityPicker({
  features,
  selected,
  select,
}: {
  features: Feature[];
  selected?: string;
  select: (id?: string) => void;
}) {
  if (!features.length) return null;
  return (
    <div className="fg-capability-picker">
      <label className="field">
        Explore a capability
        <select
          className="action"
          value={selected ?? ""}
          onChange={(event) => select(event.target.value || undefined)}
        >
          <option value="">Project overview</option>
          {features.map((item) => (
            <option value={item.id} key={item.id}>
              {item.name}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}

function Architecture({
  artifact,
  open,
  select,
  base,
}: {
  artifact: Artifact;
  open: OpenSource;
  select: (id: string) => void;
  base: string;
}) {
  const [active, setActive] = useState<string>();
  const graph = useMemo<Graph>(() => {
    const components = artifact.data?.architecture.components ?? [];
    const byFact = new Map(
      artifact.fact_layer.facts.map((fact) => [fact.id, fact.path]),
    );
    // Overlapping memberships are ambiguous. Draw only edges whose component endpoints are unique.
    const match = (id: string | null) => {
      const path = id && byFact.get(id);
      const owners = components.filter(
        (c) => path && c.member_files.includes(path),
      );
      return owners.length === 1 ? owners[0].id : null;
    };
    return {
      nodes: components.map((c) => ({
        id: c.id,
        label: c.responsibility,
        kind: "component",
        path: null,
        start_line: null,
        end_line: null,
        provenance: "source",
      })),
      edges: (artifact.data?.architecture.relationships ?? []).flatMap((r) => {
        const source = match(r.source_id),
          target = match(r.target_id);
        return source && target && source !== target
          ? [
              {
                id: r.id,
                source,
                target,
                kind: r.status,
                provenance: r.status,
                path: "",
                start_line: 0,
                end_line: 0,
              },
            ]
          : [];
      }),
      truncated: false,
    };
  }, [artifact]);
  if (!artifact.data) return null;
  const { components, relationships } = artifact.data.architecture;
  const chosen = components.find((c) => c.id === active);
  return (
    <section className="space-y-3">
      <h2 className="text-xl font-semibold">Logical architecture</h2>
      <p className="text-sm text-muted">
        Solid edges are resolved in source. Dashed edges are inferred.
        Unresolved and ambiguous endpoints are listed below.
      </p>
      {components.length ? (
        <>
          <div
            className={
              components.length === 1
                ? "h-44 rounded-lg border border-line"
                : "h-80 rounded-lg border border-line"
            }
          >
            <GraphCanvas
              graph={graph}
              selected={active}
              onNode={(node) => setActive(node.id)}
            />
          </div>
          <div className="flex flex-wrap gap-2">
            {components.map((c) => (
              <button
                type="button"
                key={c.id}
                className="action"
                aria-pressed={c.id === active}
                onClick={() => setActive(c.id)}
              >
                {c.responsibility}
              </button>
            ))}
          </div>
        </>
      ) : (
        <p className="text-muted">No logical components were established.</p>
      )}
      {chosen && (
        <div className="space-y-2 rounded-lg border border-line p-4">
          <h3 className="font-semibold">{chosen.responsibility}</h3>
          {!!chosen.languages.length && (
            <p className="text-xs text-muted">
              Implementation languages · {chosen.languages.join(", ")}
            </p>
          )}
          <ul className="space-y-1">
            {chosen.member_files.map((file) => (
              <li key={file}>
                <button
                  className="break-all text-left text-sm text-accent underline"
                  type="button"
                  onClick={() => open(file, 1)}
                >
                  {file}
                </button>
              </li>
            ))}
          </ul>
          {artifact.data.features
            .filter((f) => f.component_ids.includes(chosen.id))
            .map((f) => (
              <button
                key={f.id}
                className="action mr-2"
                type="button"
                onClick={() => select(f.id)}
              >
                {f.name}
              </button>
            ))}
          <EvidenceLinks
            evidence={artifact.evidence}
            ids={chosen.evidence_ids}
            open={open}
          />
          <details>
            <summary className="cursor-pointer">
              Ask about this component
            </summary>
            <SearchPanel
              key={chosen.id}
              context={chosen.responsibility.slice(0, 160)}
              base={base}
              suggested="How does this component work?"
              open={open}
            />
          </details>
        </div>
      )}
      {relationships.length > 0 && (
        <details>
          <summary className="cursor-pointer">
            Source relationships ({relationships.length})
          </summary>
          <ul className="mt-2 space-y-3">
            {relationships.map((r) => (
              <li key={r.id} className="text-sm">
                <strong className="capitalize">{r.status} </strong>
                {r.detail}
                <EvidenceLinks
                  evidence={artifact.evidence}
                  ids={r.evidence_ids}
                  open={open}
                />
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

function FeatureDetail({
  base,
  version,
  feature,
  evidence,
  open,
  back,
  studyConcept,
  architecture,
  defaultDepth,
}: {
  base: string;
  version: Version;
  feature: Feature;
  evidence: Citation[];
  open: OpenSource;
  back: () => void;
  studyConcept: (focus: LessonFocus) => void;
  architecture: NonNullable<Artifact["data"]>["architecture"];
  defaultDepth: Depth;
}) {
  const [technical, setTechnical] = useState(false);
  const [journeyDepth, setJourneyDepth] = useState<Depth>(defaultDepth);
  const [focus, setFocus] = useState("");
  const [teachingStop, setTeachingStop] = useState(0);
  const client = useQueryClient();
  const concepts = useConcepts(base);
  const path = `${base}/intelligence/features/${encodeURIComponent(feature.id)}`;
  const params = new URLSearchParams(focus ? { focus } : {});
  const url = `${path}?${params}`;
  const queryKey = [path, focus];
  const walkthrough = useQuery({
    queryKey,
    queryFn: () => api<Walkthrough>(url),
    enabled: !!feature.trace_target,
    staleTime: Infinity,
  });
  const generate = useMutation({
    mutationFn: ({ refresh, focus }: { refresh: boolean; focus: string }) =>
      api<Walkthrough>(
        `${path}?${new URLSearchParams({ ...(focus ? { focus } : {}), refresh: String(refresh) })}`,
        { method: "POST" },
      ),
    onSuccess: (result, request) =>
      client.setQueryData<Walkthrough>([path, request.focus], (previous) =>
        result.data || !previous?.data ? result : previous,
      ),
  });
  const result = walkthrough.data;
  const detail = result?.data;
  const traceSteps: TraceStep[] =
    detail?.steps.map((step) => ({
      id: step.id,
      title: step.title,
      simple: step.simple_explanation,
      technical: [step.technical_explanation, step.why_it_matters]
        .filter(Boolean)
        .join(" "),
      evidence:
        result?.evidence.filter((item) =>
          step.evidence_ids.includes(item.id),
        ) ?? [],
      support: [step.support, ...step.concepts].join(" · "),
    })) ??
    (result?.aspects ?? [])
      .filter((aspect) => aspect.kind === "implementation")
      .map((aspect) => {
        const excerpts =
          result?.evidence.filter((item) =>
            aspect.evidence_ids.includes(item.id),
          ) ?? [];
        const observed = excerpts
          .map((item) => sourceBehavior(item.content))
          .find(Boolean);
        return {
          id: aspect.id,
          title: excerpts[0]?.symbol_name ?? aspect.description,
          simple:
            observed ??
            (aspect.description.startsWith("Behavior implemented by ")
              ? "The cited source shows this step. A behavior summary is unavailable."
              : aspect.description),
          technical: excerpts[0]
            ? `${excerpts[0].path}:${excerpts[0].start_line}–${excerpts[0].end_line}`
            : aspect.description,
          evidence: excerpts,
          support: "From indexed source",
        };
      });
  function componentFor(step: TraceStep) {
    const matches = architecture.components.filter((component) =>
      step.evidence.some((item) => component.member_files.includes(item.path)),
    );
    return matches.length === 1 ? matches[0] : undefined;
  }
  function relationship(from: TraceStep, to: TraceStep) {
    const left = componentFor(from);
    const right = componentFor(to);
    if (!left || !right) return "unresolved";
    if (left.id === right.id) return "resolved";
    const matches = architecture.relationships.filter(
      (relation) =>
        relation.source_id === left.id && relation.target_id === right.id,
    );
    if (matches.length !== 1) return "unresolved";
    const status = matches[0].status;
    return status === "resolved" || status === "inferred"
      ? status
      : "unresolved";
  }
  const sourceRanges = result?.evidence?.length
    ? result.evidence
    : evidence.filter((item) => feature.evidence_ids.includes(item.id));
  const relatedConcepts = (concepts.data?.concepts ?? [])
    .flatMap((concept) => {
      const found = concept.evidence.find((item) =>
        sourceRanges.some(
          (source) =>
            source.path === item.path &&
            source.start_line <= item.end_line &&
            source.end_line >= item.start_line,
        ),
      );
      return found ? [{ concept, found }] : [];
    })
    .slice(0, 4);
  const guideSteps = detail
    ? traceSteps
    : connectedJourney(
        traceSteps,
        focus || feature.trace_target,
        result?.relationships ?? [],
      );
  const journeySteps: JourneyStep[] = guideSteps.map((step, index) => {
    const observed = step.evidence
      .map((source) => ({
        source,
        explanation: teachingObservation(source.content),
      }))
      .find((item) => item.explanation);
    const observation = observed?.explanation;
    const incoming = result?.relationships?.find(
      (edge) =>
        (edge.kind === "calls" || edge.kind === "persisted_work") &&
        edge.provenance !== "unresolved" &&
        step.evidence.some(
          (item) =>
            item.symbol_name === edge.target && item.path === edge.target_path,
        ),
    );
    const source = observed?.source ?? step.evidence[0];
    const connection = incoming
      ? incoming.kind === "persisted_work"
        ? `Shared job state suggests a handoff from ${incoming.source} to ${incoming.target}.`
        : `Static call: ${incoming.source} → ${incoming.target} (${incoming.provenance}).`
      : undefined;
    return {
      id: step.id,
      title:
        observation?.title ??
        source?.symbol_name ??
        step.title ??
        (index === 0
          ? "Start with the entry point"
          : `Inspect implementation ${index + 1}`),
      simple:
        observation?.simple ??
        (detail
          ? step.simple
          : (step.evidence
              .map((item) => sourceBehavior(item.content))
              .find(Boolean) ??
            "This source is connected to the feature. The index cannot explain its behavior confidently.")),
      detailed:
        [observation?.detailed, connection].filter(Boolean).join(" ") ||
        step.simple,
      technical: [connection, step.technical].filter(Boolean).join(" "),
      basis: incoming
        ? "Static relationship"
        : observation
          ? "Indexed source"
          : "Evidence incomplete",
      source,
      excerpt: source?.content,
      experiment:
        observation && "experiment" in observation
          ? observation.experiment
          : undefined,
      settings:
        observation && "settings" in observation
          ? observation.settings
          : undefined,
    };
  });
  if (!journeySteps.length)
    journeySteps.push({
      id: "boundary",
      title: "What the index can show",
      simple:
        "The available source does not establish a complete implementation path.",
      detailed:
        feature.unresolved_boundaries[0] ??
        "A connected handler and implementation could not be established.",
      technical: feature.trace_target ?? "No resolved trace target.",
      basis: "Evidence incomplete",
      source: sourceRanges[0],
    });
  const selectedStop =
    journeySteps[Math.min(teachingStop, journeySteps.length - 1)];
  const selectedSource = selectedStop.source ?? sourceRanges[0];
  return (
    <div className="fg-feature space-y-5">
      <GuidedJourney
        title="Follow this feature"
        id={`${base}:${feature.id}:${result?.reuse_signature ?? focus}`}
        steps={journeySteps}
        defaultDepth={defaultDepth}
        open={open}
        onVisit={setTeachingStop}
        onDepthChange={setJourneyDepth}
        investigate={() => {
          setTechnical(true);
          const el = document.getElementById("feature-technical");
          el?.scrollIntoView({ behavior: "smooth", block: "start" });
          el?.focus();
        }}
      />
      <PersonalTeacher
        key={`${base}:${feature.id}:${focus}`}
        base={base}
        initialDepth={technical ? "technical" : journeyDepth}
        subject={focus || feature.trace_target || feature.name}
        source={
          selectedSource
            ? { path: selectedSource.path, line: selectedSource.start_line }
            : undefined
        }
        open={open}
        explanation={selectedStop[journeyDepth]}
        contextLabel={
          sourceRanges.length
            ? "Indexed capability"
            : "Implementation evidence is incomplete"
        }
      />
      {traceSteps.length > 0 && (
        <FieldTrace
          key={`${base}:${focus}:${traceSteps.map((step) => step.id).join(",")}`}
          title={feature.name}
          steps={traceSteps}
          technical={technical}
          setTechnical={setTechnical}
          open={open}
          revision={revisionLabel(version, true)}
          relationship={relationship}
          componentRole={(step) => componentFor(step)?.responsibility}
        />
      )}
      <div
        className="fg-feature-material space-y-4"
        id="feature-technical"
        tabIndex={-1}
      >
        <button className="action" type="button" onClick={back}>
          Back to capabilities
        </button>
        <h2 className="text-2xl font-semibold">{feature.name}</h2>
        {feature.description !== feature.name && <p>{feature.description}</p>}
        {feature.annotation && (
          <p className="text-sm text-muted">
            {feature.annotation.technical_explanation}
          </p>
        )}
        <EvidenceLinks
          evidence={evidence}
          ids={feature.annotation?.evidence_ids ?? feature.evidence_ids}
          open={open}
        />
        {relatedConcepts.length > 0 && (
          <section className="space-y-2">
            <h3 className="font-semibold">Learn from this implementation</h3>
            {relatedConcepts.map(({ concept, found }) => (
              <button
                key={concept.id}
                type="button"
                className="action mr-2"
                onClick={() =>
                  studyConcept({
                    id: concept.id,
                    path: found.path,
                    line: found.start_line,
                  })
                }
              >
                Study {concept.name}
              </button>
            ))}
          </section>
        )}
        {feature.trace_choices.length > 0 && (
          <label className="field max-w-sm">
            Walkthrough focus
            <select
              value={focus}
              onChange={(event) => setFocus(event.target.value)}
              disabled={generate.isPending}
            >
              <option value="">Capability overview</option>
              {feature.trace_choices.map((method) => (
                <option key={method} value={method}>
                  {method}
                </option>
              ))}
            </select>
          </label>
        )}
        {feature.trace_target && walkthrough.isPending && (
          <p role="status">Checking indexed walkthrough evidence…</p>
        )}
        {walkthrough.error && (
          <GuideReadError resource="walkthrough" query={walkthrough} />
        )}
        {generate.error && (
          <p role="alert" className="text-warn">
            {generate.error.message}
          </p>
        )}
        {detail && generate.data && !generate.data.data && (
          <p role="status" className="text-sm text-warn">
            {generate.data.limitations.at(-1) ??
              "Regeneration did not complete."}{" "}
            The saved walkthrough is still available.
          </p>
        )}
        {!feature.trace_target && (
          <p className="text-muted">
            No indexed walkthrough target was established for this capability.
          </p>
        )}
        {result && (
          <section className="space-y-4">
            <h3 className="text-xl font-semibold">
              Implementation walkthrough
            </h3>
            <p className="text-sm text-muted">
              {result.status === "not_generated"
                ? "Indexed evidence ready"
                : `Walkthrough · ${result.status}${result.cache_hit && result.status === "partial" ? " · saved result" : ""}`}
            </p>
            {(!detail || result.status === "partial") && (
              <button
                type="button"
                className="action"
                disabled={generate.isPending}
                onClick={() => generate.mutate({ refresh: !!detail, focus })}
              >
                {generate.isPending
                  ? "Generating walkthrough…"
                  : detail
                    ? "Regenerate walkthrough"
                    : "Generate walkthrough"}
              </button>
            )}
            {detail && (
              <>
                <p>{detail.summary.text}</p>
                <EvidenceLinks
                  evidence={result.evidence}
                  ids={detail.summary.evidence_ids}
                  open={open}
                />
                {traceSteps.length === 0 && (
                  <fieldset className="flex gap-2">
                    <legend className="sr-only">Explanation depth</legend>
                    <button
                      className="action"
                      type="button"
                      aria-pressed={!technical}
                      onClick={() => setTechnical(false)}
                    >
                      Simple
                    </button>
                    <button
                      className="action"
                      type="button"
                      aria-pressed={technical}
                      onClick={() => setTechnical(true)}
                    >
                      Technical
                    </button>
                  </fieldset>
                )}
                <details>
                  <summary>Read all implementation steps</summary>
                  <ol className="list-decimal space-y-4 pl-5">
                    {detail.steps.map((step) => (
                      <li key={step.id}>
                        <h4 className="font-semibold">{step.title}</h4>
                        <p>
                          {technical
                            ? step.technical_explanation
                            : step.simple_explanation}
                        </p>
                        {technical && (
                          <p className="text-sm text-muted">
                            {step.why_it_matters}
                          </p>
                        )}
                        <p className="text-xs text-muted">
                          {[step.support, ...step.concepts].join(" · ")}
                        </p>
                        <EvidenceLinks
                          evidence={result.evidence}
                          ids={step.evidence_ids}
                          open={open}
                        />
                      </li>
                    ))}
                  </ol>
                </details>
                {(
                  [
                    ["Success paths", detail.success_paths],
                    ["Failure paths", detail.failure_paths],
                    ["Engineering decisions", detail.engineering_decisions],
                  ] as const
                ).map(
                  ([title, claims]) =>
                    claims.length > 0 && (
                      <section key={title}>
                        <h4 className="font-semibold">{title}</h4>
                        <ul className="space-y-2">
                          {claims.map((claim) => (
                            <li key={claim.text}>
                              {claim.text}{" "}
                              <span className="text-xs text-muted">
                                ({claim.support})
                              </span>
                              <EvidenceLinks
                                evidence={result.evidence}
                                ids={claim.evidence_ids}
                                open={open}
                              />
                            </li>
                          ))}
                        </ul>
                      </section>
                    ),
                )}
                {detail.concepts.length > 0 && (
                  <p className="text-sm text-muted">
                    Concepts · {detail.concepts.join(", ")}
                  </p>
                )}
                {detail.coverage.some((item) => item.status !== "covered") && (
                  <section>
                    <h4 className="font-semibold">
                      Uncovered or uncertain behavior
                    </h4>
                    <ul className="space-y-2">
                      {detail.coverage
                        .filter((item) => item.status !== "covered")
                        .map((item) => (
                          <li key={item.aspect_id}>
                            <strong>
                              {result.aspects.find(
                                (aspect) => aspect.id === item.aspect_id,
                              )?.description ?? item.aspect_id}
                            </strong>
                            <p>
                              {item.status} · {item.explanation}
                            </p>
                            <EvidenceLinks
                              evidence={result.evidence}
                              ids={item.evidence_ids}
                              open={open}
                            />
                          </li>
                        ))}
                    </ul>
                  </section>
                )}
              </>
            )}
            <details open={!detail}>
              <summary className="cursor-pointer">
                Related source files and symbols
              </summary>
              <EvidenceLinks evidence={result.evidence} open={open} />
            </details>
          </section>
        )}
        <Limitations
          items={[
            ...feature.unresolved_boundaries,
            ...(feature.annotation?.limitations ?? []),
            ...(result?.limitations ?? []),
            ...(detail?.limitations ?? []),
          ]}
        />
        <details className="border-t border-line pt-3">
          <summary className="cursor-pointer">
            Ask about this capability
          </summary>
          <SearchPanel
            base={base}
            key={focus}
            context={(focus || feature.trace_target || feature.name).slice(
              0,
              160,
            )}
            suggested="What should I know before changing this feature?"
            open={open}
          />
        </details>
      </div>
    </div>
  );
}

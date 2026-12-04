"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "./api";
import { Reflection } from "./knowledge";
import { SearchPanel } from "./search-panel";

export type Evidence = {
  path: string;
  start: number;
  end: number;
  code: string;
};
type Feature = {
  id: string;
  title: string;
  summary: string;
  confidence: string;
  evidence: Evidence;
};
export type Project = {
  overview: string;
  mode: string;
  generation_error?: string | null;
  introduction: Evidence | null;
  features: Feature[];
  parts: {
    name: string;
    responsibility: string;
    evidence: Evidence;
    tradeoff: string;
  }[];
  connections: { source: string; target: string; evidence: Evidence }[];
};
type Step = {
  simple: string;
  technical: string;
  why: string;
  concept: string;
  edge_case: string;
  evidence: Evidence;
};
type Walkthrough = {
  title: string;
  mode: string;
  generation_error?: string | null;
  steps: Step[];
  summary: string;
};

export function useProject(base: string, enabled = true) {
  return useQuery({
    queryKey: [base, "understand"],
    queryFn: () => api<Project>(`${base}/understand`),
    enabled,
  });
}

export function SourceEvidence({ evidence }: { evidence: Evidence }) {
  return (
    <details className="my-3 rounded-lg border border-line bg-panel">
      <summary className="cursor-pointer break-all px-4 py-2.5 font-mono text-xs text-muted">
        {evidence.path}:{evidence.start}–{evidence.end}
      </summary>
      <pre className="overflow-x-auto border-t border-line px-4 py-3 text-xs leading-6">
        <code>{evidence.code}</code>
      </pre>
    </details>
  );
}

export function FeatureList({
  project,
  select,
}: {
  project: Project;
  select: (id: string) => void;
}) {
  return project.features.length ? (
    <ul className="divide-y divide-line border-y border-line">
      {project.features.map((feature) => (
        <li key={feature.id}>
          <button
            type="button"
            onClick={() => select(feature.id)}
            className="group block w-full py-4 text-left hover:text-accent"
          >
            <span className="flex items-baseline justify-between gap-4 font-medium">
              {feature.title}
              <span
                aria-hidden="true"
                className="text-muted group-hover:text-accent"
              >
                →
              </span>
            </span>
            <span className="mt-1 block text-sm leading-relaxed text-muted">
              {feature.summary}
            </span>
            {feature.confidence === "inferred" && (
              <span className="text-xs text-muted">Inferred from source</span>
            )}
          </button>
        </li>
      ))}
    </ul>
  ) : (
    <p className="text-sm text-muted">
      The indexed source does not expose a recognizable feature entry point.
    </p>
  );
}

export function Understanding({
  base,
  project,
  feature,
  select,
}: {
  base: string;
  project: Project;
  feature: string | undefined;
  select: (id?: string) => void;
}) {
  if (feature)
    return (
      <FeatureWalkthrough
        key={feature}
        base={base}
        feature={feature}
        back={() => select()}
      />
    );
  return (
    <div className="space-y-10">
      <section>
        <h2 className="text-xl font-semibold">Project overview</h2>
        <p className="mt-3 max-w-prose leading-7">{project.overview}</p>
        <p className="mt-2 text-xs text-muted">
          {project.mode === "generated"
            ? "AI-generated explanation"
            : "Source-based fallback"}
          {project.generation_error && ` · ${project.generation_error}`}
        </p>
        {project.mode === "source" && (
          <p className="mt-2 text-xs text-muted">
            Briefing from indexed source.
          </p>
        )}
        {project.introduction && (
          <SourceEvidence evidence={project.introduction} />
        )}
      </section>
      <section>
        <h2 className="mb-4 text-xl font-semibold">How the system works</h2>
        {project.parts.length === 0 && (
          <p className="text-muted">
            No system roles could be established from this snapshot.
          </p>
        )}
        <div className="space-y-5">
          {project.parts.map((part) => (
            <div key={part.name}>
              <h3 className="font-semibold">{part.name}</h3>
              <p className="mt-1 text-sm text-muted">{part.responsibility}</p>
              <p className="mt-1 text-sm">{part.tradeoff}</p>
              <SourceEvidence evidence={part.evidence} />
            </div>
          ))}
        </div>
        {project.connections.length > 0 && (
          <details className="border-y border-line py-3">
            <summary className="cursor-pointer text-sm">
              Connections between components
            </summary>
            {project.connections.map((connection) => (
              <div
                className="mt-3"
                key={`${connection.source}:${connection.target}`}
              >
                <p className="text-sm">
                  {connection.source} uses code from {connection.target}.
                </p>
                <SourceEvidence evidence={connection.evidence} />
              </div>
            ))}
          </details>
        )}
      </section>
      <section>
        <h2 className="mb-4 text-xl font-semibold">Feature walkthroughs</h2>
        <FeatureList project={project} select={select} />
      </section>
      <details className="border-t border-line pt-4">
        <summary className="cursor-pointer text-sm">
          Ask about the project
        </summary>
        <SearchPanel
          base={base}
          suggested="How do the main components of this project work together?"
        />
      </details>
    </div>
  );
}

function FeatureWalkthrough({
  base,
  feature,
  back,
}: {
  base: string;
  feature: string;
  back: () => void;
}) {
  const [active, setActive] = useState(0);
  const [technical, setTechnical] = useState(false);
  const result = useQuery({
    queryKey: [base, "walkthrough", feature],
    queryFn: () =>
      api<Walkthrough>(
        `${base}/walkthrough?feature=${encodeURIComponent(feature)}`,
      ),
  });
  const current = result.data?.steps[active];
  return (
    <section className="space-y-5">
      <button type="button" className="action" onClick={back}>
        All features
      </button>
      {result.isPending && <p role="status">Preparing walkthrough…</p>}
      {result.error && (
        <p role="alert" className="text-warn">
          {result.error.message}
        </p>
      )}
      {result.data && current && (
        <>
          <h2 className="text-2xl font-semibold">{result.data.title}</h2>
          <p className="text-xs text-muted">
            {result.data.mode === "generated"
              ? "AI-generated explanation"
              : "Source-based fallback"}
            {result.data.generation_error &&
              ` · ${result.data.generation_error}`}
          </p>
          <p className="text-sm text-muted">
            Static execution flow · {result.data.steps.length} steps
          </p>
          <div className="grid gap-5 sm:grid-cols-[160px_minmax(0,1fr)]">
            <ol className="space-y-1 border-l border-line pl-3">
              {result.data.steps.map((step, index) => (
                <li
                  key={`${step.evidence.path}:${step.evidence.start}:${step.concept}`}
                >
                  <button
                    type="button"
                    aria-current={index === active ? "step" : undefined}
                    onClick={() => setActive(index)}
                    className={
                      index === active
                        ? "text-left text-sm text-accent"
                        : "text-left text-sm text-muted"
                    }
                  >
                    {index + 1}. {step.concept}
                  </button>
                </li>
              ))}
            </ol>
            <div className="min-w-0">
              <div className="mb-4 flex gap-2">
                <button
                  type="button"
                  className="action"
                  aria-pressed={!technical}
                  onClick={() => setTechnical(false)}
                >
                  Simple
                </button>
                <button
                  type="button"
                  className="action"
                  aria-pressed={technical}
                  onClick={() => setTechnical(true)}
                >
                  Technical
                </button>
              </div>
              <p className="leading-7">
                {technical ? current.technical : current.simple}
              </p>
              <p className="mt-3 text-sm text-muted">{current.why}</p>
              {technical && current.edge_case && (
                <p className="mt-2 text-sm">{current.edge_case}</p>
              )}
              <SourceEvidence evidence={current.evidence} />
              <Reflection
                key={active}
                title={result.data.title}
                hint={`Look for ${current.concept.toLowerCase()} in the excerpt.`}
                explanation={`${current.simple} ${current.why}`}
              />
              <div className="flex gap-2">
                <button
                  type="button"
                  className="action"
                  disabled={active === 0}
                  onClick={() => setActive(active - 1)}
                >
                  Previous
                </button>
                <button
                  type="button"
                  className="action"
                  disabled={active === result.data.steps.length - 1}
                  onClick={() => setActive(active + 1)}
                >
                  Next
                </button>
              </div>
              {active === result.data.steps.length - 1 && (
                <p className="mt-4 border-t border-line pt-4">
                  {result.data.summary}
                </p>
              )}
              <details className="mt-4 border-t border-line pt-3">
                <summary className="cursor-pointer text-sm">
                  Ask about this step
                </summary>
                <SearchPanel
                  key={active}
                  base={base}
                  path={current.evidence.path}
                  suggested={`How does this code contribute to ${result.data.title}?`}
                />
              </details>
            </div>
          </div>
        </>
      )}
    </section>
  );
}

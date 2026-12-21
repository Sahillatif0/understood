"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

type Location = { path: string; start: number };
type ProjectLearning = {
  project: {
    purpose: { text: string; evidence: Location } | null;
    documented_journey: { steps: string[]; evidence: Location } | null;
  } | null;
  features: {
    id: string;
    name: string;
    description: string;
    trace_target?: string | null;
  }[];
  architecture: {
    components: {
      id: string;
      responsibility: string;
      member_files: string[];
    }[];
  } | null;
  limitations: string[];
};

export function LearningProject({
  base,
  open,
  openCapability,
}: {
  base: string;
  open: (path: string, line: number) => void;
  openCapability: (id: string) => void;
}) {
  const query = useQuery({
    queryKey: [base, "learning-project"],
    queryFn: () => api<ProjectLearning>(`${base}/curriculum/project`),
  });
  if (query.isPending) return <p role="status">Reading project context…</p>;
  if (query.error)
    return (
      <p role="alert">
        Project context could not be loaded. {query.error.message}
      </p>
    );
  const { project, features, architecture, limitations } = query.data;
  const purpose = project?.purpose;
  const journey = project?.documented_journey;
  return (
    <div className="learning-project space-y-4">
      {purpose && (
        <section className="learning-track">
          <h3>What this project describes</h3>
          <p>{purpose.text}</p>
          <button
            type="button"
            className="lesson-citation"
            onClick={() => open(purpose.evidence.path, purpose.evidence.start)}
          >
            Read the project documentation
          </button>
        </section>
      )}
      {journey && (
        <section className="learning-track">
          <h3>A documented journey</h3>
          <p className="text-sm text-muted">
            The project documentation describes these steps. Runtime behavior
            may differ.
          </p>
          <ol>
            {journey.steps.map((step, i) => (
              // biome-ignore lint/suspicious/noArrayIndexKey: The indexed documentation is an immutable ordered sequence and can repeat text.
              <li key={`${i}:${step}`}>{step}</li>
            ))}
          </ol>
          <button
            type="button"
            className="lesson-citation"
            onClick={() => open(journey.evidence.path, journey.evidence.start)}
          >
            Read the documented journey
          </button>
        </section>
      )}
      {!!features.length && (
        <section className="learning-track">
          <h3>Explore project features</h3>
          <p className="text-sm text-muted">
            These candidates are derived from indexed source.
          </p>
          <ul>
            {features.map((feature) => (
              <li key={feature.id}>
                <button
                  type="button"
                  onClick={() => openCapability(feature.id)}
                >
                  <span>
                    <strong>{feature.name}</strong>
                    <small>{feature.description}</small>
                  </span>
                  <span aria-hidden="true">↗</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {!!architecture?.components.length && (
        <section className="learning-track">
          <h3>Project architecture</h3>
          <ul>
            {architecture.components.map((component) => (
              <li key={component.id}>
                <p>{component.responsibility}</p>
                {component.member_files.slice(0, 3).map((path) => (
                  <button
                    type="button"
                    className="lesson-citation"
                    key={path}
                    onClick={() => open(path, 1)}
                  >
                    {path}
                  </button>
                ))}
              </li>
            ))}
          </ul>
        </section>
      )}
      {!!limitations.length && (
        <details>
          <summary>Coverage and limitations</summary>
          <ul>
            {limitations.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

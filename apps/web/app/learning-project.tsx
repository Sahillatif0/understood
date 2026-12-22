"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import {
  type ArchitectureEvidence,
  type ArchitectureFact,
  LearningArchitecture,
  type ProjectArchitecture,
} from "./learning-architecture";

type Location = { path: string; start: number };
type ProjectLearning = {
  project: {
    purpose: { text: string; evidence: Location } | null;
    documented_journey: { steps: string[]; evidence: Location } | null;
    limitations?: string[];
  } | null;
  features: {
    id: string;
    name: string;
    description: string;
    trace_target?: string | null;
  }[];
  architecture: ProjectArchitecture | null;
  facts?: ArchitectureFact[];
  evidence?: ArchitectureEvidence[];
  limitations: string[];
  status?: string | null;
};

export function LearningProject({
  base,
  open,
  openCapability,
  ask,
}: {
  base: string;
  open: (path: string, line: number) => void;
  openCapability: (id: string) => void;
  ask: (question: string, source?: { path: string; line: number }) => void;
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
  const {
    project,
    features,
    architecture,
    facts,
    evidence,
    limitations,
    status,
  } = query.data;
  const purpose = project?.purpose;
  const journey = project?.documented_journey;
  const mergedLimitations = [
    ...new Set([...(limitations ?? []), ...(project?.limitations ?? [])]),
  ];

  return (
    <div className="learning-project space-y-4">
      {status === "failed" && (
        <p role="alert">
          Project context could not be verified from the indexed snapshot.
        </p>
      )}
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
          <button
            type="button"
            className="action"
            onClick={() =>
              ask(
                "What does this project do, and how does the source support that description?",
                { path: purpose.evidence.path, line: purpose.evidence.start },
              )
            }
          >
            Ask about the project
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
            {features.slice(0, 6).map((feature) => (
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
          {features.length > 6 && (
            <details>
              <summary>
                Show {features.length - 6} more project features
              </summary>
              <ul>
                {features.slice(6).map((feature) => (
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
            </details>
          )}
        </section>
      )}
      {!!architecture?.components.length && (
        <LearningArchitecture
          architecture={architecture}
          facts={facts}
          evidence={evidence}
          open={open}
          ask={ask}
        />
      )}
      {!!mergedLimitations.length && (
        <details>
          <summary>Coverage and limitations</summary>
          <ul>
            {mergedLimitations.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

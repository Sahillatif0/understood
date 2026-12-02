"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "./api";

type Concept = {
  id: string;
  name: string;
  description: string;
  prerequisites: string[];
  evidence: {
    id: string;
    path: string;
    start_line: number;
    end_line: number;
    explanation: string;
  }[];
};
type Review = {
  concept_id: string;
  concept_name: string;
  due_at: string;
  due: boolean;
};
type Map = {
  nodes: { id: string; name: string; mastery: string; attempts: number }[];
  related: { source: string; target: string }[];
};
type Activity = {
  attempt_id: string;
  prompt: string;
  correct: boolean;
  created_at: string;
};

export function useConcepts(base: string) {
  return useQuery({
    queryKey: [base, "concepts"],
    queryFn: () => api<{ concepts: Concept[] }>(`${base}/concepts`),
  });
}

export function useReviews() {
  return useQuery({
    queryKey: ["practice", "reviews"],
    queryFn: () => api<{ items: Review[] }>("/reviews"),
  });
}

const statusLabels: Record<string, string> = {
  unassessed: "Encountered",
  learning: "Practiced",
  practicing: "Practiced",
  demonstrated: "Demonstrated",
  retention_review_due: "Review suggested",
};

export function Knowledge({
  base,
  open,
  practice,
}: {
  base: string;
  open: (path: string, line: number) => void;
  practice: () => void;
}) {
  const concepts = useConcepts(base);
  const reviews = useReviews();
  const map = useQuery({
    queryKey: ["practice", base, "map"],
    queryFn: () => api<Map>(`${base}/knowledge-map`),
  });
  const history = useQuery({
    queryKey: ["practice", "progress"],
    queryFn: () => api<{ items: Activity[] }>("/progress"),
  });
  const topics = map.data?.nodes ?? [];
  const error = concepts.error ?? reviews.error ?? map.error ?? history.error;
  return (
    <div className="space-y-8">
      {error && (
        <p role="alert" className="text-warn">
          {error.message}
        </p>
      )}
      {concepts.isPending && (
        <p role="status" className="text-muted">
          Finding concepts in the project…
        </p>
      )}
      {concepts.data?.concepts.length === 0 && (
        <p className="text-muted">
          No concepts have been identified in this revision.
        </p>
      )}
      {concepts.data?.concepts.map((concept) => {
        const topic = topics.find((item) => item.id === concept.id);
        const review = reviews.data?.items.find(
          (item) => item.concept_id === concept.id,
        );
        const related =
          map.data?.related.flatMap((item) =>
            item.source === concept.id
              ? [item.target]
              : item.target === concept.id
                ? [item.source]
                : [],
          ) ?? [];
        const names = [...new Set([...concept.prerequisites, ...related])].map(
          (id) => topics.find((item) => item.id === id)?.name ?? id,
        );
        return (
          <details key={concept.id} className="border-b border-line pb-4">
            <summary className="cursor-pointer font-semibold">
              {concept.name}{" "}
              <span className="ml-2 text-xs font-normal text-muted">
                {statusLabels[topic?.mastery ?? "unassessed"]}
              </span>
            </summary>
            <p className="mt-3 text-sm leading-7">{concept.description}</p>
            {concept.evidence.slice(0, 5).map((evidence) => (
              <div key={evidence.id} className="mt-3">
                <p className="text-sm text-muted">{evidence.explanation}</p>
                <button
                  type="button"
                  className="font-mono text-xs text-accent hover:underline"
                  onClick={() => open(evidence.path, evidence.start_line)}
                >
                  {evidence.path}:{evidence.start_line}
                </button>
              </div>
            ))}
            {names.length > 0 && (
              <p className="mt-3 text-sm text-muted">
                Related concepts · {names.join(", ")}
              </p>
            )}
            {!!topic?.attempts && (
              <p className="mt-2 text-sm text-muted">
                {topic.attempts} practice attempts
                {review &&
                  ` · Review ${review.due ? "suggested" : new Date(review.due_at).toLocaleDateString()}`}
              </p>
            )}
          </details>
        );
      })}
      {!!history.data?.items.length && (
        <section>
          <h2 className="mb-3 font-semibold">Recent practice</h2>
          <ul className="space-y-2">
            {history.data.items.slice(0, 5).map((item) => (
              <li key={item.attempt_id} className="text-sm text-muted">
                {item.prompt} ·{" "}
                {item.correct ? "Demonstrated" : "Worth revisiting"}
              </li>
            ))}
          </ul>
        </section>
      )}
      <button type="button" className="action" onClick={practice}>
        Open optional practice
      </button>
    </div>
  );
}

export function Reflection({
  title,
  hint,
  explanation,
}: {
  title: string;
  hint: string;
  explanation: string;
}) {
  const [showHint, setHint] = useState(false);
  const [showAnswer, setAnswer] = useState(false);
  return (
    <details className="my-4 rounded-lg border border-line px-4 py-3">
      <summary className="cursor-pointer text-sm">Pause and reflect</summary>
      <div className="mt-3 space-y-3">
        <p className="text-sm">
          In your own words, what responsibility does this step take on in{" "}
          {title}?
        </p>
        <label className="field">
          Your thoughts
          <textarea
            rows={3}
            className="rounded border border-line bg-panel p-2 text-sm text-white"
          />
        </label>
        <div className="flex gap-2">
          <button
            type="button"
            className="action"
            onClick={() => setHint(!showHint)}
            aria-expanded={showHint}
          >
            Hint
          </button>
          <button
            type="button"
            className="action"
            onClick={() => setAnswer(!showAnswer)}
            aria-expanded={showAnswer}
          >
            Reveal explanation
          </button>
        </div>
        {showHint && <p className="text-sm text-muted">{hint}</p>}
        {showAnswer && <p className="text-sm leading-6">{explanation}</p>}
      </div>
    </details>
  );
}

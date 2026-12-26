"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "./api";
import type { Comparison } from "./comparison";
import { ComparisonExplorer } from "./comparison-explorer";
import { recommendPractice } from "./learn-practice-coach";
import { LearningProgress } from "./learning-progress";
import { LearningQuiz } from "./learning-quiz";
import {
  buildEvidenceByConcept,
  progressQueryKeysToInvalidate,
  useMasteryEvidence,
} from "./mastery-evidence-panel";
import { SourcePractice } from "./source-practice";

type Evidence = {
  path: string;
  start_line: number;
  end_line: number;
  explanation?: string;
};
type Concept = {
  id: string;
  name: string;
  description: string;
  category: string;
  prerequisites: string[];
  evidence: Evidence[];
};
type Assessment = {
  id: string;
  prompt: string;
  choices: { id: string; label: string }[];
  hint_count: number;
  comparison?: Comparison | null;
  evidence: Evidence[];
};
type Evaluation = {
  correct: boolean;
  feedback: string;
  expected_answer: string;
  score: number;
  method: string;
  hints_used: number;
  rubric: { criterion: string; met: boolean }[];
};
type Review = {
  concept_id: string;
  concept_name: string;
  due_at: string;
  due: boolean;
};
type Attempt = {
  attempt_id: string;
  category: string;
  prompt: string;
  correct: boolean;
  created_at: string;
};
type Knowledge = { nodes: { id: string; name: string; mastery: string }[] };

const CONCEPT_LIMIT = 10000;

export function LearningPanel({
  base,
  versionId,
  open,
}: {
  base: string;
  versionId: string;
  open: (path: string, line: number) => void;
}) {
  const client = useQueryClient();
  const [concept, setConcept] = useState<Concept>();
  const [category, setCategory] = useState("explain");
  const [difficulty, setDifficulty] = useState("easy");
  const [choice, setChoice] = useState("");
  const [sourcePath, setSourcePath] = useState("");
  const [attemptKey, setAttemptKey] = useState("");
  const concepts = useQuery({
    queryKey: [base, "practice-concepts"],
    queryFn: () =>
      api<{ concepts: Concept[]; truncated: boolean }>(
        `${base}/concepts?limit=${CONCEPT_LIMIT}`,
      ),
  });
  const evidence = useMasteryEvidence(base);
  const coaching = recommendPractice(
    evidence.isFetching || evidence.isError ? undefined : evidence.data,
    versionId,
    concepts.data?.concepts ?? [],
    concept?.id,
  );
  const evidenceByConcept = buildEvidenceByConcept(evidence.data?.items);
  const knowledge = useQuery({
    queryKey: ["practice", base, "map"],
    queryFn: () => api<Knowledge>(`${base}/knowledge-map`),
  });
  const reviews = useQuery({
    queryKey: ["practice", "reviews"],
    queryFn: () => api<{ items: Review[] }>("/reviews"),
  });
  const progress = useQuery({
    queryKey: ["practice", "progress"],
    queryFn: () => api<{ items: Attempt[] }>("/progress"),
  });
  const create = useMutation({
    mutationFn: (plan: typeof coaching) =>
      api<Assessment>("/assessments", {
        method: "POST",
        body: JSON.stringify({
          version_id: versionId,
          category: plan?.category ?? category,
          difficulty: plan?.difficulty ?? difficulty,
          concept_id: plan?.topic.id ?? concept?.id,
          path: sourcePath || undefined,
        }),
      }),
    onSuccess: () => {
      setChoice("");
      setAttemptKey(crypto.randomUUID());
      evaluate.reset();
      hint.reset();
    },
  });
  const hint = useMutation({
    mutationFn: () =>
      api<{ hint: string; remaining: number }>(
        `/assessments/${create.data?.id}/hints`,
        { method: "POST" },
      ),
  });
  const evaluate = useMutation({
    mutationFn: () =>
      api<Evaluation>(`/assessments/${create.data?.id}/attempts`, {
        method: "POST",
        body: JSON.stringify({ answer: choice, idempotency_key: attemptKey }),
      }),
    onSuccess: () => {
      for (const queryKey of progressQueryKeysToInvalidate(base)) {
        void client.invalidateQueries({ queryKey });
      }
    },
  });
  const error = concepts.error ?? create.error ?? hint.error ?? evaluate.error;
  const busy = create.isPending || evaluate.isPending || hint.isPending;
  const attempts = progress.data?.items ?? [];
  const correctAttempts = attempts.filter((attempt) => attempt.correct).length;
  const dueReviews = reviews.data?.items.filter((item) => item.due).length ?? 0;

  function resetExercise() {
    create.reset();
    hint.reset();
    evaluate.reset();
    setChoice("");
  }

  function evidenceLinks(evidence: Evidence[]) {
    return evidence.map((entry) => (
      <div key={`${entry.path}:${entry.start_line}:${entry.end_line}`}>
        <button
          type="button"
          className="file-row"
          onClick={() => open(entry.path, entry.start_line)}
        >
          {entry.path}:{entry.start_line}–{entry.end_line}
        </button>
        {entry.explanation && (
          <p className="px-2 text-xs leading-5 text-muted">
            {entry.explanation}
          </p>
        )}
      </div>
    ));
  }

  return (
    <div className="practice-board">
      <section>
        <h2 className="mb-3 text-lg font-semibold">Choose a concept</h2>
        {concepts.isPending && (
          <p className="text-sm text-muted">Loading concepts…</p>
        )}
        {concepts.data?.truncated && (
          <p role="status" className="text-sm text-muted">
            Showing the first {CONCEPT_LIMIT} indexed concepts. Other concepts
            are not included in this practice list.
          </p>
        )}
        {concepts.data?.concepts.length === 0 && (
          <p className="text-sm text-muted">
            No concepts were detected for this snapshot.
          </p>
        )}
        <div className="practice-topics flex flex-wrap gap-2">
          <button
            type="button"
            className="action"
            aria-pressed={!concept}
            disabled={busy}
            onClick={() => {
              if (concept) resetExercise();
              setConcept(undefined);
              setSourcePath("");
            }}
          >
            Any concept
          </button>
          {concepts.data?.concepts.map((item) => (
            <button
              type="button"
              key={item.id}
              aria-pressed={concept?.id === item.id}
              className="action"
              disabled={busy}
              onClick={() => {
                if (concept?.id !== item.id || sourcePath) resetExercise();
                setConcept(item);
                setSourcePath("");
              }}
            >
              {item.name}
              {(evidenceByConcept.get(item.id)?.review.status === "due" ||
                (!evidence.data &&
                  knowledge.data?.nodes.find((entry) => entry.id === item.id)
                    ?.mastery === "retention_review_due")) &&
                " · Due"}
            </button>
          ))}
        </div>
        {concept && (
          <article className="mt-3 space-y-2 border-l border-line pl-3">
            <p className="text-sm">{concept.description}</p>
            {concept.prerequisites.length > 0 && (
              <p className="text-xs text-muted">
                Prerequisites ·{" "}
                {concept.prerequisites
                  .map(
                    (id) =>
                      concepts.data?.concepts.find((item) => item.id === id)
                        ?.name ?? id.replaceAll("-", " "),
                  )
                  .join(", ")}
              </p>
            )}
            <label className="field">
              Source for the next exercise
              <select
                className="action"
                value={sourcePath}
                disabled={busy}
                onChange={(event) => {
                  resetExercise();
                  setSourcePath(event.target.value);
                }}
              >
                <option value="">Choose automatically</option>
                {[...new Set(concept.evidence.map((item) => item.path))].map(
                  (path) => (
                    <option key={path} value={path}>
                      {path}
                    </option>
                  ),
                )}
              </select>
            </label>
            <details>
              <summary>Browse indexed examples</summary>
              {evidenceLinks(concept.evidence)}
            </details>
          </article>
        )}
      </section>
      <section className="space-y-3 border-t border-line pt-5">
        <h2 className="text-lg font-semibold">Single exercise</h2>
        {coaching && (!create.data || evaluate.data) ? (
          <div className="space-y-2 text-sm">
            <p className="text-muted">
              <strong>{coaching.topic.name}</strong> · {coaching.reason}
            </p>
            <button
              type="button"
              className="action"
              disabled={busy}
              onClick={() => {
                setConcept(coaching.topic);
                setCategory(coaching.category);
                setDifficulty(coaching.difficulty);
                create.mutate(coaching);
              }}
            >
              Try suggested exercise ({coaching.difficulty})
            </button>
          </div>
        ) : (
          <p className="text-sm text-muted">
            Choose a question type and difficulty. Use the linked code to check
            your reasoning.
          </p>
        )}
        <div className="practice-controls">
          <label className="flex items-center gap-2 text-xs text-muted">
            Category
            <select
              className="action"
              value={category}
              disabled={busy}
              onChange={(event) => {
                resetExercise();
                setCategory(event.target.value);
              }}
            >
              <option value="explain">Explain the code</option>
              <option value="predict">Predict the result</option>
              <option value="debug">Find a mistake</option>
              <option value="defend">Compare approaches</option>
            </select>
          </label>
          <label className="flex items-center gap-2 text-xs text-muted">
            Difficulty
            <select
              className="action"
              value={difficulty}
              disabled={busy}
              onChange={(event) => {
                resetExercise();
                setDifficulty(event.target.value);
              }}
            >
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </select>
          </label>
          <button
            type="button"
            className="action primary"
            disabled={busy}
            onClick={() => create.mutate(undefined)}
          >
            {create.isPending
              ? "Preparing…"
              : evaluate.data
                ? "Next exercise"
                : "Generate assessment"}
          </button>
        </div>
        {error && (
          <p role="alert" className="text-sm text-warn">
            {error.message}
          </p>
        )}
        {create.data && (
          <article className="practice-question space-y-3">
            <fieldset className="grid gap-2">
              <legend className="mb-3 text-sm font-medium">
                {create.data.prompt}
              </legend>
              {create.data.choices.map((item) => (
                <label key={item.id} className="flex items-start gap-2 text-sm">
                  <input
                    type="radio"
                    name="assessment-choice"
                    value={item.id}
                    checked={choice === item.id}
                    disabled={busy || !!evaluate.data}
                    onChange={() => setChoice(item.id)}
                  />
                  {item.label}
                </label>
              ))}
            </fieldset>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="action primary"
                disabled={!choice || busy || !!evaluate.data}
                onClick={() => evaluate.mutate()}
              >
                Submit answer
              </button>
              <button
                type="button"
                className="action"
                disabled={
                  busy ||
                  hint.data?.remaining === 0 ||
                  create.data.hint_count === 0 ||
                  !!evaluate.data
                }
                onClick={() => hint.mutate()}
              >
                {hint.data?.remaining === 0 ? "No more hints" : "Show hint"}
              </button>
            </div>
            {hint.data && (
              <p className="practice-hint text-sm" role="status">
                {hint.data.hint}
              </p>
            )}
            {evidenceLinks(create.data.evidence)}
            {evaluate.data && (
              <div
                className="practice-feedback space-y-1 text-sm"
                data-correct={evaluate.data.correct}
                role="status"
              >
                <p className="font-semibold">
                  {evaluate.data.correct ? "Correct" : "Review this answer"}
                </p>
                <p>{evaluate.data.feedback}</p>
                {create.data.comparison && (
                  <ComparisonExplorer
                    key={create.data.id}
                    comparison={create.data.comparison}
                    wrongChoice={
                      evaluate.data.correct
                        ? undefined
                        : create.data.choices.find(
                            (option) => option.id === choice,
                          )?.label
                    }
                  />
                )}
                <p className="text-muted">{evaluate.data.expected_answer}</p>
                {evaluate.data.rubric?.length > 0 && (
                  <ul aria-label="Evaluation criteria">
                    {evaluate.data.rubric.map((item) => (
                      <li key={item.criterion}>
                        {item.met ? "✓" : "○"} {item.criterion}
                      </li>
                    ))}
                  </ul>
                )}
                {evaluate.data.hints_used > 0 && (
                  <p className="text-muted">
                    Hints used: {evaluate.data.hints_used}
                  </p>
                )}
              </div>
            )}
          </article>
        )}
      </section>
      <details className="fg-lesson-reading col-span-full min-w-0">
        <summary>Start a multi-question quiz</summary>
        <LearningQuiz
          base={base}
          versionId={versionId}
          open={open}
          conceptId={concept?.id}
          conceptName={concept?.name}
          sourcePath={sourcePath || undefined}
          conceptNamesById={Object.fromEntries(
            (concepts.data?.concepts ?? []).map((item) => [item.id, item.name]),
          )}
        />
      </details>
      {concepts.data && (
        <SourcePractice concepts={concepts.data.concepts} open={open} />
      )}
      {concepts.data && (
        <LearningProgress base={base} topics={concepts.data.concepts} />
      )}
      <p className="col-span-full text-sm text-muted">
        Across all projects · {attempts.length} graded attempts ·{" "}
        {correctAttempts} correct · {dueReviews} reviews due
      </p>
      <section className="space-y-2 border-t border-line pt-5">
        <details>
          <summary className="cursor-pointer text-lg font-semibold">
            Workspace review schedule (all projects)
          </summary>
          <div className="space-y-2 pt-2">
            <p className="text-sm text-muted">
              Includes graded assessment reviews across all projects in your
              workspace — not scoped to this snapshot. For snapshot-scoped
              progress and due reviews, see Learning progress above.
            </p>
            {reviews.error && (
              <p role="alert" className="text-sm text-warn">
                {reviews.error.message}
              </p>
            )}
            {reviews.data?.items.length === 0 && (
              <p className="text-sm text-muted">
                Concept reviews appear after an evaluated attempt.
              </p>
            )}
            {reviews.data?.items.map((item) => (
              <div
                key={item.concept_id}
                className="practice-date text-sm"
                data-due={item.due}
              >
                <button
                  type="button"
                  className="fg-source-link"
                  disabled={
                    busy ||
                    !concepts.data?.concepts.some(
                      (entry) => entry.id === item.concept_id,
                    )
                  }
                  onClick={() => {
                    resetExercise();
                    setSourcePath("");
                    setConcept(
                      concepts.data?.concepts.find(
                        (entry) => entry.id === item.concept_id,
                      ),
                    );
                  }}
                >
                  {item.concept_name}
                </button>
                <span className="text-muted">
                  {item.due
                    ? "Due now"
                    : new Date(item.due_at).toLocaleDateString()}
                </span>
              </div>
            ))}
          </div>
        </details>
      </section>
      <section className="space-y-2 border-t border-line pt-5">
        <details>
          <summary className="cursor-pointer text-lg font-semibold">
            Workspace assessment history (all projects)
          </summary>
          <div className="space-y-2 pt-2">
            <p className="text-sm text-muted">
              Recent graded assessment attempts across all projects in your
              workspace — not scoped to this snapshot.
            </p>
            {progress.error && (
              <p role="alert" className="text-sm text-warn">
                {progress.error.message}
              </p>
            )}
            {progress.data?.items.length === 0 && (
              <p className="text-sm text-muted">No evaluated attempts yet.</p>
            )}
            {progress.data?.items.map((item) => (
              <article
                className="practice-attempt text-sm"
                key={item.attempt_id}
              >
                <p>{item.prompt}</p>
                <p className="mt-1 text-xs capitalize text-muted">
                  {item.category} · {item.correct ? "Correct" : "Needs review"}{" "}
                  · {new Date(item.created_at).toLocaleDateString()}
                </p>
              </article>
            ))}
          </div>
        </details>
      </section>
    </div>
  );
}

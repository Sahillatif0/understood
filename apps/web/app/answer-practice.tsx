"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { ApiError, api } from "./api";
import { ComparisonExplorer } from "./comparison-explorer";
import type {
  QuizAssessment,
  QuizEvaluation,
  QuizEvidence,
} from "./learning-quiz";
import { progressQueryKeysToInvalidate } from "./mastery-evidence-panel";

type PracticeProps = {
  base: string;
  citation: QuizEvidence;
  open: (opener: HTMLButtonElement, span: QuizEvidence) => void;
};

const criteria = [
  "Name the input or starting state",
  "Explain the relevant operation or decision",
  "Predict the result or side effect",
  "Point to the lines that support it",
];

function ExplanationCheck({ span }: { span: QuizEvidence }) {
  const [covered, setCovered] = useState<string[]>([]);
  const missing = criteria.find((step) => !covered.includes(step));
  return (
    <details className="space-y-2">
      <summary className="cursor-pointer">Check my explanation</summary>
      <p>
        Compare your note with {span.path}:{span.start_line}–{span.end_line}.
        Mark what you explained. Skip steps that do not apply.
      </p>
      {criteria.map((step) => (
        <label key={step} className="flex gap-2">
          <input
            type="checkbox"
            checked={covered.includes(step)}
            onChange={(event) =>
              setCovered(
                event.target.checked
                  ? [...covered, step]
                  : covered.filter((value) => value !== step),
              )
            }
          />
          {step}
        </label>
      ))}
      <p role="status">
        {missing
          ? `Still unchecked: ${missing}.`
          : "Self-check complete. Only submitted quiz answers count toward graded progress."}
      </p>
    </details>
  );
}

async function prepare(
  base: string,
  { path, start_line, end_line }: QuizEvidence,
) {
  const version_id = base.split("/").at(-1);
  for (const category of ["predict", "explain", "debug", "defend"]) {
    try {
      const item = await api<QuizAssessment>("/assessments", {
        method: "POST",
        body: JSON.stringify({
          version_id,
          category,
          path,
          start_line,
          end_line,
        }),
      });
      const matches = item.evidence.some(
        (span) =>
          span.path === path &&
          span.start_line <= end_line &&
          start_line <= span.end_line,
      );
      if (item.version_id === version_id && matches) return item;
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 422)) throw error;
    }
  }
  return null;
}

export function AnswerPractice(props: PracticeProps) {
  const { path, start_line, end_line } = props.citation;
  return (
    <Practice
      key={JSON.stringify([props.base, path, start_line, end_line])}
      {...props}
    />
  );
}

function Practice({ base, citation, open }: PracticeProps) {
  const client = useQueryClient();
  const group = useId();
  const [choice, setChoice] = useState("");
  const question = useMutation({
    mutationFn: () => prepare(base, citation),
    retry: false,
  });
  const item = question.data;
  const assessed =
    item?.evidence.find(
      (span) =>
        span.path === citation.path &&
        span.start_line <= citation.end_line &&
        span.end_line >= citation.start_line,
    ) ?? citation;
  const attempt = useMutation({
    mutationFn: ({
      id,
      answer,
      key,
    }: {
      id: string;
      answer: string;
      key: string;
    }) =>
      api<QuizEvaluation>(`/assessments/${id}/attempts`, {
        method: "POST",
        body: JSON.stringify({ answer, idempotency_key: key }),
      }),
    retry: false,
    onSuccess() {
      for (const queryKey of progressQueryKeysToInvalidate(base)) {
        void client.invalidateQueries({ queryKey });
      }
    },
  });
  const result = attempt.data;
  return (
    <details
      className="min-w-0 space-y-3 text-sm [overflow-wrap:anywhere]"
      onToggle={(event) => {
        if (event.currentTarget.open && question.isIdle) question.mutate();
      }}
    >
      <summary className="cursor-pointer font-semibold">
        Practice this answer
      </summary>
      <label className="grid gap-1">
        Explain the outcome in your own words
        <textarea
          rows={2}
          className="min-w-0 rounded border bg-transparent p-2"
          placeholder="What goes in, what happens, and why?"
        />
      </label>
      <p className="text-muted">
        This note stays on this screen and is never graded.
      </p>
      <ExplanationCheck span={assessed} />
      {question.isPending && (
        <p role="status">Finding a question for these lines…</p>
      )}
      {question.isError && (
        <div role="alert">
          Could not prepare practice.{" "}
          <button
            type="button"
            className="action"
            onClick={() => question.mutate()}
          >
            Try again
          </button>
        </div>
      )}
      {item === null && (
        <p role="status">
          No supported graded question overlaps these lines. Use the source for
          a self-check.
        </p>
      )}
      {item && (
        <>
          <fieldset className="grid min-w-0 gap-2" disabled={!attempt.isIdle}>
            <legend className="mb-2 font-semibold">{item.prompt}</legend>
            {item.choices.map(({ id, label }) => (
              <label key={id} className="flex items-start gap-2">
                <input
                  type="radio"
                  name={group}
                  checked={choice === id}
                  onChange={() => setChoice(id)}
                />
                <span>{label}</span>
              </label>
            ))}
          </fieldset>
          {result ? (
            <div role="status" className="space-y-1">
              <strong>
                {result.correct
                  ? "Correct."
                  : `Expected answer: ${result.expected_answer}`}
              </strong>
              <p>{result.feedback}</p>
              {item.comparison && (
                <ComparisonExplorer
                  key={item.id}
                  comparison={item.comparison}
                  wrongChoice={
                    result.correct
                      ? undefined
                      : item.choices.find((option) => option.id === choice)
                          ?.label
                  }
                />
              )}
            </div>
          ) : (
            <>
              {attempt.isError && (
                <p role="alert">
                  Could not confirm your grade. Retry the same answer safely.
                </p>
              )}
              <button
                type="button"
                className="action"
                disabled={!choice || attempt.isPending}
                onClick={() =>
                  attempt.mutate(
                    attempt.variables ?? {
                      id: item.id,
                      answer: choice,
                      key: crypto.randomUUID(),
                    },
                  )
                }
              >
                {attempt.isPending
                  ? "Checking…"
                  : attempt.isError
                    ? "Retry submission"
                    : "Submit answer"}
              </button>
            </>
          )}
        </>
      )}
      <button
        type="button"
        className="fg-source-link"
        onClick={(event) => open(event.currentTarget, assessed)}
      >
        Inspect source at {assessed.path}:{assessed.start_line}–
        {assessed.end_line}
      </button>
    </details>
  );
}

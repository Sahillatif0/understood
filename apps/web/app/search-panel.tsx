"use client";

import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { api } from "./api";
import {
  type QuestionBlock,
  QuestionTeaching,
  type TeachingClaim,
} from "./question-teaching";
import type { Depth } from "./teaching";
import type { TeachingVisual } from "./teaching-director";

type Excerpt = {
  id: string;
  path: string;
  start_line: number;
  end_line: number;
  text: string;
};

type Result = {
  mode: string;
  results: Excerpt[];
  answer?: string;
  insufficient_evidence?: boolean;
  generation_error?: string | null;
  teaching?: QuestionBlock[];
  claims?: TeachingClaim[];
  uncertainties?: string[];
  lesson_status?: "generated" | "insufficient" | "unavailable" | "failed";
  cached?: boolean;
  visual?: TeachingVisual | null;
};

export function SearchPanel({
  base,
  open,
  suggested,
  path,
  context,
  proposal,
  proposalBatch = 0,
  proposalScope = "",
  oneClick = false,
  preferredDepth,
  sourceOnly = false,
}: {
  base: string;
  open?: (path: string, line: number) => void;
  suggested?: string;
  path?: string;
  context?: string;
  proposal?: string;
  proposalBatch?: number;
  proposalScope?: string;
  oneClick?: boolean;
  preferredDepth?: Depth;
  sourceOnly?: boolean;
}) {
  const [query, setQuery] = useState(suggested ?? "");
  const [questionEnabled, setQuestion] = useState(!!suggested);
  const question = !sourceOnly && questionEnabled;
  const search = useMutation({
    retry: false,
    mutationFn: async (): Promise<Result> => {
      if (proposal) {
        const result = await api<
          Omit<Result, "results"> & { citations: Excerpt[] }
        >(
          `${base}/questions/proposals/${proposal}?director=true&batch=${proposalBatch}&scope=${encodeURIComponent(proposalScope)}`,
          {
            method: "POST",
          },
        );
        return { ...result, results: result.citations };
      }
      const request = {
        method: "POST",
        body: JSON.stringify(
          question
            ? {
                question: query,
                path_prefix: path,
                context,
                director: true,
                depth: preferredDepth,
              }
            : sourceOnly
              ? { query, mode: "keyword" }
              : { query },
        ),
      };
      if (question) {
        const result = await api<
          Omit<Result, "results"> & { citations: Excerpt[] }
        >(`${base}/questions`, request);
        return { ...result, results: result.citations };
      }
      return api<Result>(`${base}/search`, request);
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (proposal || query.trim()) search.mutate();
  }

  const status = search.data?.lesson_status;
  const direct = Boolean(proposal || (oneClick && suggested?.trim()));
  const retryLesson = status === "failed" || search.isError;
  const hasLesson = Boolean(
    search.data?.visual || search.data?.teaching?.length,
  );
  const hasGroundedLesson = Boolean(
    search.data?.visual?.story ||
      search.data?.teaching?.some((block) => block.kind !== "experiment"),
  );
  return (
    <section
      className={
        sourceOnly ? "space-y-4" : direct ? "my-3 space-y-3" : "space-y-5 p-5"
      }
    >
      {direct ? (
        <>
          {!search.data || retryLesson || search.isPending ? (
            <button
              type="button"
              className="action primary"
              disabled={search.isPending}
              onClick={() => search.mutate()}
            >
              {search.isPending
                ? "Preparing lesson…"
                : retryLesson
                  ? "Retry lesson"
                  : "Teach me how it works"}
            </button>
          ) : null}
          {retryLesson && (
            <p role="status">
              The lesson could not be generated. You can retry or explore the
              indexed source.
            </p>
          )}
          {status === "unavailable" && (
            <p role="status">
              Lesson generation is unavailable. You can still explore the
              indexed source.
            </p>
          )}
          {search.data?.cached && <p role="status">Saved lesson</p>}
        </>
      ) : (
        <form className="grid max-w-2xl gap-3" onSubmit={submit}>
          {!suggested && !sourceOnly && (
            <h2 className="text-lg font-semibold">Repository search</h2>
          )}
          {!suggested && !sourceOnly && (
            <label className="flex items-center gap-2 text-sm text-muted">
              <input
                type="checkbox"
                checked={question}
                onChange={(event) => setQuestion(event.target.checked)}
              />
              Ask a question using repository evidence
            </label>
          )}
          <label className="field">
            {sourceOnly
              ? "Feature, action, or function name"
              : question
                ? "Question"
                : "Search terms"}
            <input
              className={question ? "fg-question-input" : undefined}
              required
              maxLength={500}
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </label>
          <button
            type="submit"
            className="action primary justify-self-start"
            disabled={search.isPending}
          >
            {search.isPending
              ? "Searching…"
              : question
                ? "Find answer"
                : sourceOnly
                  ? "Find in code"
                  : "Search"}
          </button>
        </form>
      )}
      {!direct && search.error && (
        <p role="alert" className="text-sm text-warn">
          {search.error.message}
        </p>
      )}
      {search.data && (
        <div className="space-y-4">
          {search.data.answer && !hasGroundedLesson && (
            <p className="max-w-prose whitespace-pre-line text-sm leading-relaxed">
              {search.data.answer}
            </p>
          )}
          {hasLesson && search.data.claims && (
            <QuestionTeaching
              key={search.submittedAt}
              blocks={search.data.teaching ?? []}
              visual={search.data.visual}
              base={base}
              initialDepth={preferredDepth}
              claims={search.data.claims}
              references={search.data.results}
              uncertainties={search.data.uncertainties ?? []}
              open={open}
              identity={`${base}:${context ?? "project"}`}
            />
          )}
          {hasGroundedLesson && search.data.answer && (
            <details className="fg-teaching-check">
              <summary>Read the full answer</summary>
              <p className="whitespace-pre-line">{search.data.answer}</p>
            </details>
          )}
          {question && (
            <p className="text-xs text-muted">
              {search.data.mode === "generated"
                ? "AI-generated answer"
                : "Source excerpt fallback"}
              {search.data.generation_error &&
                " · Generation unavailable. The source is still available below."}
              {search.data.cached && " · Saved answer"}
            </p>
          )}
          {!hasGroundedLesson && (
            <p className="text-xs text-muted" role="status">
              {sourceOnly && !search.data.results.length
                ? "No matching code. Try a shorter phrase or a function name."
                : `${search.data.results.length} source excerpts`}
            </p>
          )}
          {hasGroundedLesson && search.data.results.length > 0 ? (
            <details className="fg-reading-disclosure">
              <summary>
                Review all source excerpts ({search.data.results.length})
              </summary>
              <ExcerptList results={search.data.results} open={open} />
            </details>
          ) : (
            <ExcerptList
              results={search.data.results}
              open={open}
              lessonBase={sourceOnly ? base : undefined}
            />
          )}
        </div>
      )}
    </section>
  );
}

function ExcerptList({
  results,
  open,
  lessonBase,
}: {
  results: Excerpt[];
  lessonBase?: string;
  open?: (path: string, line: number) => void;
}) {
  return (
    <div className="space-y-3">
      {results.map((item) => (
        <article
          key={item.id}
          className="overflow-hidden rounded-md border border-line"
        >
          {open ? (
            <button
              type="button"
              className="file-row w-full break-all bg-panel px-4 py-2"
              onClick={() => open(item.path, item.start_line)}
            >
              {item.path}:{item.start_line}–{item.end_line}
            </button>
          ) : (
            <p className="break-all bg-panel px-4 py-2 font-mono text-xs">
              {item.path}:{item.start_line}–{item.end_line}
            </p>
          )}
          {lessonBase && item.path.endsWith(".py") && (
            <FunctionWalkthrough base={lessonBase} item={item} open={open} />
          )}
          <pre className="max-h-60 overflow-auto p-4 text-xs leading-normal">
            <code>{item.text}</code>
          </pre>
        </article>
      ))}
    </div>
  );
}

type LessonStep = {
  column: number;
  line: number;
  label: string;
  excerpt: string;
  note?: string;
  yes?: LessonStep[];
  no?: LessonStep[];
};
type FunctionLesson = {
  name: string;
  line: number;
  purpose: string;
  parameters: string[];
  form_fields: string[];
  steps: LessonStep[];
  partial: boolean;
};

export function FunctionWalkthrough({
  base,
  item,
  open,
}: {
  base: string;
  item: Pick<Excerpt, "path" | "start_line">;
  open?: (path: string, line: number) => void;
}) {
  const result = useMutation({
    retry: false,
    mutationFn: () => {
      const params = new URLSearchParams({
        path: item.path,
        line: String(item.start_line),
      });
      return api<{ lesson: FunctionLesson | null }>(
        `${base}/function-lesson?${params}`,
      );
    },
  });
  const lesson = result.data?.lesson;
  return (
    <details
      className="border-b border-line px-4 py-3"
      onToggle={(event) => {
        if (event.currentTarget.open && result.isIdle) result.mutate();
      }}
    >
      <summary className="fg-source-link cursor-pointer">
        Walk through this function
      </summary>
      {result.isPending && <p role="status">Reading the function…</p>}
      {result.isError && (
        <p role="alert">
          The walkthrough didn’t load. You can still open the source.
        </p>
      )}
      {result.isSuccess && !lesson && (
        <p role="status">
          No supported Python function starts or continues in this excerpt.
        </p>
      )}
      {lesson && (
        <section
          className="mt-4 space-y-3 break-words"
          aria-label={`Walkthrough: ${lesson.name}`}
        >
          <h3>{lesson.purpose || lesson.name}</h3>
          {lesson.form_fields.length > 0 && (
            <p>
              Form fields read by the code: {lesson.form_fields.join(", ")}.
            </p>
          )}
          {lesson.parameters.length > 0 && (
            <p>Function inputs: {lesson.parameters.join(", ")}.</p>
          )}
          <p className="text-sm text-muted">
            Follow the steps from top to bottom. This reads the code without
            running it.
          </p>
          <LessonSteps
            steps={lesson.steps}
            onLine={open && ((line) => open(item.path, line))}
          />
          {lesson.partial && (
            <p className="text-sm text-muted">
              Some steps need a source read. This is not a complete execution
              trace.
            </p>
          )}
        </section>
      )}
    </details>
  );
}

function LessonSteps({
  steps,
  onLine,
}: {
  steps: LessonStep[];
  onLine?: (line: number) => void;
}) {
  return (
    <ol className="space-y-2 border-l border-line pl-3">
      {steps.map((step) => (
        <li key={`${step.line}-${step.column}`} className="space-y-1">
          <p>{step.label}</p>
          {step.note && (
            <p className="text-sm text-muted">Source comment: {step.note}</p>
          )}
          {step.yes && (
            <details>
              <summary className="cursor-pointer text-sm">If yes</summary>
              <LessonSteps steps={step.yes} onLine={onLine} />
            </details>
          )}
          {!!step.no?.length && (
            <details>
              <summary className="cursor-pointer text-sm">Otherwise</summary>
              <LessonSteps steps={step.no} onLine={onLine} />
            </details>
          )}
          {onLine && (
            <button
              className="fg-source-link text-xs"
              type="button"
              onClick={() => onLine(step.line)}
            >
              See line {step.line}
            </button>
          )}
        </li>
      ))}
    </ol>
  );
}

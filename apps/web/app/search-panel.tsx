"use client";

import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { api } from "./api";
import { BytePredictionLab } from "./byte-prediction";
import { useDepth } from "./depth-context";
import { IndexedStepSource } from "./indexed-step-source";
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
  semantic_coverage?: { indexed: number; total: number } | null;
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
          {search.data.semantic_coverage &&
            search.data.semantic_coverage.indexed <
              search.data.semantic_coverage.total && (
              <p role="status" className="text-sm text-muted">
                Semantic search covered {search.data.semantic_coverage.indexed}{" "}
                of {search.data.semantic_coverage.total} indexed excerpts.
                Keyword results can include other excerpts.
              </p>
            )}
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
          {lessonBase && /\.(py|js|jsx|ts|tsx|mjs|cjs)$/i.test(item.path) && (
            <FunctionWalkthrough base={lessonBase} item={item} open={open} />
          )}
          <details className="retrieved-excerpt">
            <summary>Open the complete retrieved excerpt</summary>
            <pre className="max-h-60 overflow-auto p-4 text-xs leading-normal">
              <code>{item.text}</code>
            </pre>
          </details>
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
          No supported Python or JS/TS function starts or continues in this
          excerpt.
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
          <BytePredictionLab
            base={base}
            path={item.path}
            parameters={lesson.parameters}
            open={open}
          />
          <p className="text-sm text-muted">
            Explore the source steps below. Branches show alternatives; this
            does not run the code.
          </p>
          <FunctionTrace
            base={base}
            steps={lesson.steps}
            path={item.path}
            formFields={lesson.form_fields}
            open={open}
          />
          <details className="function-trace__branch-details">
            <summary>Inspect conditional branches and source notes</summary>
            <LessonSteps
              steps={lesson.steps}
              onLine={open && ((line) => open(item.path, line))}
            />
          </details>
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

function FunctionTrace({
  base,
  steps,
  path,
  formFields,
  open,
}: {
  base: string;
  steps: LessonStep[];
  path: string;
  formFields: string[];
  open?: (path: string, line: number) => void;
}) {
  const { depth: globalDepth } = useDepth();
  const [active, setActive] = useState(0);
  const [depth, setDepth] = useState<Depth>(globalDepth);
  useEffect(() => {
    setDepth(globalDepth);
  }, [globalDepth]);
  const ordered: { step: LessonStep; branch: string }[] = [];
  function collect(items: LessonStep[], branch: string) {
    for (const step of items) {
      ordered.push({ step, branch });
      if (step.yes?.length)
        collect(step.yes, `${branch ? `${branch} → ` : ""}If ${step.excerpt}`);
      if (step.no?.length)
        collect(
          step.no,
          `${branch ? `${branch} → ` : ""}Otherwise (${step.excerpt})`,
        );
    }
  }
  collect(steps, "");
  if (!ordered.length) return null;
  const selected = Math.min(active, ordered.length - 1);
  const current = ordered[selected];
  const post = ordered.findIndex(({ step }) =>
    /request\.method\s*==\s*["']POST["']/.test(step.excerpt),
  );
  const formRead = ordered.findIndex(
    ({ step, branch }) =>
      /request\.form\[/.test(step.excerpt) &&
      /request\.method\s*==\s*["']POST["']/.test(branch),
  );
  const insert = ordered.findIndex(
    ({ step, branch }) =>
      /\bexecute\s*\(\s*["']INSERT INTO\b/i.test(step.excerpt) &&
      /request\.method\s*==\s*["']POST["']/.test(branch),
  );
  const requestLandmarks =
    formFields.length > 0 && post >= 0 && formRead >= 0 && insert >= 0
      ? [
          { index: formRead, label: "Form data" },
          { index: post, label: "POST handler" },
          { index: insert, label: "Database insert" },
        ]
      : null;
  const outline = (
    <ol>
      {ordered.map(({ step }, index) => (
        <li key={`${step.line}-${step.column}`}>
          <button
            type="button"
            aria-current={selected === index ? "step" : undefined}
            onClick={() => setActive(index)}
          >
            {index + 1}. {step.label}
          </button>
        </li>
      ))}
    </ol>
  );
  return (
    <section
      className="function-trace"
      aria-label="Follow the implementation"
      data-request={Boolean(requestLandmarks)}
    >
      <header>
        <fieldset className="journey-depth" aria-label="Trace depth">
          {(["simple", "detailed", "technical"] as const).map((level) => (
            <button
              key={level}
              type="button"
              aria-pressed={depth === level}
              onClick={() => setDepth(level)}
            >
              {level[0].toUpperCase() + level.slice(1)}
            </button>
          ))}
        </fieldset>
        <p className="atlas-eyebrow">Static source</p>
        <h4>
          {requestLandmarks
            ? "Follow the request"
            : "Follow the implementation"}
        </h4>
        <p>
          {requestLandmarks
            ? "See how a submitted form reaches a database write when its checks pass."
            : "Follow the code one step at a time. Branches show alternatives."}
        </p>
      </header>
      <div className="function-trace__layout">
        <nav
          className="function-trace__outline"
          aria-label="Source step outline"
        >
          {requestLandmarks && <h5>Source steps</h5>}
          {outline}
        </nav>
        <details className="function-trace__mobile-outline">
          <summary>Choose a source step</summary>
          {outline}
        </details>
        <div className="function-trace__scene">
          <ol
            className="function-trace__path"
            data-request={Boolean(requestLandmarks)}
          >
            {requestLandmarks
              ? requestLandmarks.map(({ index, label }) => (
                  <li key={label}>
                    <button
                      type="button"
                      aria-current={selected === index ? "step" : undefined}
                      onClick={() => setActive(index)}
                    >
                      <svg
                        className="function-trace__icon"
                        viewBox="0 0 148 156"
                        aria-hidden="true"
                        stroke="#354933"
                        strokeWidth="2.6"
                        fill="#fffaf0"
                      >
                        {index === insert ? (
                          <>
                            <path d="M32 38v79c0 30 84 30 84 0V38" />
                            <ellipse cx="74" cy="38" rx="42" ry="16" />
                            <path
                              fill="none"
                              d="M32 65c0 21 84 21 84 0M32 92c0 21 84 21 84 0"
                            />
                            <path stroke="#c28a19" d="M110 16l6-12m4 17 14-9" />
                          </>
                        ) : (
                          <>
                            <rect
                              x="9"
                              y={index === post ? 35 : 6}
                              width="130"
                              height={index === post ? 100 : 144}
                              rx="7"
                            />
                            {index === post ? (
                              <>
                                <path d="M9 72h130" />
                                <text
                                  x="74"
                                  y="60"
                                  textAnchor="middle"
                                  fill="#234130"
                                  stroke="none"
                                  fontSize="17"
                                  fontFamily="monospace"
                                >
                                  POST
                                </text>
                                <circle
                                  cx="74"
                                  cy="104"
                                  r="19"
                                  strokeWidth="8"
                                  strokeDasharray="8 7"
                                />
                                <circle cx="74" cy="104" r="8" />
                                <path
                                  stroke="#ce931a"
                                  d="M73 24V6m-11 19-9-13m32 13 8-13"
                                />
                              </>
                            ) : (
                              <>
                                <path d="M9 25h130M20 16h5m5 0h5m5 0h5" />
                                {formFields.slice(0, 2).map((field, i) => (
                                  <g
                                    key={field}
                                    transform={"translate(0 " + i * 40 + ")"}
                                  >
                                    <text
                                      x="24"
                                      y="42"
                                      fill="#234130"
                                      stroke="none"
                                      fontSize="12"
                                    >
                                      {field.slice(0, 14)}
                                    </text>
                                    <rect
                                      x="24"
                                      y="47"
                                      width="100"
                                      height="18"
                                      rx="4"
                                      strokeWidth="1"
                                    />
                                  </g>
                                ))}
                                <rect
                                  x="44"
                                  y="116"
                                  width="60"
                                  height="22"
                                  rx="5"
                                  fill="#325b38"
                                />
                                <text
                                  x="74"
                                  y="131"
                                  textAnchor="middle"
                                  fill="#fffaf0"
                                  stroke="none"
                                  fontSize="12"
                                >
                                  Submit
                                </text>
                              </>
                            )}
                          </>
                        )}
                      </svg>
                      <strong>{label}</strong>
                      <small>
                        {label === "Form data"
                          ? formFields.join(", ")
                          : index === post
                            ? "Check the request method."
                            : "Write a row on the valid branch."}
                      </small>
                    </button>
                  </li>
                ))
              : ordered.map(
                  ({ step, branch }, index) =>
                    Math.abs(index - selected) <= 1 && (
                      <li key={`${step.line}-${step.column}`}>
                        <button
                          type="button"
                          aria-current={selected === index ? "step" : undefined}
                          onClick={() => setActive(index)}
                        >
                          <span>{index + 1}</span>
                          <TraceStepIcon excerpt={step.excerpt} />
                          {step.label}
                          {branch && <small>{branch}</small>}
                        </button>
                      </li>
                    ),
                )}
          </ol>
          {requestLandmarks && (
            <div className="function-trace__form-data">
              <h5>
                {selected === post
                  ? "Which requests enter?"
                  : selected === insert
                    ? "What gets written?"
                    : "Form data"}
              </h5>
              <p aria-live="polite">
                {selected === post
                  ? "Only POST enters this branch."
                  : selected === insert
                    ? "The insert asks the database to store a row. Success is unknown."
                    : current.step.label}
              </p>
              {depth !== "simple" && <code>{current.step.excerpt}</code>}
              <ul>
                {formFields.map((field) => (
                  <li key={field}>
                    <code>{field}</code>
                  </li>
                ))}
              </ul>
              <p>
                The actual value of each field depends on the submitted form.
              </p>
            </div>
          )}
        </div>
        <div className="function-trace__source">
          {depth !== "technical" && (
            <>
              <h4>
                {depth === "simple" ? "What happens here" : "Implementation"}
              </h4>
              <p>{current.step.label}</p>
              {depth === "detailed" && <code>{current.step.excerpt}</code>}
              <button
                className="fg-source-link"
                type="button"
                onClick={() => setDepth("technical")}
              >
                Show indexed source
              </button>
            </>
          )}
          <div hidden={depth !== "technical"}>
            <IndexedStepSource
              base={base}
              path={path}
              line={current.step.line}
              open={open}
            />
          </div>
          {depth !== "simple" && current.branch && <p>{current.branch}</p>}
          {!requestLandmarks && formFields.length > 0 && (
            <p>
              Form fields read in this function: {formFields.join(", ")}. Values
              are not shown or sent.
            </p>
          )}
        </div>
      </div>
      <footer>
        <button
          type="button"
          className="action"
          disabled={selected === 0}
          onClick={() => setActive(selected - 1)}
        >
          <span aria-hidden="true">← </span>Previous
        </button>
        <span>
          Source step {selected + 1} of {ordered.length}
        </span>
        <button
          type="button"
          className="action"
          disabled={selected === ordered.length - 1}
          onClick={() => setActive(selected + 1)}
        >
          Next<span aria-hidden="true"> →</span>
        </button>
      </footer>
    </section>
  );
}

function TraceStepIcon({ excerpt }: { excerpt: string }) {
  const storage = /\b(?:execute|commit|insert|save)\b/i.test(excerpt);
  const decision = /\b(?:if|not|==|!=|method)\b/.test(excerpt);
  return (
    <svg
      className="function-trace__icon"
      viewBox="0 0 72 72"
      aria-hidden="true"
    >
      {storage ? (
        <>
          <ellipse
            cx="36"
            cy="18"
            rx="23"
            ry="8"
            fill="#e7ecd9"
            stroke="#31543b"
            strokeWidth="2"
          />
          <path
            d="M13 18v34c0 11 46 11 46 0V18M13 35c0 11 46 11 46 0"
            fill="none"
            stroke="#31543b"
            strokeWidth="2"
          />
        </>
      ) : decision ? (
        <>
          <path
            d="M36 7 62 34 36 61 10 34Z"
            fill="#f3ead4"
            stroke="#31543b"
            strokeWidth="2"
          />
          <path
            d="M36 20v18m0 7v2"
            stroke="#ad7b21"
            strokeWidth="3"
            strokeLinecap="round"
          />
        </>
      ) : (
        <>
          <rect
            x="12"
            y="8"
            width="48"
            height="55"
            rx="3"
            fill="#fffaf0"
            stroke="#31543b"
            strokeWidth="2"
          />
          <path
            d="M21 22h30M21 31h25M21 40h30M21 49h20"
            stroke="#819276"
            strokeWidth="2"
          />
        </>
      )}
    </svg>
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

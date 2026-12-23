"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { useDepth } from "./depth-context";
import {
  ExecutionFactPractice,
  executionFactKey,
  selectLessonExecutionFact,
} from "./execution-fact-practice";
import {
  MembershipExperiment,
  MembershipPrediction,
} from "./field-experiments";
import {
  buildLessonEvidenceModel,
  LessonEvidenceVisual,
} from "./lesson-evidence-visual";
import {
  deriveLessonFillCodeExercise,
  fillCodeExerciseKey,
  LessonFillCodeExercise,
} from "./lesson-fill-code";
import { type Depth, DepthSelect } from "./teaching";

export type LessonFocus = {
  id: string;
  path?: string;
  line?: number;
  depth?: Depth;
};
type Evidence = {
  id: string;
  path: string;
  start_line: number;
  end_line: number;
  observation: string;
  content?: string;
  partial?: boolean;
};
type Generation<T> = {
  status: string;
  cached: boolean;
  message: string | null;
  data: T | null;
};
type Feedback = {
  outcome: string;
  feedback: string;
  next_step: string;
  evidence_ids: string[];
  results: { id: string; status: string; explanation: string }[];
};
type Attempt = {
  id: string;
  concept_id: string;
  concept_name?: string;
  version_id: string;
  created_at: string;
  details: {
    answer: string;
    exercise: { prompt: string };
    criteria: Record<string, string>;
    focus?: { path?: string; line?: number };
    evaluation?: Generation<Feedback>;
  };
};
type Review = {
  concept_id: string;
  name: string;
  due_at: string;
  reason: "source_changed" | "practice_interval";
  focus?: { path?: string; line?: number } | null;
};
export type Activity = {
  states: Record<string, string>;
  reviews: Review[];
  attempts: Attempt[];
  recently_explored?: {
    id: string;
    name: string;
    explored_at: string;
    focus?: { path?: string; line?: number; depth?: Depth } | null;
  }[];
  recent: { id: string; name: string; first_seen: string }[];
};
type Lesson = {
  concept: { id: string; name: string; description: string; aliases: string[] };
  outline?: {
    definition: string;
    explanation?: string;
    why?: string;
    example?: string;
    misconceptions?: string[];
    tradeoffs?: string[];
    observation: string;
    evidence_id: string;
    walkthrough: string[];
    alternatives?: string[];
    what_if?: string;
    limitation: string;
  };
  evidence: Evidence[];
  generation: Generation<{
    meaning: string;
    why: string;
    tradeoffs: string[];
    misconceptions: string[];
    example: string;
    limitations: string[];
    observations: { text: string; evidence_ids: string[] }[];
    walkthrough?: { text: string; evidence_ids: string[] }[];
    alternatives?: string[];
    what_if?: string;
  }>;
  exercise: { id: string; prompt: string; hint: string };
  execution_fact?: unknown;
  capabilities: { id: string; name: string }[];
  changed_paths: string[];
  projects: { id: string; name: string }[];
  related: {
    id: string;
    name: string;
    prerequisite: boolean;
    indexed: boolean;
    relationship?: "prerequisite" | "next_topic" | "related";
    state?: string;
  }[];
  saved_walkthrough: { text: string; evidence_id: string } | null;
};

export function useLearningActivity(base: string, enabled = true) {
  return useQuery({
    queryKey: [base, "learning-activity"],
    queryFn: () => api<Activity>(`${base}/learning`),
    enabled,
  });
}

const labels: Record<string, string> = {
  correct: "Demonstrated in this exercise",
  partially_correct: "Partially correct",
  incorrect: "Misconception to revisit",
  insufficient_information: "Not enough information to assess",
  met: "Understood",
  partial: "Partly addressed",
  missing: "Missing detail",
  contradicted: "Misconception",
};

export function ReflectionFeedback({
  attempt,
  cite,
}: {
  attempt: Attempt;
  cite?: (id: string) => React.ReactNode;
}) {
  const evaluation = attempt.details.evaluation;
  const feedback = evaluation?.data;
  if (!feedback) {
    return (
      <p role="status" className="text-sm text-muted">
        Reflection saved.{" "}
        {evaluation?.message ??
          (evaluation?.status === "unavailable"
            ? "AI feedback is unavailable for this repository."
            : "No assessment was made.")}
      </p>
    );
  }
  return (
    <section
      className="reflection-feedback space-y-2"
      aria-label="Reflection feedback"
      role="status"
    >
      <h3 className="font-semibold">{labels[feedback.outcome]}</h3>
      <p>{feedback.feedback}</p>
      <ul className="space-y-2">
        {feedback.results.map((result) => (
          <li key={result.id} className="text-sm">
            <strong>{labels[result.status]}</strong> ·{" "}
            {attempt.details.criteria[result.id]}
            <p className="text-muted">{result.explanation}</p>
          </li>
        ))}
      </ul>
      <p>
        <strong>Next exploration</strong> · {feedback.next_step}
      </p>
      {cite && feedback.evidence_ids.map(cite)}
    </section>
  );
}

export function LessonPanel({
  base,
  focus,
  back,
  open,
  choose,
  openCapability,
  openChanges,
  askLesson,
}: {
  base: string;
  focus: LessonFocus;
  back: () => void;
  open: (path: string, line: number) => void;
  choose: (focus: LessonFocus) => void;
  openCapability: (id: string) => void;
  openChanges: () => void;
  askLesson: (question: string, depth: Depth) => void;
}) {
  const client = useQueryClient();
  const { depth: defaultDepth, setDepth: setDefaultDepth } = useDepth();
  const [selectedDepth, setDepth] = useState<Depth>();
  const depth = selectedDepth ?? focus.depth ?? defaultDepth;
  const root = `${base}/learning/${encodeURIComponent(focus.id)}`;
  const params = new URLSearchParams();
  if (focus.path) params.set("path", focus.path);
  if (focus.line) params.set("line", String(focus.line));
  params.set("depth", depth);
  const key = [root, params.toString()];
  const query = useQuery({
    queryKey: key,
    queryFn: () => api<Lesson>(`${root}?${params}`),
    staleTime: Infinity,
  });
  const [answers, setAnswers] = useState<Partial<Record<Depth, string>>>({});
  const answer = answers[depth] ?? "";
  const setAnswer = (value: string) =>
    setAnswers((current) => ({ ...current, [depth]: value }));
  const [share, setShare] = useState(false);
  const [hints, setHints] = useState<Partial<Record<Depth, boolean>>>({});
  const hint = hints[depth] ?? false;
  const setHint = (value: boolean) =>
    setHints((current) => ({ ...current, [depth]: value }));
  const hintOpenedRef = useRef<Set<string>>(new Set());
  const hintStorageKey = (exerciseId: string) =>
    `understood:reflection-hint:${exerciseId}`;
  const readPersistedHintOpened = (
    exerciseId: string,
  ): { known: true; opened: boolean } | { known: false } => {
    if (hintOpenedRef.current.has(exerciseId)) {
      return { known: true, opened: true };
    }
    try {
      const storageKey = hintStorageKey(exerciseId);
      const value = localStorage.getItem(storageKey);
      if (value === "1") {
        hintOpenedRef.current.add(exerciseId);
        return { known: true, opened: true };
      }
      if (value === "0") {
        return { known: true, opened: false };
      }
      return { known: false };
    } catch {
      return { known: false };
    }
  };
  const markHintOpened = (exerciseId: string) => {
    hintOpenedRef.current.add(exerciseId);
    try {
      localStorage.setItem(hintStorageKey(exerciseId), "1");
    } catch {
      // Still tracked in memory for the current session.
    }
  };
  const [attempts, setAttempts] = useState<Partial<Record<Depth, Attempt>>>({});
  const attempt = attempts[depth];
  const lastMarked = useRef<string | undefined>(undefined);
  const recordExplored = useRef(
    (
      rootPath: string,
      payload: { path?: string; line?: number; depth: Depth },
    ) =>
      api<Activity>(`${rootPath}/activity`, {
        method: "POST",
        body: JSON.stringify({
          action: "explored",
          ...(payload.path ? { path: payload.path } : {}),
          ...(payload.line && payload.line >= 1 ? { line: payload.line } : {}),
          depth: payload.depth,
        }),
      }),
  );
  const opened = !!query.data;
  const markKey = `${root}|${focus.path ?? ""}|${focus.line ?? ""}|${depth}`;
  useEffect(() => {
    if (!opened || lastMarked.current === markKey) return;
    lastMarked.current = markKey;
    void recordExplored
      .current(root, { path: focus.path, line: focus.line, depth })
      .then(
        (data) => {
          client.setQueryData([base, "learning-activity"], data);
          void client.invalidateQueries({
            queryKey: ["mastery-evidence", base],
          });
          void client.invalidateQueries({ queryKey: [base, "curriculum"] });
        },
        () => {
          if (lastMarked.current === markKey) lastMarked.current = undefined;
        },
      );
  }, [base, client, depth, focus.line, focus.path, markKey, opened, root]);
  const generate = useMutation({
    mutationFn: () =>
      api<Lesson>(`${root}/generate`, {
        method: "POST",
        body: JSON.stringify({ path: focus.path, line: focus.line, depth }),
      }),
    onSuccess: (data) => client.setQueryData(key, data),
  });
  const submit = useMutation({
    mutationFn: (body: {
      attempt_id: string;
      exercise_id: string;
      answer: string;
      evaluate: boolean;
      depth: Depth;
      hints_used?: number;
    }) =>
      api<Attempt>(`${root}/reflections`, {
        method: "POST",
        body: JSON.stringify({
          ...body,
          path: focus.path,
          line: focus.line,
        }),
      }),
    onSuccess: (data, variables) => {
      setAttempts((current) => ({ ...current, [variables.depth]: data }));
      setAnswers((current) => ({ ...current, [variables.depth]: "" }));
      setShare(false);
      void client.invalidateQueries({ queryKey: [base, "learning-activity"] });
      void client.invalidateQueries({ queryKey: ["mastery-evidence", base] });
      void client.invalidateQueries({ queryKey: [base, "curriculum"] });
    },
  });
  const activeExerciseId = query.data?.exercise.id;
  useEffect(() => {
    if (!activeExerciseId || hintOpenedRef.current.has(activeExerciseId))
      return;
    try {
      const storageKey = `understood:reflection-hint:${activeExerciseId}`;
      const existing = localStorage.getItem(storageKey);
      if (existing === "1") {
        hintOpenedRef.current.add(activeExerciseId);
      } else if (existing === null) {
        localStorage.setItem(storageKey, "0");
      }
    } catch {
      // Storage unavailable: keep hint state unknown unless opened in session.
    }
  }, [activeExerciseId]);
  const { reset: resetGenerate } = generate;
  const { reset: resetSubmit } = submit;
  const focusKey = `${root}|${focus.path ?? ""}|${focus.line ?? ""}`;
  const lastFocusKey = useRef(focusKey);
  const lessonRootRef = useRef<HTMLDivElement | null>(null);
  const [openDetails, setOpenDetails] = useState<Record<string, boolean>>({});
  const pendingDepthAnchorRef = useRef<{
    sectionId: string | null;
    offsetTop: number;
    scrollY: number;
  } | null>(null);
  const captureDepthAnchor = () => {
    const container = lessonRootRef.current;
    if (!container || typeof window === "undefined") return;
    const sections = Array.from(
      container.querySelectorAll<HTMLElement>("[data-lesson-section]"),
    );
    const active = document.activeElement;
    const focusedSection =
      active instanceof HTMLElement
        ? active.closest<HTMLElement>("[data-lesson-section]")
        : null;
    let target =
      focusedSection && container.contains(focusedSection)
        ? focusedSection
        : null;
    if (!target) {
      let bestDistance = Number.POSITIVE_INFINITY;
      for (const section of sections) {
        const rect = section.getBoundingClientRect();
        if (rect.height === 0) continue;
        const distance = Math.abs(rect.top);
        if (rect.bottom >= 0 && distance < bestDistance) {
          bestDistance = distance;
          target = section;
        }
      }
    }
    pendingDepthAnchorRef.current = {
      sectionId: target?.dataset.lessonSection ?? null,
      offsetTop: target ? target.getBoundingClientRect().top : 0,
      scrollY: window.scrollY,
    };
  };
  useEffect(() => {
    if (lastFocusKey.current === focusKey) return;
    lastFocusKey.current = focusKey;
    setDepth(undefined);
    setHints({});
    setShare(false);
    resetGenerate();
    resetSubmit();
    setOpenDetails({});
    pendingDepthAnchorRef.current = null;
  }, [focusKey, resetGenerate, resetSubmit]);
  useEffect(() => {
    const anchor = pendingDepthAnchorRef.current;
    if (!query.data || !anchor || typeof window === "undefined") return;
    const frame = window.requestAnimationFrame(() => {
      const container = lessonRootRef.current;
      const target = anchor.sectionId
        ? container?.querySelector<HTMLElement>(
            `[data-lesson-section="${anchor.sectionId}"]`,
          )
        : null;
      const reducedMotion =
        window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ??
        false;
      const behavior: ScrollBehavior = reducedMotion ? "auto" : "instant";
      if (target) {
        const delta = target.getBoundingClientRect().top - anchor.offsetTop;
        if (Math.abs(delta) > 1) {
          window.scrollBy({ top: delta, behavior });
        }
      } else {
        const maxScroll = Math.max(
          0,
          document.documentElement.scrollHeight - window.innerHeight,
        );
        window.scrollTo({
          top: Math.min(anchor.scrollY, maxScroll),
          behavior,
        });
      }
      pendingDepthAnchorRef.current = null;
    });
    return () => window.cancelAnimationFrame(frame);
  }, [query.data]);
  const lesson = query.data;
  const detail = lesson?.generation.data;
  const fillCodeExercise = lesson
    ? deriveLessonFillCodeExercise(lesson.evidence, focus.path, {
        focusLine: focus.line,
        conceptId: lesson.concept.id,
      })
    : undefined;
  const evidenceVisualModel = lesson
    ? buildLessonEvidenceModel({
        conceptId: lesson.concept.id,
        conceptName: lesson.concept.name,
        evidence: lesson.evidence,
        observations: detail?.observations,
        focusPath: focus.path,
        focusLine: focus.line,
        mode: detail ? "generated" : lesson.outline ? "outline" : "indexed",
      })
    : undefined;
  const executionFact = lesson
    ? selectLessonExecutionFact(lesson.execution_fact, {
        conceptId: lesson.concept.id,
        focusPath: focus.path,
        focusLine: focus.line,
        evidenceIds: lesson.evidence.map((item) => item.id),
      })
    : undefined;
  function cite(id: string) {
    const evidence = lesson?.evidence.find((item) => item.id === id);
    return (
      evidence && (
        <button
          key={id}
          type="button"
          className="lesson-citation"
          onClick={() => open(evidence.path, evidence.start_line)}
        >
          {evidence.path}:{evidence.start_line}
        </button>
      )
    );
  }
  const error = query.error ?? generate.error ?? submit.error;
  return (
    <div ref={lessonRootRef} className="fg-lesson space-y-4">
      {query.isPending && <p role="status">Loading indexed lesson…</p>}
      {error && (
        <p role="alert" className="text-warn">
          {error.message}
        </p>
      )}
      {lesson && (
        <>
          <div className="fg-lesson-hero space-y-2">
            <p className="fg-kicker">Contextual lesson</p>
            <h2 className="text-2xl font-semibold">{lesson.concept.name}</h2>
            <button
              type="button"
              className="action"
              disabled={!lesson.evidence.length}
              onClick={() => {
                const source = lesson.evidence[0];
                if (!source) return;
                askLesson(
                  `Explain ${lesson.concept.name} in ${source.path}:${source.start_line} at ${depth} depth. How does it work in this project?`,
                  depth,
                );
              }}
            >
              Ask about this lesson
            </button>
            <fieldset
              disabled={generate.isPending || submit.isPending}
              onChangeCapture={captureDepthAnchor}
            >
              <legend className="sr-only">Learning preference</legend>
              <DepthSelect
                label="Lesson depth"
                value={depth}
                change={(next) => {
                  setDepth(next);
                  setDefaultDepth(next);
                  setShare(false);
                  generate.reset();
                  submit.reset();
                }}
              />
            </fieldset>
            <p className="fg-lesson-lede">
              {detail?.meaning ?? lesson.concept.description}
            </p>
            <p className="fg-lesson-status" role="status">
              {lesson.generation.cached ? "Saved " : ""}
              {lesson.generation.status === "partial"
                ? "partial lesson"
                : detail
                  ? "contextual lesson"
                  : lesson.generation.status === "unavailable"
                    ? "AI lesson unavailable"
                    : "From indexed source"}
            </p>
            {lesson.generation.message && (
              <p role="status" className="text-sm text-muted">
                {lesson.generation.message}
              </p>
            )}
            {!detail && lesson.generation.status !== "unavailable" && (
              <button
                type="button"
                className="action"
                disabled={generate.isPending || submit.isPending}
                onClick={() => generate.mutate()}
              >
                {generate.isPending
                  ? "Generating…"
                  : "Generate contextual lesson"}
              </button>
            )}
          </div>
          {!detail && lesson.outline && (
            <section
              className="fg-lesson-section space-y-3"
              aria-label="Source walkthrough"
              data-lesson-section="walkthrough"
            >
              <h3>Explore the source</h3>
              <p className="text-sm text-muted">
                The explanation, example, trade-offs, and misconceptions below
                describe general concepts. The indexed observation links to this
                project's source.
              </p>
              {lesson.outline.explanation && (
                <p>{lesson.outline.explanation}</p>
              )}
              {lesson.outline.why && (
                <p>
                  <strong>Why developers use it</strong> · {lesson.outline.why}
                </p>
              )}
              {lesson.outline.example && (
                <p>
                  <strong>General example</strong> · {lesson.outline.example}
                </p>
              )}
              {!!lesson.outline.misconceptions?.length && (
                <div>
                  <h4>Common misconceptions</h4>
                  <ul>
                    {lesson.outline.misconceptions.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}
              {!!lesson.outline.tradeoffs?.length && (
                <div>
                  <h4>Trade-offs</h4>
                  <ul>
                    {lesson.outline.tradeoffs.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}
              <p>{lesson.outline.observation}</p>
              {cite(lesson.outline.evidence_id)}
              <ol>
                {lesson.outline.walkthrough.map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ol>
              {!!lesson.outline.alternatives?.length && (
                <div className="space-y-2">
                  <h4>Other approaches</h4>
                  <p className="text-sm text-muted">
                    These are general alternatives, not claims about the choices
                    made in this project.
                  </p>
                  <ul>
                    {lesson.outline.alternatives.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}
              {lesson.outline.what_if && (
                <div className="space-y-1">
                  <h4>Consider a change</h4>
                  <p>{lesson.outline.what_if}</p>
                  {cite(lesson.outline.evidence_id)}
                </div>
              )}
              <p className="text-sm text-muted">{lesson.outline.limitation}</p>
            </section>
          )}
          {lesson.evidence[0]?.content && (
            <section
              className="fg-lesson-section space-y-2"
              aria-label="Selected source excerpt"
              data-lesson-section="selected-source"
            >
              <h3>Selected source</h3>
              {cite(lesson.evidence[0].id)}
              <pre>
                <code>{lesson.evidence[0].content}</code>
              </pre>
              {lesson.evidence[0].partial && (
                <p className="text-sm text-muted">
                  The excerpt is shortened. Open the source for its full
                  context.
                </p>
              )}
            </section>
          )}
          {evidenceVisualModel && (
            <LessonEvidenceVisual
              key={evidenceVisualModel.lessonKey}
              model={evidenceVisualModel}
              onOpen={open}
            />
          )}
          {lesson.concept.id === "comprehensions" && <MembershipExperiment />}
          {detail && (
            <details
              className="fg-lesson-reading"
              data-lesson-section="concept-depth"
              open={openDetails["concept-depth"] ?? false}
              onToggle={(event) => {
                const isOpen = event.currentTarget.open;
                setOpenDetails((current) =>
                  current["concept-depth"] === isOpen
                    ? current
                    : { ...current, "concept-depth": isOpen },
                );
              }}
            >
              <summary>The concept in depth</summary>
              {detail && (
                <>
                  <p>
                    <strong>Why developers use it</strong> · {detail.why}
                  </p>
                  {detail.tradeoffs.length > 0 && (
                    <p>
                      <strong>Trade-offs</strong> · {detail.tradeoffs.join(" ")}
                    </p>
                  )}
                  {detail.misconceptions.length > 0 && (
                    <p>
                      <strong>Common misconceptions</strong> ·{" "}
                      {detail.misconceptions.join(" ")}
                    </p>
                  )}
                  <p>
                    <strong>Hypothetical example</strong> · {detail.example}
                  </p>
                </>
              )}
            </details>
          )}
          <section
            className="fg-lesson-section space-y-3 border-t border-line pt-4"
            data-lesson-section="implementation"
          >
            <h3 className="font-semibold">In this implementation</h3>
            {detail?.observations.map((item) => (
              <div key={item.text}>
                <p>{item.text}</p>
                {item.evidence_ids.map(cite)}
              </div>
            ))}
            {detail?.limitations.map((item) => (
              <p className="text-sm text-muted" key={item}>
                {item}
              </p>
            ))}
            {lesson.saved_walkthrough && (
              <div>
                <p>
                  From a saved walkthrough · {lesson.saved_walkthrough.text}
                </p>
                {cite(lesson.saved_walkthrough.evidence_id)}
              </div>
            )}
            {!detail && !lesson.outline && lesson.evidence[0] && (
              <div>
                <p>{lesson.evidence[0].observation}</p>
                {cite(lesson.evidence[0].id)}
              </div>
            )}
            {lesson.evidence.length > (detail ? 0 : 1) && (
              <details
                data-lesson-section="all-excerpts"
                open={openDetails["all-excerpts"] ?? false}
                onToggle={(event) => {
                  const isOpen = event.currentTarget.open;
                  setOpenDetails((current) =>
                    current["all-excerpts"] === isOpen
                      ? current
                      : { ...current, "all-excerpts": isOpen },
                  );
                }}
              >
                <summary className="cursor-pointer">
                  {detail ? "All source excerpts" : "More source excerpts"}
                </summary>
                {(detail ? lesson.evidence : lesson.evidence.slice(1)).map(
                  (item) => (
                    <div key={item.id} className="mt-2 space-y-1">
                      <p className="text-sm text-muted">{item.observation}</p>
                      {cite(item.id)}
                      {item.content && (
                        <pre>
                          <code>{item.content}</code>
                        </pre>
                      )}
                      {item.partial && (
                        <p className="text-sm text-muted">
                          The excerpt is shortened. Open the source for its full
                          context.
                        </p>
                      )}
                    </div>
                  ),
                )}
              </details>
            )}
            {lesson.capabilities.map((item) => (
              <button
                type="button"
                className="action mr-2"
                key={item.id}
                onClick={() => openCapability(item.id)}
              >
                Explore {item.name}
              </button>
            ))}
            {lesson.changed_paths.length > 0 && (
              <button type="button" className="action" onClick={openChanges}>
                View related changes
              </button>
            )}
          </section>
          {!!detail?.walkthrough?.length && (
            <section className="fg-lesson-section space-y-3">
              <h3>Follow the code</h3>
              <ol>
                {detail.walkthrough.map((step) => (
                  <li key={step.text}>
                    <p>{step.text}</p>
                    {step.evidence_ids.map(cite)}
                  </li>
                ))}
              </ol>
            </section>
          )}
          {!!detail?.alternatives?.length && (
            <section className="fg-lesson-section space-y-3">
              <h3>Other approaches</h3>
              <p className="text-sm text-muted">
                These are general alternatives, not claims about the choices
                made in this project.
              </p>
              <ul>
                {detail.alternatives.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </section>
          )}
          {detail?.what_if && (
            <section className="fg-lesson-section space-y-1">
              <h3>Consider a change</h3>
              <p>{detail.what_if}</p>
              {lesson.evidence[0] && cite(lesson.evidence[0].id)}
            </section>
          )}
          {executionFact && (
            <ExecutionFactPractice
              key={executionFactKey(executionFact, {
                depth,
                focusPath: focus.path,
                focusLine: focus.line,
              })}
              fact={executionFact}
              onOpen={open}
            />
          )}
          {lesson.concept.id === "comprehensions" && !executionFact && (
            <MembershipPrediction />
          )}
          {fillCodeExercise && (
            <LessonFillCodeExercise
              key={fillCodeExerciseKey(fillCodeExercise)}
              exercise={fillCodeExercise}
              onOpen={open}
            />
          )}
          <section
            className="fg-lesson-section space-y-3 border-t border-line pt-4"
            data-lesson-section="reflection"
          >
            <h3 className="font-semibold">Reflect in your own words</h3>
            <p>{lesson.exercise.prompt}</p>
            <button
              type="button"
              className="action"
              aria-expanded={hint}
              onClick={() => {
                const next = !hint;
                if (next) markHintOpened(lesson.exercise.id);
                setHint(next);
              }}
            >
              {hint ? "Hide hint" : "Show hint"}
            </button>
            {hint && (
              <p className="text-sm text-muted">{lesson.exercise.hint}</p>
            )}
            <form
              className="space-y-3"
              onSubmit={(event) => {
                event.preventDefault();
                if (!answer.trim()) return;
                const hintState = readPersistedHintOpened(lesson.exercise.id);
                submit.mutate({
                  attempt_id: crypto.randomUUID(),
                  exercise_id: lesson.exercise.id,
                  answer: answer.trim(),
                  evaluate: share,
                  depth,
                  ...(hintState.known
                    ? { hints_used: hintState.opened ? 1 : 0 }
                    : {}),
                });
              }}
            >
              <label className="field">
                Your explanation
                <textarea
                  rows={4}
                  maxLength={2200}
                  value={answer}
                  onChange={(event) => setAnswer(event.target.value)}
                />
              </label>
              {lesson.generation.status !== "unavailable" && (
                <label className="flex gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={share}
                    onChange={(event) => setShare(event.target.checked)}
                  />
                  Request AI feedback and send my response and the cited source
                  to the configured provider.
                </label>
              )}
              <button
                type="submit"
                className="action fg-primary"
                disabled={
                  !answer.trim() || submit.isPending || generate.isPending
                }
              >
                {submit.isPending
                  ? "Saving…"
                  : share
                    ? "Submit for feedback"
                    : "Save reflection"}
              </button>
            </form>
            {attempt && <ReflectionFeedback attempt={attempt} cite={cite} />}
          </section>
          <button type="button" className="action" onClick={back}>
            All project concepts
          </button>
          {lesson.related.length > 0 &&
            (() => {
              const stateText = (state?: string): string | undefined => {
                if (state === "not_started") return "not yet explored";
                if (state === "explored") return "explored";
                if (state === "practiced") return "practiced";
                if (state === "demonstrated")
                  return "demonstrated in prior exercise";
                if (state === "review_due") return "review due";
                return undefined;
              };
              const kindOf = (item: Lesson["related"][number]) =>
                item.relationship ??
                (item.prerequisite ? "prerequisite" : "related");
              const groups = [
                {
                  key: "prerequisites",
                  title: "Prerequisites",
                  items: lesson.related.filter(
                    (item) => kindOf(item) === "prerequisite",
                  ),
                },
                {
                  key: "next",
                  title: "Recommended next",
                  items: lesson.related.filter(
                    (item) => kindOf(item) === "next_topic" && item.indexed,
                  ),
                },
                {
                  key: "other",
                  title: "Other indexed topics",
                  items: lesson.related.filter(
                    (item) =>
                      kindOf(item) === "related" ||
                      (kindOf(item) === "next_topic" && !item.indexed),
                  ),
                },
              ].filter((group) => group.items.length > 0);
              return (
                <section className="space-y-3" aria-label="Related concepts">
                  <h3 className="font-semibold">Related concepts</h3>
                  {groups.map((group) => (
                    <div key={group.key} className="space-y-1">
                      <h4 className="text-sm font-medium text-muted">
                        {group.title}
                      </h4>
                      <ul className="flex flex-wrap gap-2">
                        {group.items.map((item) => {
                          const stateLabel = stateText(item.state);
                          return (
                            <li
                              key={item.id}
                              className="flex flex-wrap items-center gap-1.5"
                            >
                              {item.indexed ? (
                                <>
                                  <button
                                    type="button"
                                    className="action"
                                    onClick={() => choose({ id: item.id })}
                                  >
                                    {item.name}
                                  </button>
                                  {stateLabel && (
                                    <span className="text-sm text-muted">
                                      {stateLabel}
                                    </span>
                                  )}
                                </>
                              ) : (
                                <span className="text-sm text-muted">
                                  {item.name} ·{" "}
                                  {kindOf(item) === "prerequisite"
                                    ? "prerequisite (not indexed)"
                                    : "not indexed"}
                                </span>
                              )}
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  ))}
                </section>
              );
            })()}
          {lesson.projects.length > 1 && (
            <p className="text-sm text-muted">
              Also encountered across{" "}
              {lesson.projects.map((item) => item.name).join(", ")}.
            </p>
          )}
        </>
      )}
    </div>
  );
}

export function LearningHistory({
  activity,
  openAttempt,
}: {
  activity?: Activity;
  openAttempt: (version: string, focus: LessonFocus) => void;
}) {
  if (!activity?.attempts.length) return null;
  return (
    <section className="learn-log space-y-3">
      <h2 className="text-xl font-semibold">Recent practice</h2>
      {activity.attempts.map((attempt) => (
        <details
          className="space-y-2 border-b border-line pb-3"
          key={attempt.id}
        >
          <summary className="cursor-pointer">
            {attempt.concept_name} ·{" "}
            {new Date(attempt.created_at).toLocaleDateString()} ·{" "}
            {labels[attempt.details.evaluation?.data?.outcome ?? ""] ??
              "Saved reflection"}
          </summary>
          <p className="text-sm text-muted">
            {attempt.details.exercise.prompt}
          </p>
          <p className="whitespace-pre-wrap">{attempt.details.answer}</p>
          <ReflectionFeedback attempt={attempt} />
          <button
            type="button"
            className="action"
            onClick={() =>
              openAttempt(attempt.version_id, {
                id: attempt.concept_id,
                ...attempt.details.focus,
              })
            }
          >
            Open original lesson
          </button>
        </details>
      ))}
    </section>
  );
}

export function LearningReviews({
  base,
  activity,
  choose,
}: {
  base: string;
  activity?: Activity;
  choose: (focus: LessonFocus) => void;
}) {
  const client = useQueryClient();
  const update = useMutation({
    mutationFn: ({ id, action }: { id: string; action: string }) =>
      api<Activity>(`${base}/learning/${encodeURIComponent(id)}/activity`, {
        method: "POST",
        body: JSON.stringify({ action }),
      }),
    onSuccess: (data) => {
      client.setQueryData([base, "learning-activity"], data);
      void client.invalidateQueries({ queryKey: ["mastery-evidence", base] });
      void client.invalidateQueries({ queryKey: [base, "curriculum"] });
    },
  });
  if (!activity?.reviews.length) return null;
  return (
    <section className="learn-log space-y-3">
      <h2 className="text-xl font-semibold">Review suggestions</h2>
      {activity.reviews.map((item) => (
        <div
          className="space-y-2 border-b border-line pb-3"
          key={item.concept_id}
        >
          <p>
            <strong>{item.name}</strong> ·{" "}
            {item.reason === "source_changed"
              ? "The implementation evidence changed."
              : "Time to revisit this reflection."}
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="action"
              onClick={() => choose({ id: item.concept_id, ...item.focus })}
            >
              Review lesson
            </button>
            {(["reviewed", "postponed", "dismissed"] as const).map((action) => (
              <button
                type="button"
                className="action"
                key={action}
                disabled={update.isPending}
                onClick={() => update.mutate({ id: item.concept_id, action })}
              >
                {
                  {
                    reviewed: "Mark reviewed",
                    postponed: "Postpone 3 days",
                    dismissed: "Dismiss",
                  }[action]
                }
              </button>
            ))}
          </div>
        </div>
      ))}
      {update.error && (
        <p role="alert" className="text-warn">
          {update.error.message}
        </p>
      )}
    </section>
  );
}

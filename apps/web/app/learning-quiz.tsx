"use client";

import { useQueryClient } from "@tanstack/react-query";
import type { KeyboardEvent } from "react";
import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";
import { ApiError, api } from "./api";
import type { Comparison } from "./comparison";
import { ComparisonExplorer } from "./comparison-explorer";
import "./learning-quiz.css";
import { progressQueryKeysToInvalidate } from "./mastery-evidence-panel";

export type QuizCategory = "explain" | "predict" | "debug" | "defend";
export type QuizDifficulty = "easy" | "medium" | "hard";
export type QuizCategorySelection = QuizCategory | "mixed";

export type QuizEvidence = {
  path: string;
  start_line: number;
  end_line: number;
  explanation?: string;
};

export type QuizChoice = {
  id: string;
  label: string;
};

export type QuizAssessment = {
  id: string;
  version_id?: string;
  category: string;
  difficulty: string;
  prompt: string;
  choices: QuizChoice[];
  hint_count: number;
  comparison?: Comparison | null;
  evidence: QuizEvidence[];
  concept_ids?: string[];
};

export type QuizHintResponse = {
  hint: string;
  index?: number;
  remaining: number;
};

export type QuizEvaluation = {
  attempt_id?: string;
  assessment_id?: string;
  correct: boolean;
  score: number;
  feedback: string;
  expected_answer: string;
  method: string;
  evidence?: QuizEvidence[];
  rubric: { criterion: string; met: boolean }[];
  hints_used: number;
  related_concept_ids?: string[];
};

export type QuizItemState = {
  assessment: QuizAssessment;
  selectedChoice: string;
  attemptKeysByChoice: Record<string, string>;
  hints: { index: number; text: string }[];
  hintsRemaining: number;
  evaluation?: QuizEvaluation;
  submitting: boolean;
  hintLoading: boolean;
  error?: string;
};

export type QuizSummary = {
  requestedCount: number;
  generatedCount: number;
  answeredCount: number;
  unansweredCount: number;
  correctCount: number;
  scoreEarned: number;
  maxScoreForAnswered: number;
  accuracyPercent: number | null;
  hintsUsedTotal: number;
  independentCorrectCount: number;
  partial: boolean;
  complete: boolean;
};

export type QuizGenerationMeta = {
  requestedCount: number;
  generatedCount: number;
  unavailableCategories: QuizCategory[];
  duplicatesSkipped: number;
  stoppedReason?: "completed" | "no_more_patterns" | "api_error" | "cancelled";
  errorMessage?: string;
};

export type LearningQuizProps = {
  /** Base API path for the active snapshot, e.g. `/repositories/{repoId}/versions/{versionId}`. */
  base: string;
  /** Published repository version UUID required by `POST /assessments`. */
  versionId: string;
  /** Opens a cited source file at a specific line in the workspace viewer. */
  open: (path: string, line: number) => void;
  /** Optional concept id selected in LearningPanel (omit for any concept). */
  conceptId?: string;
  /** Optional human-readable label for the selected concept. */
  conceptName?: string;
  /** Optional source path filter selected in LearningPanel. */
  sourcePath?: string;
  /** Initial category selection. Defaults to `"mixed"`. */
  initialCategory?: QuizCategorySelection;
  /** Initial difficulty level. Defaults to `"easy"`. */
  initialDifficulty?: QuizDifficulty;
  /** Initial requested question count (clamped to 2..10). Defaults to 3. */
  initialCount?: number;
  /** Optional lookup table for displaying related/prerequisite concept names. */
  conceptNamesById?: Record<string, string>;
};

export const QUIZ_CATEGORIES: readonly QuizCategory[] = [
  "explain",
  "predict",
  "debug",
  "defend",
];

export const QUIZ_CATEGORY_LABELS: Record<string, string> = {
  mixed: "Mixed (all kinds)",
  explain: "Explain the code",
  predict: "Predict the result",
  debug: "Find a mistake",
  defend: "Compare approaches",
};

export const QUIZ_DIFFICULTY_LABELS: Record<QuizDifficulty, string> = {
  easy: "Easy",
  medium: "Medium",
  hard: "Hard",
};

const MIN_QUIZ_COUNT = 2;
const MAX_QUIZ_COUNT = 10;

export function clampQuizCount(count: number): number {
  if (!Number.isFinite(count)) return 3;
  return Math.min(MAX_QUIZ_COUNT, Math.max(MIN_QUIZ_COUNT, Math.round(count)));
}

export function buildGenerationPlan(
  categorySelection: QuizCategorySelection,
  requestedCount: number,
): QuizCategory[] {
  const count = clampQuizCount(requestedCount);
  if (categorySelection !== "mixed") {
    return Array.from({ length: count }, () => categorySelection);
  }
  return Array.from(
    { length: count },
    (_, index) => QUIZ_CATEGORIES[index % QUIZ_CATEGORIES.length],
  );
}

export function evidenceKey(entry: QuizEvidence): string {
  return `${entry.path}:${entry.start_line}:${entry.end_line}`;
}

export function mergeUniqueEvidence(
  primary: QuizEvidence[],
  secondary?: QuizEvidence[],
): QuizEvidence[] {
  const seen = new Set<string>();
  const merged: QuizEvidence[] = [];
  for (const entry of [...primary, ...(secondary ?? [])]) {
    const key = evidenceKey(entry);
    if (seen.has(key)) continue;
    seen.add(key);
    merged.push(entry);
  }
  return merged;
}

export function assessmentFingerprint(
  assessment: Pick<QuizAssessment, "category" | "prompt" | "evidence">,
): string {
  const spans = [...assessment.evidence]
    .map((entry) => `${entry.path}:${entry.start_line}-${entry.end_line}`)
    .sort()
    .join("|");
  return `${assessment.category}::${assessment.prompt.trim()}::${spans}`;
}

export function isNoPatternError(error: unknown): boolean {
  if (error instanceof ApiError) return error.status === 422;
  if (
    typeof error === "object" &&
    error !== null &&
    "status" in error &&
    (error as { status?: unknown }).status === 422
  ) {
    return true;
  }
  return false;
}

export function createQuizResetKey(
  base: string,
  versionId: string,
  conceptId?: string,
  sourcePath?: string,
): string {
  return JSON.stringify([base, versionId, conceptId ?? "", sourcePath ?? ""]);
}

export function formatCategoryLabel(category: string): string {
  return QUIZ_CATEGORY_LABELS[category] ?? category;
}

export function computeQuizSummary(
  items: Pick<QuizItemState, "evaluation">[],
  requestedCount: number,
): QuizSummary {
  const safeRequested = clampQuizCount(requestedCount);
  const generatedCount = items.length;
  let answeredCount = 0;
  let correctCount = 0;
  let scoreEarned = 0;
  let hintsUsedTotal = 0;
  let independentCorrectCount = 0;

  for (const item of items) {
    const evaluation = item.evaluation;
    if (!evaluation) continue;
    answeredCount += 1;
    scoreEarned += Number.isFinite(evaluation.score) ? evaluation.score : 0;
    if (evaluation.correct) {
      correctCount += 1;
      if (evaluation.hints_used === 0) {
        independentCorrectCount += 1;
      }
    }
    hintsUsedTotal += Number.isFinite(evaluation.hints_used)
      ? evaluation.hints_used
      : 0;
  }

  const unansweredCount = Math.max(0, generatedCount - answeredCount);
  return {
    requestedCount: safeRequested,
    generatedCount,
    answeredCount,
    unansweredCount,
    correctCount,
    scoreEarned,
    maxScoreForAnswered: answeredCount,
    accuracyPercent:
      answeredCount > 0
        ? Math.round((correctCount / answeredCount) * 100)
        : null,
    hintsUsedTotal,
    independentCorrectCount,
    partial: generatedCount > 0 && generatedCount < safeRequested,
    complete: generatedCount > 0 && answeredCount === generatedCount,
  };
}

function getAttemptKey(
  item: QuizItemState,
  choiceId: string,
): { key: string; nextMap: Record<string, string> } {
  const existing = item.attemptKeysByChoice[choiceId];
  if (existing) return { key: existing, nextMap: item.attemptKeysByChoice };
  const nextKey = crypto.randomUUID();
  return {
    key: nextKey,
    nextMap: { ...item.attemptKeysByChoice, [choiceId]: nextKey },
  };
}

export function LearningQuiz({
  base,
  versionId,
  open,
  conceptId,
  conceptName,
  sourcePath,
  initialCategory = "mixed",
  initialDifficulty = "easy",
  initialCount = 3,
  conceptNamesById,
}: LearningQuizProps) {
  const client = useQueryClient();
  const headingId = useId();
  const [categorySelection, setCategorySelection] =
    useState<QuizCategorySelection>(initialCategory);
  const [difficulty, setDifficulty] =
    useState<QuizDifficulty>(initialDifficulty);
  const [requestedCount, setRequestedCount] = useState<number>(() =>
    clampQuizCount(initialCount),
  );
  const [phase, setPhase] = useState<
    "idle" | "generating" | "active" | "summary" | "unavailable"
  >("idle");
  const [items, setItems] = useState<QuizItemState[]>([]);
  const [activeIndex, setActiveIndex] = useState(0);
  const [progressText, setProgressText] = useState("");
  const [meta, setMeta] = useState<QuizGenerationMeta | null>(null);

  const runTokenRef = useRef(0);
  const stepRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const resetKey = createQuizResetKey(base, versionId, conceptId, sourcePath);
  const lastResetKeyRef = useRef(resetKey);

  // Reset all quiz state immediately when the snapshot or active scope changes.
  useEffect(() => {
    if (lastResetKeyRef.current === resetKey) return;
    lastResetKeyRef.current = resetKey;
    runTokenRef.current += 1;
    setPhase("idle");
    setItems([]);
    setActiveIndex(0);
    setProgressText("");
    setMeta(null);
  }, [resetKey]);

  // Cancel any in-flight generation loop on unmount.
  useEffect(() => {
    return () => {
      runTokenRef.current += 1;
    };
  }, []);

  const summary = useMemo(
    () => computeQuizSummary(items, meta?.requestedCount ?? requestedCount),
    [items, meta?.requestedCount, requestedCount],
  );

  const currentItem = items[activeIndex];
  const anyBusy =
    phase === "generating" ||
    items.some((item) => item.submitting || item.hintLoading);

  const resetQuiz = useCallback(() => {
    runTokenRef.current += 1;
    setPhase("idle");
    setItems([]);
    setActiveIndex(0);
    setProgressText("");
    setMeta(null);
  }, []);

  const startQuiz = useCallback(async () => {
    const token = runTokenRef.current + 1;
    runTokenRef.current = token;
    const count = clampQuizCount(requestedCount);
    const plan = buildGenerationPlan(categorySelection, count);

    setPhase("generating");
    setItems([]);
    setActiveIndex(0);
    setMeta(null);
    setProgressText(`Preparing question 1 of ${count}…`);

    const collected: QuizItemState[] = [];
    const seen = new Set<string>();
    const unavailable = new Set<QuizCategory>();
    let duplicatesSkipped = 0;
    let totalRequests = 0;
    const maxRequests = count * 2 + 2;
    let stoppedReason: QuizGenerationMeta["stoppedReason"] = "completed";
    let errorMessage: string | undefined;

    for (let slot = 0; slot < plan.length; slot += 1) {
      if (runTokenRef.current !== token) return;
      const plannedCategory = plan[slot];
      if (unavailable.has(plannedCategory) && categorySelection !== "mixed") {
        stoppedReason = "no_more_patterns";
        break;
      }

      let candidateCategories: QuizCategory[] = [plannedCategory];
      if (categorySelection === "mixed") {
        const fallbacks = QUIZ_CATEGORIES.filter(
          (cat) => cat !== plannedCategory && !unavailable.has(cat),
        );
        candidateCategories = unavailable.has(plannedCategory)
          ? fallbacks
          : [plannedCategory, ...fallbacks];
      }

      if (candidateCategories.length === 0) {
        stoppedReason = "no_more_patterns";
        break;
      }

      let filled = false;
      for (const targetCategory of candidateCategories) {
        if (filled || totalRequests >= maxRequests) break;
        const attemptsForCategory = categorySelection === "mixed" ? 2 : 3;
        for (let attempt = 0; attempt < attemptsForCategory; attempt += 1) {
          if (runTokenRef.current !== token) return;
          if (totalRequests >= maxRequests) break;
          totalRequests += 1;
          setProgressText(
            `Preparing question ${collected.length + 1} of ${count} (${formatCategoryLabel(targetCategory)})…`,
          );

          try {
            const assessment = await api<QuizAssessment>("/assessments", {
              method: "POST",
              body: JSON.stringify({
                version_id: versionId,
                category: targetCategory,
                difficulty,
                concept_id: conceptId,
                path: sourcePath || undefined,
              }),
            });
            if (runTokenRef.current !== token) return;
            const fingerprint = assessmentFingerprint(assessment);
            if (seen.has(fingerprint)) {
              duplicatesSkipped += 1;
              continue;
            }
            seen.add(fingerprint);
            collected.push({
              assessment,
              selectedChoice: "",
              attemptKeysByChoice: {},
              hints: [],
              hintsRemaining: assessment.hint_count,
              submitting: false,
              hintLoading: false,
            });
            setItems([...collected]);
            filled = true;
            break;
          } catch (error) {
            if (runTokenRef.current !== token) return;
            if (isNoPatternError(error)) {
              unavailable.add(targetCategory);
              break;
            }
            errorMessage =
              error instanceof Error
                ? error.message
                : "Could not reach the assessment API.";
            stoppedReason = "api_error";
            break;
          }
        }
        if (stoppedReason === "api_error") break;
      }
      if (stoppedReason === "api_error") break;
      if (!filled && collected.length < count) {
        if (
          categorySelection !== "mixed" ||
          unavailable.size >= QUIZ_CATEGORIES.length
        ) {
          stoppedReason = "no_more_patterns";
          break;
        }
      }
    }

    if (runTokenRef.current !== token) return;
    if (collected.length < count && stoppedReason === "completed") {
      stoppedReason = "no_more_patterns";
    }

    const finalMeta: QuizGenerationMeta = {
      requestedCount: count,
      generatedCount: collected.length,
      unavailableCategories: Array.from(unavailable),
      duplicatesSkipped,
      stoppedReason,
      errorMessage,
    };
    setMeta(finalMeta);
    setProgressText("");
    setActiveIndex(0);
    setPhase(collected.length > 0 ? "active" : "unavailable");
  }, [
    categorySelection,
    conceptId,
    difficulty,
    requestedCount,
    sourcePath,
    versionId,
  ]);

  const updateItem = useCallback(
    (assessmentId: string, updater: (item: QuizItemState) => QuizItemState) => {
      setItems((previous) =>
        previous.map((item) =>
          item.assessment.id === assessmentId ? updater(item) : item,
        ),
      );
    },
    [],
  );

  const handleRequestHint = useCallback(
    async (item: QuizItemState) => {
      const id = item.assessment.id;
      const token = runTokenRef.current;
      updateItem(id, (prev) => ({
        ...prev,
        hintLoading: true,
        error: undefined,
      }));
      try {
        const result = await api<QuizHintResponse>(`/assessments/${id}/hints`, {
          method: "POST",
        });
        if (runTokenRef.current !== token) return;
        updateItem(id, (prev) => ({
          ...prev,
          hintLoading: false,
          hints: [
            ...prev.hints,
            {
              index: result.index ?? prev.hints.length + 1,
              text: result.hint,
            },
          ],
          hintsRemaining: result.remaining,
        }));
      } catch (error) {
        if (runTokenRef.current !== token) return;
        const message =
          error instanceof Error ? error.message : "Could not load hint.";
        updateItem(id, (prev) => ({
          ...prev,
          hintLoading: false,
          hintsRemaining:
            error instanceof ApiError && error.status === 409
              ? 0
              : prev.hintsRemaining,
          error: message,
        }));
      }
    },
    [updateItem],
  );

  const handleSubmitAnswer = useCallback(
    async (item: QuizItemState) => {
      if (!item.selectedChoice || item.evaluation) return;
      const id = item.assessment.id;
      const token = runTokenRef.current;
      const { key: idempotencyKey, nextMap } = getAttemptKey(
        item,
        item.selectedChoice,
      );
      updateItem(id, (prev) => ({
        ...prev,
        submitting: true,
        attemptKeysByChoice: nextMap,
        error: undefined,
      }));

      try {
        const evaluation = await api<QuizEvaluation>(
          `/assessments/${id}/attempts`,
          {
            method: "POST",
            body: JSON.stringify({
              answer: item.selectedChoice,
              idempotency_key: idempotencyKey,
            }),
          },
        );
        if (runTokenRef.current !== token) return;
        updateItem(id, (prev) => ({
          ...prev,
          submitting: false,
          evaluation,
        }));
        for (const queryKey of progressQueryKeysToInvalidate(base)) {
          void client.invalidateQueries({ queryKey });
        }
      } catch (error) {
        if (runTokenRef.current !== token) return;
        updateItem(id, (prev) => ({
          ...prev,
          submitting: false,
          error:
            error instanceof Error
              ? error.message
              : "Could not evaluate this answer.",
        }));
      }
    },
    [base, client, updateItem],
  );

  const handleStepKeyDown = (
    event: KeyboardEvent<HTMLButtonElement>,
    index: number,
  ) => {
    if (items.length === 0) return;
    let nextIndex: number | null = null;
    if (event.key === "ArrowRight") nextIndex = (index + 1) % items.length;
    if (event.key === "ArrowLeft")
      nextIndex = (index - 1 + items.length) % items.length;
    if (event.key === "Home") nextIndex = 0;
    if (event.key === "End") nextIndex = items.length - 1;
    if (nextIndex === null) return;
    event.preventDefault();
    setPhase("active");
    setActiveIndex(nextIndex);
    stepRefs.current[nextIndex]?.focus();
  };

  const renderEvidenceLinks = (evidence: QuizEvidence[], label: string) => {
    if (evidence.length === 0) return null;
    return (
      <div className="learn-quiz-evidence">
        <p className="learn-quiz-evidence-title">{label}</p>
        {evidence.map((entry) => (
          <div key={evidenceKey(entry)}>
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
        ))}
      </div>
    );
  };

  return (
    <section className="learn-quiz" aria-labelledby={headingId}>
      <header className="learn-quiz-header">
        <div>
          <h3 id={headingId} className="learn-quiz-title">
            Multi-question quiz
          </h3>
          <p className="learn-quiz-subtitle">
            Practice with questions about this version of the code. Each answer
            you submit updates your progress and review schedule.
          </p>
        </div>
        <p className="learn-quiz-scope">
          Scope: {conceptName ?? conceptId ?? "Any concept"}
          {sourcePath ? ` · ${sourcePath}` : ""}
        </p>
      </header>

      <div className="learn-quiz-controls">
        <label className="learn-quiz-field">
          Questions
          <select
            className="action"
            value={requestedCount}
            disabled={anyBusy}
            onChange={(event) =>
              setRequestedCount(clampQuizCount(Number(event.target.value)))
            }
          >
            {[2, 3, 4, 5, 6].map((value) => (
              <option key={value} value={value}>
                {value} questions
              </option>
            ))}
          </select>
        </label>

        <label className="learn-quiz-field">
          Category
          <select
            className="action"
            value={categorySelection}
            disabled={anyBusy}
            onChange={(event) =>
              setCategorySelection(event.target.value as QuizCategorySelection)
            }
          >
            <option value="mixed">{QUIZ_CATEGORY_LABELS.mixed}</option>
            {QUIZ_CATEGORIES.map((category) => (
              <option key={category} value={category}>
                {QUIZ_CATEGORY_LABELS[category]}
              </option>
            ))}
          </select>
        </label>

        <label className="learn-quiz-field">
          Difficulty
          <select
            className="action"
            value={difficulty}
            disabled={anyBusy}
            onChange={(event) =>
              setDifficulty(event.target.value as QuizDifficulty)
            }
          >
            {(["easy", "medium", "hard"] as const).map((level) => (
              <option key={level} value={level}>
                {QUIZ_DIFFICULTY_LABELS[level]}
              </option>
            ))}
          </select>
        </label>

        <button
          type="button"
          className="action primary"
          disabled={anyBusy}
          onClick={() => void startQuiz()}
        >
          {phase === "generating"
            ? "Preparing quiz…"
            : items.length > 0
              ? "Start new quiz"
              : "Start quiz"}
        </button>

        {phase === "generating" && (
          <button type="button" className="action" onClick={resetQuiz}>
            Cancel
          </button>
        )}

        {items.length > 0 && phase !== "generating" && (
          <button type="button" className="action" onClick={resetQuiz}>
            Clear quiz
          </button>
        )}
      </div>

      {phase === "generating" && (
        <p className="learn-quiz-banner" role="status" aria-live="polite">
          {progressText || "Preparing quiz questions…"}
        </p>
      )}

      {meta?.errorMessage && (
        <p className="learn-quiz-banner" data-tone="warn" role="alert">
          {meta.errorMessage}{" "}
          {meta.generatedCount > 0
            ? `Keeping the ${meta.generatedCount} question${meta.generatedCount === 1 ? "" : "s"} already prepared.`
            : "No scores were recorded."}
        </p>
      )}

      {phase === "unavailable" && !meta?.errorMessage && (
        <div
          className="learn-quiz-banner"
          data-tone="unavailable"
          role="status"
          aria-live="polite"
        >
          No matching source patterns were found for this snapshot selection.
          Try choosing a different concept, clearing the source file filter, or
          switching category to Mixed or Explain the code. No scores were
          recorded.
        </div>
      )}

      {meta &&
        meta.generatedCount > 0 &&
        meta.generatedCount < meta.requestedCount && (
          <p
            className="learn-quiz-banner"
            data-tone="partial"
            role="status"
            aria-live="polite"
          >
            Partial quiz: prepared {meta.generatedCount} of{" "}
            {meta.requestedCount} requested questions.
            {meta.unavailableCategories.length > 0 &&
              ` No matching patterns for: ${meta.unavailableCategories.map(formatCategoryLabel).join(", ")}.`}
            {meta.duplicatesSkipped > 0 &&
              ` Skipped ${meta.duplicatesSkipped} duplicate prompt${meta.duplicatesSkipped === 1 ? "" : "s"}.`}
            {meta.stoppedReason === "api_error" &&
              " Generation stopped early after an API error."}
          </p>
        )}

      {items.length > 0 && (
        <>
          <nav className="learn-quiz-stepper" aria-label="Quiz questions">
            {items.map((item, index) => {
              const status = item.evaluation
                ? item.evaluation.correct
                  ? "correct"
                  : "incorrect"
                : "unanswered";
              const statusLabel = item.evaluation
                ? item.evaluation.correct
                  ? "Correct"
                  : "Needs review"
                : "Not answered";
              const isCurrent = phase === "active" && index === activeIndex;
              return (
                <button
                  key={item.assessment.id}
                  ref={(node) => {
                    stepRefs.current[index] = node;
                  }}
                  type="button"
                  className="learn-quiz-step-btn"
                  aria-current={isCurrent ? "step" : undefined}
                  aria-label={`Question ${index + 1}: ${formatCategoryLabel(item.assessment.category)} (${statusLabel})`}
                  data-status={status}
                  onClick={() => {
                    setPhase("active");
                    setActiveIndex(index);
                  }}
                  onKeyDown={(event) => handleStepKeyDown(event, index)}
                >
                  <span>{index + 1}</span>
                  <span className="learn-quiz-step-dot" aria-hidden="true">
                    {status === "correct"
                      ? "✓"
                      : status === "incorrect"
                        ? "!"
                        : "·"}
                  </span>
                </button>
              );
            })}

            <button
              type="button"
              className="action"
              aria-pressed={phase === "summary"}
              onClick={() => setPhase("summary")}
            >
              Summary ({summary.answeredCount}/{summary.generatedCount})
            </button>
          </nav>

          {phase === "active" && currentItem && (
            <article className="learn-quiz-card">
              <div className="learn-quiz-card-meta">
                <span>
                  Question {activeIndex + 1} of {items.length}
                </span>
                <div className="learn-quiz-badges">
                  <span className="learn-quiz-badge">
                    {formatCategoryLabel(currentItem.assessment.category)}
                  </span>
                  <span className="learn-quiz-badge capitalize">
                    {currentItem.assessment.difficulty}
                  </span>
                  {currentItem.evaluation && (
                    <span
                      className="learn-quiz-badge"
                      data-state={
                        currentItem.evaluation.correct ? "correct" : "incorrect"
                      }
                    >
                      {currentItem.evaluation.correct
                        ? `Correct · ${currentItem.evaluation.score}/1`
                        : `Needs review · ${currentItem.evaluation.score}/1`}
                    </span>
                  )}
                </div>
              </div>

              <fieldset className="learn-quiz-choices">
                <legend className="learn-quiz-prompt">
                  {currentItem.assessment.prompt}
                </legend>
                {currentItem.assessment.choices.map((choice) => (
                  <label key={choice.id} className="learn-quiz-choice">
                    <input
                      type="radio"
                      name={`quiz-choice-${currentItem.assessment.id}`}
                      value={choice.id}
                      checked={currentItem.selectedChoice === choice.id}
                      disabled={
                        currentItem.submitting ||
                        currentItem.hintLoading ||
                        Boolean(currentItem.evaluation)
                      }
                      onChange={() =>
                        updateItem(currentItem.assessment.id, (prev) => ({
                          ...prev,
                          selectedChoice: choice.id,
                          error: undefined,
                        }))
                      }
                    />
                    <span>{choice.label}</span>
                  </label>
                ))}
              </fieldset>

              <div className="learn-quiz-actions">
                <button
                  type="button"
                  className="action primary"
                  disabled={
                    !currentItem.selectedChoice ||
                    currentItem.submitting ||
                    currentItem.hintLoading ||
                    Boolean(currentItem.evaluation)
                  }
                  onClick={() => void handleSubmitAnswer(currentItem)}
                >
                  {currentItem.submitting ? "Checking…" : "Submit answer"}
                </button>
                <button
                  type="button"
                  className="action"
                  disabled={
                    currentItem.submitting ||
                    currentItem.hintLoading ||
                    currentItem.hintsRemaining <= 0 ||
                    Boolean(currentItem.evaluation)
                  }
                  onClick={() => void handleRequestHint(currentItem)}
                >
                  {currentItem.hintLoading
                    ? "Loading hint…"
                    : currentItem.hintsRemaining <= 0
                      ? currentItem.hints.length > 0
                        ? "No more hints"
                        : "No hints available"
                      : `Show hint (${currentItem.hintsRemaining} left)`}
                </button>
              </div>

              {currentItem.error && (
                <p className="learn-quiz-banner" data-tone="warn" role="alert">
                  {currentItem.error}
                </p>
              )}

              {currentItem.hints.length > 0 && (
                <div
                  className="learn-quiz-hints"
                  role="status"
                  aria-live="polite"
                >
                  {currentItem.hints.map((hint) => (
                    <p
                      key={`${currentItem.assessment.id}-hint-${hint.index}`}
                      className="m-0"
                    >
                      <strong>Hint {hint.index}:</strong> {hint.text}
                    </p>
                  ))}
                </div>
              )}

              {renderEvidenceLinks(
                mergeUniqueEvidence(
                  currentItem.assessment.evidence,
                  currentItem.evaluation?.evidence,
                ),
                "Source evidence",
              )}

              {currentItem.evaluation && (
                <div
                  className="learn-quiz-feedback"
                  data-correct={currentItem.evaluation.correct}
                  role="status"
                  aria-live="polite"
                >
                  <p className="m-0 font-semibold">
                    {currentItem.evaluation.correct
                      ? "Correct"
                      : "Review this answer"}{" "}
                    · Score: {currentItem.evaluation.score} / 1
                  </p>
                  <p className="m-0">{currentItem.evaluation.feedback}</p>
                  {currentItem.assessment.comparison && (
                    <ComparisonExplorer
                      key={currentItem.assessment.id}
                      comparison={currentItem.assessment.comparison}
                      wrongChoice={
                        currentItem.evaluation.correct
                          ? undefined
                          : currentItem.assessment.choices.find(
                              (option) =>
                                option.id === currentItem.selectedChoice,
                            )?.label
                      }
                    />
                  )}
                  <p className="m-0 text-muted">
                    Expected answer: {currentItem.evaluation.expected_answer}
                  </p>
                  {currentItem.evaluation.rubric?.length > 0 && (
                    <ul
                      className="learn-quiz-rubric"
                      aria-label="Evaluation criteria"
                    >
                      {currentItem.evaluation.rubric.map((entry) => (
                        <li key={entry.criterion}>
                          {entry.met ? "✓" : "○"} {entry.criterion}
                        </li>
                      ))}
                    </ul>
                  )}
                  <p className="m-0 text-xs text-muted">
                    Graded via {currentItem.evaluation.method}
                    {currentItem.evaluation.hints_used > 0
                      ? ` · Hints used: ${currentItem.evaluation.hints_used}`
                      : " · Completed without hints"}
                  </p>
                  {currentItem.evaluation.related_concept_ids &&
                    currentItem.evaluation.related_concept_ids.length > 0 && (
                      <p className="m-0 text-xs text-muted">
                        Prerequisite concepts:{" "}
                        {currentItem.evaluation.related_concept_ids
                          .map((id) => conceptNamesById?.[id] ?? id)
                          .join(", ")}
                      </p>
                    )}
                </div>
              )}

              <div className="learn-quiz-nav-row">
                <button
                  type="button"
                  className="action"
                  disabled={activeIndex === 0}
                  onClick={() =>
                    setActiveIndex((prev) => Math.max(0, prev - 1))
                  }
                >
                  Previous question
                </button>
                {activeIndex < items.length - 1 ? (
                  <button
                    type="button"
                    className="action"
                    onClick={() =>
                      setActiveIndex((prev) =>
                        Math.min(items.length - 1, prev + 1),
                      )
                    }
                  >
                    Next question
                  </button>
                ) : (
                  <button
                    type="button"
                    className="action primary"
                    onClick={() => setPhase("summary")}
                  >
                    View summary
                  </button>
                )}
              </div>
            </article>
          )}

          {phase === "summary" && (
            <section className="learn-quiz-summary" aria-label="Quiz summary">
              <dl className="learn-quiz-stats">
                <div className="learn-quiz-stat">
                  <dt>Graded score</dt>
                  <dd>
                    {summary.answeredCount > 0
                      ? `${summary.scoreEarned} / ${summary.maxScoreForAnswered}`
                      : "—"}
                  </dd>
                </div>
                <div className="learn-quiz-stat">
                  <dt>Accuracy (answered)</dt>
                  <dd>
                    {summary.accuracyPercent !== null
                      ? `${summary.accuracyPercent}%`
                      : "Not graded yet"}
                  </dd>
                </div>
                <div className="learn-quiz-stat">
                  <dt>Questions answered</dt>
                  <dd>
                    {summary.answeredCount} / {summary.generatedCount}
                  </dd>
                </div>
                <div className="learn-quiz-stat">
                  <dt>Independent correct</dt>
                  <dd>
                    {summary.independentCorrectCount}
                    {summary.hintsUsedTotal > 0
                      ? ` (${summary.hintsUsedTotal} hint${summary.hintsUsedTotal === 1 ? "" : "s"} used)`
                      : ""}
                  </dd>
                </div>
              </dl>

              {summary.unansweredCount > 0 && (
                <p
                  className="learn-quiz-banner"
                  data-tone="partial"
                  role="status"
                >
                  {summary.unansweredCount} question
                  {summary.unansweredCount === 1 ? " is" : "s are"} still
                  unanswered. Scores reflect only submitted, backend-evaluated
                  answers.
                </p>
              )}

              <ol className="learn-quiz-review-list">
                {items.map((item, index) => (
                  <li
                    key={item.assessment.id}
                    className="learn-quiz-review-item"
                  >
                    <div className="learn-quiz-card-meta">
                      <strong>
                        Question {index + 1} ·{" "}
                        {formatCategoryLabel(item.assessment.category)}
                      </strong>
                      <span
                        className="learn-quiz-badge"
                        data-state={
                          item.evaluation
                            ? item.evaluation.correct
                              ? "correct"
                              : "incorrect"
                            : undefined
                        }
                      >
                        {item.evaluation
                          ? item.evaluation.correct
                            ? `Correct · ${item.evaluation.score}/1`
                            : `Needs review · ${item.evaluation.score}/1`
                          : "Not answered"}
                      </span>
                    </div>
                    <p className="m-0">{item.assessment.prompt}</p>
                    {item.evaluation ? (
                      <>
                        <p className="m-0 text-muted">
                          Expected answer: {item.evaluation.expected_answer}
                        </p>
                        <p className="m-0">{item.evaluation.feedback}</p>
                      </>
                    ) : (
                      <p className="m-0 text-muted">
                        Not submitted yet — no score recorded.
                      </p>
                    )}
                    {renderEvidenceLinks(
                      mergeUniqueEvidence(
                        item.assessment.evidence,
                        item.evaluation?.evidence,
                      ),
                      "Referenced source",
                    )}
                    <div>
                      <button
                        type="button"
                        className="action"
                        onClick={() => {
                          setPhase("active");
                          setActiveIndex(index);
                        }}
                      >
                        {item.evaluation
                          ? "Review question"
                          : "Answer question"}
                      </button>
                    </div>
                  </li>
                ))}
              </ol>
            </section>
          )}
        </>
      )}

      <p className="learn-quiz-note">
        You may get fewer questions if the code has too few examples for the
        selected category.
      </p>
    </section>
  );
}

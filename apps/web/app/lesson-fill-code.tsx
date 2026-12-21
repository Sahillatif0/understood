"use client";

import { useId, useState } from "react";
import { GuideIcon } from "./field-guide";
import {
  evaluateFillCodeChoice,
  evaluateFillCodeText,
  type FillCodeEvaluation,
  type FillCodeExercise,
  type FillCodeOption,
  type FillCodeVariant,
  fillCodeExerciseKey,
  type LessonEvidenceInput,
  type SelectFillCodeOptions,
  selectFillCodeExercise,
} from "./lesson-fill-code-logic";
import {
  collectionFilter,
  filterBehavior,
  settingsGate,
  teachingObservation,
  teachingObservations,
} from "./source-behavior";
import "./lesson-fill-code.css";

export type {
  FillCodeEvaluation,
  FillCodeExercise,
  FillCodeOption,
  FillCodeVariant,
  LessonEvidenceInput,
  SelectFillCodeOptions,
};
export { fillCodeExerciseKey };

const parsers = {
  collectionFilter,
  filterBehavior,
  settingsGate,
  teachingObservation,
  teachingObservations,
};

export function deriveLessonFillCodeExercise(
  evidence: LessonEvidenceInput[],
  focusPath?: string,
  options?: SelectFillCodeOptions,
): FillCodeExercise | undefined {
  return selectFillCodeExercise(evidence, parsers, focusPath, options);
}

export type LessonFillCodeExerciseProps = {
  exercise?: FillCodeExercise;
  onOpen: (path: string, line: number) => void;
  fallbackSource?: { path: string; line: number };
};

export function LessonFillCodeExercise({
  exercise,
  onOpen,
  fallbackSource,
}: LessonFillCodeExerciseProps) {
  const headingId = useId();
  const hintId = useId();
  const inputId = useId();
  const promptId = useId();
  const radioName = useId();

  const [selectedOptionId, setSelectedOptionId] = useState<string>();
  const [textValue, setTextValue] = useState("");
  const [submittedEval, setSubmittedEval] = useState<FillCodeEvaluation>();
  const [showHint, setShowHint] = useState(false);

  // Reset local interaction state whenever the active exercise changes,
  // even if the parent does not pass a React `key` prop.
  const currentKey = exercise
    ? fillCodeExerciseKey(exercise)
    : "__unsupported__";
  const [trackedKey, setTrackedKey] = useState(currentKey);
  if (trackedKey !== currentKey) {
    setTrackedKey(currentKey);
    setSelectedOptionId(undefined);
    setTextValue("");
    setSubmittedEval(undefined);
    setShowHint(false);
  }

  if (!exercise) {
    return (
      <section
        className="fg-experiment fg-fill-exercise fg-fill-unsupported"
        aria-labelledby={headingId}
      >
        <div className="fg-fill-header">
          <h3 id={headingId}>
            <GuideIcon name="Knowledge" /> Fill in the code
          </h3>
          {fallbackSource && (
            <button
              type="button"
              className="lesson-citation"
              aria-label={`Open source ${fallbackSource.path}:${fallbackSource.line}`}
              onClick={() => onOpen(fallbackSource.path, fallbackSource.line)}
            >
              {fallbackSource.path}:{fallbackSource.line}
            </button>
          )}
        </div>
        <p role="note">
          No safe fill-in-code prompt is available for this excerpt. Open the
          cited source to inspect it directly.
        </p>
      </section>
    );
  }

  const evaluation =
    exercise.inputMode === "choice" && selectedOptionId
      ? evaluateFillCodeChoice(exercise, selectedOptionId)
      : submittedEval;

  const blankDisplay =
    evaluation && !evaluation.empty
      ? evaluation.correct
        ? exercise.expectedDisplay
        : evaluation.normalizedInput || "___"
      : "___";

  const blankState =
    evaluation && !evaluation.empty
      ? evaluation.correct
        ? "correct"
        : "incorrect"
      : "pending";

  function reset() {
    setSelectedOptionId(undefined);
    setTextValue("");
    setSubmittedEval(undefined);
    setShowHint(false);
  }

  return (
    <section
      className="fg-experiment fg-fill-exercise"
      aria-labelledby={headingId}
    >
      <div className="fg-fill-header">
        <h3 id={headingId}>
          <GuideIcon name="Knowledge" /> {exercise.title}
        </h3>
        <button
          type="button"
          className="lesson-citation"
          aria-label={`Open source ${exercise.citationLabel}`}
          onClick={() => onOpen(exercise.path, exercise.startLine)}
        >
          {exercise.citationLabel}
        </button>
      </div>

      <figure
        className="fg-fill-figure"
        aria-label={`Source snippet from ${exercise.citationLabel} with missing code`}
      >
        <pre className="fg-fill-code">
          <code>
            {exercise.beforeBlank}
            <span className="fg-fill-blank" data-state={blankState}>
              <span className="fg-fill-sr-only">
                {evaluation && !evaluation.empty
                  ? `blank filled with ${blankDisplay}`
                  : "blank"}
              </span>
              <span aria-hidden="true">{blankDisplay}</span>
            </span>
            {exercise.afterBlank}
          </code>
        </pre>
      </figure>

      {exercise.inputMode === "choice" && exercise.options ? (
        <fieldset className="fg-fill-group">
          <legend>{exercise.prompt}</legend>
          <div className="fg-fill-choices">
            {exercise.options.map((option) => (
              <label key={option.id} className="fg-fill-radio">
                <input
                  type="radio"
                  name={radioName}
                  value={option.id}
                  checked={selectedOptionId === option.id}
                  onChange={() => setSelectedOptionId(option.id)}
                />
                <code>{option.label}</code>
              </label>
            ))}
          </div>
        </fieldset>
      ) : (
        <form
          className="fg-fill-form"
          onSubmit={(event) => {
            event.preventDefault();
            setSubmittedEval(evaluateFillCodeText(exercise, textValue));
          }}
        >
          <label htmlFor={inputId} className="fg-fill-label">
            {exercise.inputLabel}
          </label>
          <p id={promptId} className="fg-fill-note">
            {exercise.prompt}
          </p>
          <div className="fg-fill-input-row">
            <input
              id={inputId}
              className="fg-fill-input"
              type="text"
              value={textValue}
              placeholder={exercise.placeholder}
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
              aria-describedby={promptId}
              aria-invalid={
                submittedEval !== undefined && !submittedEval.correct
                  ? true
                  : undefined
              }
              onChange={(event) => {
                setTextValue(event.target.value);
                if (submittedEval) setSubmittedEval(undefined);
              }}
            />
            <button type="submit" className="action">
              Check answer
            </button>
          </div>
        </form>
      )}

      <div className="fg-fill-controls">
        <button
          type="button"
          className="action"
          aria-expanded={showHint}
          aria-controls={hintId}
          onClick={() => setShowHint((current) => !current)}
        >
          {showHint ? "Hide hint" : "Show hint"}
        </button>
        <button type="button" className="fg-source-link" onClick={reset}>
          Reset exercise
        </button>
      </div>

      <p id={hintId} className="fg-fill-hint" hidden={!showHint}>
        {exercise.hint}
      </p>

      <div
        className="fg-fill-feedback"
        data-correct={
          evaluation && !evaluation.empty ? evaluation.correct : undefined
        }
        role="status"
        aria-live="polite"
        aria-atomic="true"
      >
        {evaluation && (
          <>
            <p>{evaluation.feedback}</p>
            {!evaluation.empty && (
              <code className="fg-fill-preview">{evaluation.filledLine}</code>
            )}
          </>
        )}
      </div>

      <p className="fg-fill-boundary">{exercise.boundaryNote}</p>
      <p className="fg-fill-note">{exercise.note}</p>
    </section>
  );
}

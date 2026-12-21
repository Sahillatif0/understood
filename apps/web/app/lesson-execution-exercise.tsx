"use client";

import { useId, useState } from "react";
import { GuideIcon } from "./field-guide";
import {
  type ExecutionExercise,
  type ExecutionResolution,
  type LessonEvidenceInput,
  resolveCollectionFilter,
  resolveSettingsGate,
  selectExecutionExercise,
} from "./lesson-execution-logic";
import {
  collectionFilter,
  filterBehavior,
  settingsGate,
  teachingObservation,
} from "./source-behavior";
import "./lesson-execution-exercise.css";

const parsers = {
  collectionFilter,
  filterBehavior,
  settingsGate,
  teachingObservation,
};

export function deriveLessonExecutionExercise(
  evidence: LessonEvidenceInput[],
  focusPath?: string,
): ExecutionExercise | undefined {
  return selectExecutionExercise(evidence, parsers, focusPath);
}

export function LessonExecutionExercise({
  exercise,
  onOpen,
}: {
  exercise: ExecutionExercise;
  onOpen: (path: string, line: number) => void;
}) {
  const headingId = useId();
  const hintId = useId();
  const filterLegendId = useId();
  const scenarioLegendId = useId();
  const promptLegendId = useId();

  const [filterValue, setFilterValue] = useState<boolean>(
    exercise.kind === "collection-filter" ? exercise.defaultValue : true,
  );
  const [present, setPresent] = useState<Record<string, boolean>>(() =>
    exercise.kind === "settings-gate" ? { ...exercise.defaultPresent } : {},
  );
  const [scenarioIndex, setScenarioIndex] = useState(0);
  const [selectedId, setSelectedId] = useState<string>();
  const [showHint, setShowHint] = useState(false);

  let resolution: ExecutionResolution;
  let activePrompt = exercise.prompt;

  if (exercise.kind === "collection-filter") {
    resolution = resolveCollectionFilter(exercise, filterValue);
  } else if (exercise.kind === "settings-gate") {
    resolution = resolveSettingsGate(exercise, present);
  } else {
    const scenario = exercise.scenarios[scenarioIndex] ?? exercise.scenarios[0];
    resolution = scenario.resolution;
    if (scenario.prompt) activePrompt = scenario.prompt;
  }

  const isCorrect =
    selectedId !== undefined && selectedId === resolution.correctId;
  const correctOption = resolution.options.find(
    (option) => option.id === resolution.correctId,
  );

  function reset() {
    if (exercise.kind === "collection-filter") {
      setFilterValue(exercise.defaultValue);
    } else if (exercise.kind === "settings-gate") {
      setPresent({ ...exercise.defaultPresent });
    } else {
      setScenarioIndex(0);
    }
    setSelectedId(undefined);
    setShowHint(false);
  }

  return (
    <section
      className="fg-experiment fg-exec-exercise"
      aria-labelledby={headingId}
    >
      <div className="fg-exec-header">
        <h3 id={headingId}>
          <GuideIcon name="Knowledge" /> {exercise.title}
        </h3>
        <button
          type="button"
          className="lesson-citation"
          onClick={() => onOpen(exercise.path, exercise.startLine)}
        >
          {exercise.path}:{exercise.startLine}
        </button>
      </div>

      <code className="fg-exec-code">{exercise.expression}</code>

      {exercise.kind === "collection-filter" && (
        <fieldset className="fg-exec-group">
          <legend id={filterLegendId}>
            Sample entry value for {exercise.field}
          </legend>
          <div
            className="fg-exec-choices"
            role="radiogroup"
            aria-labelledby={filterLegendId}
          >
            {[true, false].map((value) => (
              <button
                key={String(value)}
                type="button"
                role="radio"
                className="action"
                aria-checked={filterValue === value}
                onClick={() => {
                  setFilterValue(value);
                  setSelectedId(undefined);
                }}
              >
                {exercise.field} = {value ? "True" : "False"}
              </button>
            ))}
          </div>
        </fieldset>
      )}

      {exercise.kind === "settings-gate" && (
        <fieldset className="fg-exec-group">
          <legend>Toggle which required settings are present</legend>
          <div className="fg-exec-choices">
            {exercise.settings.map((key) => (
              <label key={key} className="fg-exec-toggle">
                <input
                  type="checkbox"
                  checked={!!present[key]}
                  onChange={(event) => {
                    const checked = event.target.checked;
                    setPresent((current) => ({ ...current, [key]: checked }));
                    setSelectedId(undefined);
                  }}
                />
                <code>{key}</code>
              </label>
            ))}
          </div>
        </fieldset>
      )}

      {exercise.kind === "choice-scenario" && exercise.scenarios.length > 1 && (
        <fieldset className="fg-exec-group">
          <legend id={scenarioLegendId}>{exercise.sampleLabel}</legend>
          <div
            className="fg-exec-choices"
            role="radiogroup"
            aria-labelledby={scenarioLegendId}
          >
            {exercise.scenarios.map((scenario, index) => (
              <button
                key={scenario.id}
                type="button"
                role="radio"
                className="action"
                aria-checked={scenarioIndex === index}
                onClick={() => {
                  setScenarioIndex(index);
                  setSelectedId(undefined);
                }}
              >
                {scenario.label}
              </button>
            ))}
          </div>
        </fieldset>
      )}

      <fieldset className="fg-exec-group">
        <legend id={promptLegendId}>{activePrompt}</legend>
        <div
          className="fg-exec-choices"
          role="radiogroup"
          aria-labelledby={promptLegendId}
        >
          {resolution.options.map((option) => (
            <button
              key={option.id}
              type="button"
              role="radio"
              className="action"
              aria-checked={selectedId === option.id}
              onClick={() => setSelectedId(option.id)}
            >
              {option.label}
            </button>
          ))}
        </div>
      </fieldset>

      <div className="fg-exec-controls">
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

      <p id={hintId} className="fg-exec-hint" hidden={!showHint}>
        {exercise.hint}
      </p>

      <div
        className="fg-exec-feedback"
        data-correct={selectedId !== undefined ? isCorrect : undefined}
        role="status"
        aria-live="polite"
        aria-atomic="true"
      >
        {selectedId !== undefined && (
          <>
            <p>
              <strong>{isCorrect ? "Correct." : "Not quite."}</strong>{" "}
              {!isCorrect && correctOption
                ? `Expected: ${correctOption.label}. `
                : ""}
              {resolution.explanation}
            </p>
            <ol className="fg-exec-trace" aria-label="Execution trace">
              {resolution.trace.map((step) => (
                <li key={step.label}>
                  <strong>{step.label}:</strong> <code>{step.value}</code>
                </li>
              ))}
            </ol>
          </>
        )}
      </div>

      <p className="fg-exec-note">{exercise.note}</p>
    </section>
  );
}

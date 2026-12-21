"use client";

import { useId, useState } from "react";
import { GuideIcon } from "./field-guide";
import {
  type ExecutionExercise,
  type ExecutionResolution,
  executionExerciseKey,
  type LessonEvidenceInput,
  resolveCollectionFilter,
  resolveSettingsGate,
  type SelectExecutionOptions,
  selectExecutionExercise,
} from "./lesson-execution-logic";
import {
  collectionFilter,
  filterBehavior,
  settingsGate,
  teachingObservation,
  teachingObservations,
} from "./source-behavior";
import "./lesson-execution-exercise.css";

export { executionExerciseKey };

const parsers = {
  collectionFilter,
  filterBehavior,
  settingsGate,
  teachingObservation,
  teachingObservations,
};

export function deriveLessonExecutionExercise(
  evidence: LessonEvidenceInput[],
  focusPath?: string,
  options?: SelectExecutionOptions,
): ExecutionExercise | undefined {
  return selectExecutionExercise(evidence, parsers, focusPath, options);
}

function RadioOptionGroup<T extends string>({
  legend,
  options,
  selectedValue,
  onSelect,
}: {
  legend: string;
  options: { value: T; label: string }[];
  selectedValue: T | undefined;
  onSelect: (value: T) => void;
}) {
  const name = useId();
  return (
    <fieldset className="fg-exec-group">
      <legend>{legend}</legend>
      <div className="fg-exec-choices">
        {options.map((option) => (
          <label key={option.value} className="fg-exec-toggle fg-exec-radio">
            <input
              type="radio"
              name={name}
              value={option.value}
              checked={selectedValue === option.value}
              onChange={() => onSelect(option.value)}
            />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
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
        <RadioOptionGroup
          legend={`Sample entry value for ${exercise.field}`}
          options={[true, false].map((value) => ({
            value: String(value),
            label: `${exercise.field} = ${value ? "True" : "False"}`,
          }))}
          selectedValue={String(filterValue)}
          onSelect={(value) => {
            setFilterValue(value === "true");
            setSelectedId(undefined);
          }}
        />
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
        <RadioOptionGroup
          legend={exercise.sampleLabel}
          options={exercise.scenarios.map((scenario, index) => ({
            value: String(index),
            label: scenario.label,
          }))}
          selectedValue={String(scenarioIndex)}
          onSelect={(value) => {
            setScenarioIndex(Number(value));
            setSelectedId(undefined);
          }}
        />
      )}

      <RadioOptionGroup
        legend={activePrompt}
        options={resolution.options.map((option) => ({
          value: option.id,
          label: option.label,
        }))}
        selectedValue={selectedId}
        onSelect={setSelectedId}
      />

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

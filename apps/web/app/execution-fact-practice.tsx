"use client";

import { useId, useState } from "react";
import {
  buildExecutionFactPractice,
  type ExecutionFactPracticeModel,
  type LessonExecutionFactContext,
} from "./execution-fact-logic";
import { GuideIcon } from "./field-guide";
import "./execution-fact-practice.css";

export {
  buildExecutionFactPractice,
  executionFactKey,
  formatExecutionFactCitation,
  parseExecutionFact,
  selectLessonExecutionFact,
} from "./execution-fact-logic";

function RadioChoices({
  legend,
  options,
  selectedValue,
  onSelect,
}: {
  legend: string;
  options: { value: string; label: string }[];
  selectedValue: string | undefined;
  onSelect: (value: string) => void;
}) {
  const name = useId();
  return (
    <fieldset className="fg-fact-group">
      <legend>{legend}</legend>
      <div className="fg-fact-choices">
        {options.map((option) => (
          <label key={option.value} className="fg-fact-radio">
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

function PracticeBody({
  model,
  onOpen,
}: {
  model: ExecutionFactPracticeModel;
  onOpen: (path: string, line: number) => void;
}) {
  const headingId = useId();
  const hintId = useId();
  const [scenarioIndex, setScenarioIndex] = useState(0);
  const [selectedId, setSelectedId] = useState<string>();
  const [showHint, setShowHint] = useState(false);

  const scenario = model.scenarios[scenarioIndex] ?? model.scenarios[0];
  if (!scenario) return null;

  const isCorrect =
    selectedId !== undefined && selectedId === scenario.correctId;
  const correctOption = scenario.options.find(
    (option) => option.id === scenario.correctId,
  );

  function reset() {
    setScenarioIndex(0);
    setSelectedId(undefined);
    setShowHint(false);
  }

  return (
    <section
      className="fg-experiment fg-fact-practice"
      aria-labelledby={headingId}
      data-fact-kind={model.kind}
    >
      <div className="fg-fact-header">
        <h3 id={headingId} className="fg-fact-title">
          <GuideIcon name="Knowledge" /> {model.title}
        </h3>
        <button
          type="button"
          className="lesson-citation"
          onClick={() => onOpen(model.fact.path, model.fact.start_line)}
        >
          {model.citationLabel}
        </button>
      </div>

      <div className="fg-fact-meta">
        <span className="fg-fact-badge">
          {FACT_KIND_LABELS[model.kind] ?? model.kind.replaceAll("_", " ")}
        </span>
        {model.fact.enclosing_scope && (
          <span>
            Scope: <code>{model.fact.enclosing_scope}</code>
          </span>
        )}
        {model.kind === "sum_return" && (
          <span>
            Start value: <code>{model.fact.data.start_value}</code>
          </span>
        )}
        {model.kind === "membership_return" && (
          <span>
            Operator: <code>{model.fact.data.operator}</code>
          </span>
        )}
        {model.kind === "ternary_return" && (
          <span>
            Condition:{" "}
            <code>
              {model.fact.data.negated
                ? `not ${model.fact.data.condition}`
                : model.fact.data.condition}
            </code>
          </span>
        )}
      </div>

      <code className="fg-fact-code">{model.fact.expression}</code>

      <RadioChoices
        legend={
          model.kind === "comprehension_filter"
            ? `Illustrative sample for ${model.fact.data.target}`
            : model.kind === "membership_return"
              ? `Illustrative input for ${model.fact.data.target}`
              : model.kind === "ternary_return"
                ? `Illustrative input for ${model.fact.data.condition}`
                : model.kind === "len_return"
                  ? `Illustrative input for ${model.fact.data.target}`
                  : `Illustrative input for ${model.fact.data.iterable}`
        }
        options={model.scenarios.map((item, index) => ({
          value: String(index),
          label: item.label,
        }))}
        selectedValue={String(scenarioIndex)}
        onSelect={(value) => {
          setScenarioIndex(Number(value));
          setSelectedId(undefined);
        }}
      />

      {model.kind === "len_return" && "itemsLabel" in scenario && (
        <p className="fg-fact-sample-preview">
          Sample <code>{model.fact.data.target}</code>:{" "}
          <code>{scenario.itemsLabel}</code>
        </p>
      )}
      {model.kind === "sum_return" && "itemsLabel" in scenario && (
        <p className="fg-fact-sample-preview">
          Sample <code>{model.fact.data.iterable}</code>:{" "}
          <code>{scenario.itemsLabel}</code>
        </p>
      )}
      {model.kind === "membership_return" && "candidateLabel" in scenario && (
        <p className="fg-fact-sample-preview">
          Sample <code>{model.fact.data.target}</code>:{" "}
          <code>{scenario.candidateLabel}</code>
        </p>
      )}
      {model.kind === "ternary_return" && "inputLabel" in scenario && (
        <p className="fg-fact-sample-preview">
          Sample <code>{model.fact.data.condition}</code>:{" "}
          <code>{scenario.inputLabel}</code>
        </p>
      )}

      <RadioChoices
        legend={scenario.prompt}
        options={scenario.options.map((option) => ({
          value: option.id,
          label: option.label,
        }))}
        selectedValue={selectedId}
        onSelect={setSelectedId}
      />

      <div className="fg-fact-controls">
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
          Reset practice
        </button>
      </div>

      <p id={hintId} className="fg-fact-hint" hidden={!showHint}>
        {model.hint}
      </p>

      <div
        className="fg-fact-feedback"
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
              {scenario.explanation}
            </p>
            <ol className="fg-fact-trace" aria-label="Step-by-step evaluation">
              {scenario.trace.map((step) => (
                <li key={step.label}>
                  <strong>{step.label}:</strong> <code>{step.value}</code>
                </li>
              ))}
            </ol>
          </>
        )}
      </div>

      <details className="fg-fact-assumptions">
        <summary>Assumptions ({model.fact.assumptions.length})</summary>
        <ul>
          {model.fact.assumptions.map((assumption) => (
            <li key={assumption.id}>{assumption.description}</li>
          ))}
        </ul>
      </details>

      <p className="fg-fact-note">{model.boundaryNote}</p>
    </section>
  );
}

const FACT_KIND_LABELS: Record<string, string> = {
  comprehension_filter: "Filter comprehension",
  len_return: "Length check",
  sum_return: "Sum calculation",
  membership_return: "Membership check",
  ternary_return: "Conditional expression",
};

export function ExecutionFactPractice({
  fact,
  context,
  onOpen,
}: {
  fact: unknown;
  context?: LessonExecutionFactContext;
  onOpen: (path: string, line: number) => void;
}) {
  const model = buildExecutionFactPractice(fact, context);
  if (!model) return null;
  return <PracticeBody model={model} onOpen={onOpen} />;
}

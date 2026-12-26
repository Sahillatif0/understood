"use client";

import { useState } from "react";
import { type Comparison, comparisonCases, comparisonHint } from "./comparison";

export function ComparisonExplorer({
  comparison,
  wrongChoice,
}: {
  comparison: Comparison;
  wrongChoice?: string;
}) {
  const { operand, operator, target } = comparison;
  const cases = comparisonCases(comparison);
  const [index, setIndex] = useState(typeof target === "number" ? 1 : 0);
  const [prediction, setPrediction] = useState<boolean>();
  const { input, result } = cases[index];
  const hint = comparisonHint(comparison, wrongChoice);
  return (
    <>
      {hint && <p>{hint}</p>}
      <details className="my-2 min-w-0 space-y-2 text-sm [overflow-wrap:anywhere]">
        <summary className="cursor-pointer font-semibold">
          Try another input
        </summary>
        <p>
          Change the input and predict the result. Your grade stays the same.
        </p>
        <label className="flex flex-wrap items-center gap-2">
          Value of {operand}
          <select
            className="max-w-full rounded border p-1"
            value={index}
            onChange={(event) => {
              setIndex(Number(event.target.value));
              setPrediction(undefined);
            }}
          >
            {cases.map((entry, position) => (
              <option key={entry.input} value={position}>
                {JSON.stringify(entry.input)}
              </option>
            ))}
          </select>
        </label>
        <output className="block">
          <code>
            {JSON.stringify(input)} {operator} {JSON.stringify(target)}
          </code>
          {input === target || prediction !== undefined ? (
            <>
              {" evaluates to "}
              <strong>{result ? "True" : "False"}</strong>
              {prediction !== undefined &&
                (prediction === result
                  ? " — You predicted it."
                  : " — Your prediction was different.")}
            </>
          ) : (
            " = ?"
          )}
        </output>
        {input !== target && (
          <div className="flex flex-wrap gap-2">
            {prediction === undefined ? (
              <>
                <button
                  type="button"
                  className="action"
                  onClick={() => setPrediction(true)}
                >
                  Predict True
                </button>
                <button
                  type="button"
                  className="action"
                  onClick={() => setPrediction(false)}
                >
                  Predict False
                </button>
              </>
            ) : (
              <button
                type="button"
                className="action"
                onClick={() => setPrediction(undefined)}
              >
                Try again
              </button>
            )}
          </div>
        )}
      </details>
    </>
  );
}

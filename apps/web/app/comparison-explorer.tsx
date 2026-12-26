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
          Predict the result before changing the value. Your grade stays the
          same.
        </p>
        <label className="flex flex-wrap items-center gap-2">
          Value of {operand}
          <select
            className="max-w-full rounded border p-1"
            value={index}
            onChange={(event) => setIndex(Number(event.target.value))}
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
          {" evaluates to "}
          <strong>{result ? "True" : "False"}</strong>
        </output>
      </details>
    </>
  );
}

"use client";

import { useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";
import { api, type SourceFile, type SourceSlice } from "./api";
import {
  binarySizeExample,
  supportsBinarySizeExample,
} from "./byte-prediction-logic";

export function BytePredictionLab({
  base,
  path,
  parameters,
  open,
}: {
  base: string;
  path: string;
  parameters: string[];
  open?: (path: string, line: number) => void;
}) {
  const radioName = useId();
  const [bytes, setBytes] = useState(1024);
  const [selection, setSelection] = useState<"answer" | "alternative">();
  const [checked, setChecked] = useState(false);
  const source = useQuery({
    queryKey: [base, "byte-lab-source", path],
    enabled: parameters.includes("binary"),
    staleTime: Infinity,
    queryFn: async () => {
      const file = await api<SourceFile>(
        `${base}/file-at?path=${encodeURIComponent(path)}`,
      );
      return api<SourceSlice>(`${base}/files/${file.id}?start=1&lines=400`);
    },
  });
  if (!source.data || !supportsBinarySizeExample(source.data.text, parameters))
    return null;
  const options = binarySizeExample(bytes);
  const sourceLines = source.data.text.split("\n");
  const conversionLine = sourceLines.findIndex(
    (line) =>
      /\b1024\b/.test(line) &&
      /\bbinary\b/.test(line) &&
      !line.trim().startsWith("#"),
  );
  const sourceLine =
    source.data.start_line +
    (conversionLine >= 0
      ? conversionLine
      : sourceLines.findIndex((line) => /\b1024\b/.test(line)));
  function change(value: number) {
    setBytes(
      Number.isFinite(value)
        ? Math.max(0, Math.min(2048, Math.trunc(value)))
        : 0,
    );
    setSelection(undefined);
    setChecked(false);
  }
  return (
    <section className="byte-lab" aria-label="Binary size prediction">
      <ol className="byte-lab__progress" aria-label="Prediction progress">
        <li aria-current={!selection ? "step" : undefined}>Choose</li>
        <li aria-current={selection && !checked ? "step" : undefined}>
          Predict
        </li>
        <li aria-current={checked ? "step" : undefined}>Review</li>
      </ol>
      <p className="atlas-eyebrow">File sizes · Prediction lab</p>
      <h3>How will {bytes.toLocaleString("en-US")} bytes appear?</h3>
      <label className="byte-lab__number">
        Amount in bytes{" "}
        <input
          type="number"
          min="0"
          max="2048"
          value={bytes}
          onChange={(event) => change(Number(event.target.value))}
        />
      </label>
      <div className="byte-lab__ruler">
        <span
          className="ruler-note"
          aria-hidden="true"
          style={{
            left: `clamp(48px, ${(bytes / 2048) * 100}%, calc(100% - 48px))`,
          }}
        >
          Drag me
          <svg viewBox="0 0 88 48" aria-hidden="true">
            <path
              d="M77 1Q70 29 35 36l10-10m-10 10 13 3"
              stroke="#243745"
              fill="none"
              strokeWidth="2"
            />
            <path
              stroke="#d89423"
              strokeWidth="3"
              d="M7 31l-5-10m14 8V14m9 17 6-10"
            />
          </svg>
        </span>
        <svg
          viewBox="0 0 1024 85"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <rect
            x="3"
            y="10"
            width="1018"
            height="35"
            rx="5"
            fill="#e1e6f4"
            stroke="#304c8b"
            strokeWidth="3"
          />
          {Array.from({ length: 33 }, (_, index) => {
            const x = 3 + (index * 1018) / 32;
            return (
              <line
                key={x}
                x1={x}
                x2={x}
                y1="10"
                y2={index % 4 === 0 ? 29 : 21}
                stroke="#304c8b"
                strokeWidth="1.4"
                vectorEffect="non-scaling-stroke"
              />
            );
          })}
          <path
            d="M500 11v39m12-39v39"
            stroke="#304c8b"
            strokeWidth="2"
            vectorEffect="non-scaling-stroke"
          />
        </svg>
        <div className="byte-lab__ticks" aria-hidden="true">
          <span>0 B</span>
          <span>1,000 B</span>
          <span className="byte-lab__threshold">1,024 B</span>
          <span>2,048 B</span>
        </div>
        <input
          aria-label="Set bytes on ruler"
          type="range"
          min="0"
          max="2048"
          step="1"
          value={bytes}
          onChange={(event) => change(Number(event.target.value))}
        />
      </div>
      <fieldset>
        <legend>Binary units are on. What will the formatter show?</legend>
        <div className="byte-lab__answers">
          {(["answer", "alternative"] as const).map((key) => (
            <label key={key} data-selected={selection === key}>
              <input
                type="radio"
                name={`byte-lab-${radioName}`}
                checked={selection === key}
                onChange={() => {
                  setSelection(key);
                  setChecked(false);
                }}
              />
              {options[key]}
            </label>
          ))}
        </div>
      </fieldset>
      <button
        type="button"
        className="action fg-primary"
        disabled={!selection}
        onClick={() => setChecked(true)}
      >
        Check prediction
      </button>
      {checked && (
        <div className="byte-lab__feedback" role="status">
          <strong>
            {selection === "answer" ? "That’s right." : "Not quite."}
          </strong>
          <p>
            {bytes < 1024
              ? `${bytes} is below 1,024, so this example keeps the value in bytes.`
              : `A KiB contains 1,024 bytes. ${bytes} ÷ 1,024 is ${(bytes / 1024).toFixed(3)}, displayed here to one decimal place.`}{" "}
            The example shows {options.answer}.
          </p>
        </div>
      )}
      <p className="byte-lab__scope">
        This illustration uses the indexed conversion. The formatter does not
        run here.
      </p>
      {open && (
        <button
          type="button"
          className="fg-source-link"
          onClick={() => open(path, sourceLine)}
        >
          Explore the indexed conversion source
        </button>
      )}
    </section>
  );
}

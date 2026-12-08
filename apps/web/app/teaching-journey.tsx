"use client";

import { useEffect, useState } from "react";
import {
  type Depth,
  DepthSelect,
  readTeaching,
  saveTeaching,
} from "./teaching";

export type JourneyStep = {
  id: string;
  title: string;
  simple: string;
  detailed: string;
  technical: string;
  basis: "Indexed source" | "Static relationship" | "Evidence incomplete";
  source?: { path: string; start_line: number };
  target?: string;
  experiment?: "string-normalization" | "number-total";
};

export function GuidedJourney({
  title,
  id,
  steps,
  defaultDepth,
  open,
  investigate,
  choose,
  onVisit,
}: {
  title: string;
  id: string;
  steps: JourneyStep[];
  defaultDepth: Depth;
  open: (path: string, line: number) => void;
  investigate: () => void;
  choose?: (id: string) => void;
  onVisit?: (index: number) => void;
}) {
  const key = `understood:journey:1:${id}`;
  const [depth, setDepth] = useState<Depth>();
  const [active, setActive] = useState(0);
  const [completed, setCompleted] = useState(false);
  useEffect(() => {
    const saved = readTeaching(key);
    const restored = saved === "complete" ? 0 : Number(saved);
    const index = Number.isInteger(restored) && restored >= 0 ? restored : 0;
    setActive(index);
    onVisit?.(index);
    setCompleted(saved === "complete");
  }, [key, onVisit]);
  if (!steps.length) return null;
  const cursor = Math.min(Math.max(0, active), steps.length - 1);
  const step = steps[cursor];
  function visit(index: number) {
    setActive(index);
    onVisit?.(index);
    if (!completed) saveTeaching(key, String(index));
  }
  return (
    <section className="fg-journey" aria-label={title}>
      <div className="fg-teaching-bar">
        <h2>{title}</h2>
        <DepthSelect
          value={depth ?? defaultDepth}
          change={setDepth}
          label="Journey explanation depth"
        />
      </div>
      <ol className="fg-journey-route" aria-label="Teaching stops">
        {steps.map((stop, index) => (
          <li key={stop.id}>
            <button
              type="button"
              className="action"
              aria-current={index === cursor ? "step" : undefined}
              onClick={() => visit(index)}
            >
              <span aria-hidden="true">{index + 1}</span> {stop.title}
            </button>
          </li>
        ))}
      </ol>
      <div className="fg-journey-description" aria-live="polite" key={step.id}>
        <h3>{step.title}</h3>
        <p>{step[depth ?? defaultDepth]}</p>
        <small>{step.basis}</small>
        {step.experiment === "string-normalization" && <NormalizeExperiment />}
        {step.experiment === "number-total" && <TotalExperiment />}
        <div className="fg-teaching-options">
          {step.source && (
            <button
              type="button"
              className="fg-source-link"
              onClick={() => {
                if (step.source) open(step.source.path, step.source.start_line);
              }}
            >
              Open this source
            </button>
          )}
          {step.target && choose && (
            <button
              type="button"
              className="action"
              onClick={() => {
                if (step.target) choose(step.target);
              }}
            >
              Follow this feature
            </button>
          )}
        </div>
      </div>
      <div className="fg-teaching-options">
        {cursor > 0 && (
          <button
            type="button"
            className="action"
            onClick={() => visit(cursor - 1)}
          >
            Previous stop
          </button>
        )}
        {cursor < steps.length - 1 ? (
          <button
            type="button"
            className="action"
            onClick={() => visit(cursor + 1)}
          >
            Next stop
          </button>
        ) : (
          <button
            type="button"
            className="action"
            onClick={() => {
              setCompleted(true);
              saveTeaching(key, "complete");
            }}
          >
            {completed ? "Journey finished" : "Finish journey"}
          </button>
        )}
        <button type="button" className="fg-source-link" onClick={investigate}>
          Investigate technically
        </button>
      </div>
    </section>
  );
}

function NormalizeExperiment() {
  const [input, setInput] = useState("  Send Today  ");
  return (
    <details className="fg-teaching-check">
      <summary>Try the two operations on a sample</summary>
      <label className="field">
        Sample label
        <input
          value={input}
          maxLength={120}
          onChange={(event) => setInput(event.target.value)}
        />
      </label>
      <ol className="fg-label-flow" aria-live="polite">
        <li>
          Input <code>{JSON.stringify(input)}</code>
        </li>
        <li>
          Trimmed <code>{JSON.stringify(input.trim())}</code>
        </li>
        <li>
          Lowercase <code>{JSON.stringify(input.trim().toLowerCase())}</code>
        </li>
      </ol>
      <p className="text-sm">
        This illustrates the two cited operations on ordinary strings.
      </p>
    </details>
  );
}

function TotalExperiment() {
  const [second, setSecond] = useState(4);
  return (
    <details className="fg-teaching-check">
      <summary>Try adding two piles</summary>
      <label className="field">
        Items in the second pile
        <select
          className="action"
          value={second}
          onChange={(event) => setSecond(Number(event.target.value))}
        >
          {[0, 2, 4, 6].map((number) => (
            <option key={number} value={number}>
              {number}
            </option>
          ))}
        </select>
      </label>
      <ol className="fg-label-flow" aria-live="polite">
        <li>
          First pile <strong>3 items</strong>
        </li>
        <li>
          Second pile <strong>{second} items</strong>
        </li>
        <li>
          Together <strong>{3 + second} items</strong>
        </li>
      </ol>
      <p className="text-sm">Illustration of ordinary whole-number addition.</p>
    </details>
  );
}

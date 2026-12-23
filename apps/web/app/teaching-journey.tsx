"use client";

import { useEffect, useRef, useState } from "react";
import {
  type Depth,
  DepthSelect,
  readTeaching,
  saveTeaching,
} from "./teaching";
import { LessonMap, objectFor, SampleFlow } from "./teaching-scene";

export type JourneyStep = {
  id: string;
  title: string;
  simple: string;
  detailed: string;
  technical: string;
  basis:
    | "Indexed source"
    | "Static relationship"
    | "Evidence incomplete"
    | "Documented workflow · not verified at runtime";
  source?: { path: string; start_line: number };
  excerpt?: string;
  target?: string;
  experiment?: "string-normalization" | "number-total";
  settings?: string[];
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
  onDepthChange,
}: {
  title: string;
  id: string;
  steps: JourneyStep[];
  defaultDepth: Depth;
  open: (path: string, line: number) => void;
  investigate: () => void;
  choose?: (id: string) => void;
  onVisit?: (index: number) => void;
  onDepthChange?: (depth: Depth) => void;
}) {
  const key = `understood:journey:1:${id}`;
  const [depth, setDepth] = useState<Depth>();
  const [active, setActive] = useState(0);
  const [completed, setCompleted] = useState(false);
  const onVisitRef = useRef(onVisit);
  onVisitRef.current = onVisit;
  const maxIndex = Math.max(0, steps.length - 1);
  useEffect(() => {
    const saved = readTeaching(key);
    const restored = saved === "complete" ? 0 : Number(saved);
    const index =
      Number.isInteger(restored) && restored >= 0
        ? Math.min(restored, maxIndex)
        : 0;
    setActive(index);
    onVisitRef.current?.(index);
    setCompleted(saved === "complete");
  }, [key, maxIndex]);
  if (!steps.length) return null;
  const cursor = Math.min(Math.max(0, active), steps.length - 1);
  const step = steps[cursor];
  function visit(index: number) {
    setActive(index);
    onVisit?.(index);
    if (!completed) saveTeaching(key, String(index));
  }
  const incompleteCount = steps.filter(
    (item) => item.basis === "Evidence incomplete",
  ).length;
  function changeDepth(next: Depth) {
    setDepth(next);
    onDepthChange?.(next);
  }
  return (
    <section className="fg-journey fg-visual-lesson" aria-label={title}>
      <div className="fg-teaching-bar">
        <h2>{title}</h2>
        <DepthSelect
          value={depth ?? defaultDepth}
          change={changeDepth}
          label="Journey explanation depth"
        />
      </div>
      <p className="fg-journey-progress text-sm text-muted">
        Stop {cursor + 1} of {steps.length}
        {incompleteCount > 0
          ? ` · ${incompleteCount} incomplete ${incompleteCount === 1 ? "stop" : "stops"}`
          : ""}
        {completed ? " · Finished" : ""}
      </p>
      <p className="fg-lesson-current" aria-live="polite">
        {step[depth ?? defaultDepth]}
      </p>
      <LessonMap
        stops={steps.map((stop) => ({
          id: stop.id,
          label: stop.title,
          object: objectFor(stop.title),
          boundary: stop.basis !== "Indexed source",
        }))}
        active={cursor}
        select={visit}
      />
      <div className="fg-journey-description fg-lesson-reading" key={step.id}>
        <small>{step.basis}</small>
        {step.excerpt && (
          <figure
            className="fg-journey-excerpt"
            aria-label="Cited source excerpt"
          >
            <pre>
              <code>{step.excerpt.split(/\r?\n/).slice(0, 6).join("\n")}</code>
            </pre>
          </figure>
        )}
        {step.experiment === "string-normalization" && <NormalizeExperiment />}
        {step.experiment === "number-total" && <TotalExperiment />}
        {step.settings && <SettingsExperiment keys={step.settings} />}
        <div className="fg-teaching-options">
          {step.source && (
            <button
              type="button"
              className="fg-source-link"
              aria-label={`Open this source: ${step.source.path}:${step.source.start_line}`}
              onClick={() => {
                if (step.source) open(step.source.path, step.source.start_line);
              }}
            >
              {(depth ?? defaultDepth) === "technical"
                ? `${step.source.path}:${step.source.start_line}`
                : "Open this source"}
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
        {(completed || cursor > 0) && (
          <button
            type="button"
            className="fg-source-link"
            onClick={() => {
              setCompleted(false);
              setActive(0);
              onVisitRef.current?.(0);
              saveTeaching(key, "0");
            }}
          >
            Reset journey
          </button>
        )}
      </div>
    </section>
  );
}

export function NormalizeExperiment({ ascii = false }: { ascii?: boolean }) {
  const [input, setInput] = useState("  Send Today  ");
  return (
    <details className="fg-teaching-check">
      <summary>Try the two operations on a sample</summary>
      <label className="field">
        Sample label
        <input
          value={input}
          maxLength={120}
          onChange={(event) =>
            setInput(
              ascii
                ? Array.from(event.target.value)
                    .filter((char) => char >= " " && char <= "~")
                    .join("")
                : event.target.value,
            )
          }
        />
      </label>
      <div aria-live="polite">
        <SampleFlow
          active={2}
          objects={["collection", "source", "collection"]}
          steps={[
            <>
              Input <code>{JSON.stringify(input)}</code>
            </>,
            <>
              Trimmed <code>{JSON.stringify(input.trim())}</code>
            </>,
            <>
              Lowercase{" "}
              <code>{JSON.stringify(input.trim().toLowerCase())}</code>
            </>,
          ]}
        />
      </div>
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
      <ol className="fg-count-piles" aria-live="polite">
        {[
          ["First pile", 3],
          ["Second pile", second],
          ["Together", 3 + second],
        ].map(([label, n]) => (
          <li key={label}>
            <span className="fg-count-objects" aria-hidden="true">
              {quantityTokens.slice(0, Number(n)).map((token) => (
                <i key={token} />
              ))}
            </span>
            <strong>{label}</strong>
            <span>{n} items</span>
          </li>
        ))}
      </ol>
      <p className="text-sm">Illustration of ordinary whole-number addition.</p>
    </details>
  );
}

const quantityTokens = ["a", "b", "c", "d", "e", "f", "g", "h", "i"];

function SettingsExperiment({ keys }: { keys: string[] }) {
  const [available, setAvailable] = useState(() => new Set(keys));
  const missing = keys.filter((key) => !available.has(key));
  return (
    <details className="fg-teaching-check">
      <summary>Try the settings check</summary>
      <p>
        Assume the submission already passed the earlier checks. Switch off a
        required setting to see where this path stops.
      </p>
      <fieldset className="fg-teaching-options">
        <legend className="sr-only">Settings available in this sample</legend>
        {keys.map((key) => (
          <label className="fg-setting-toggle" key={key}>
            <input
              type="checkbox"
              checked={available.has(key)}
              onChange={(event) => {
                const next = new Set(available);
                if (event.target.checked) next.add(key);
                else next.delete(key);
                setAvailable(next);
              }}
            />
            <code>{key}</code>
          </label>
        ))}
      </fieldset>
      <div aria-live="polite">
        <SampleFlow
          active={2}
          alternate={missing.length > 0}
          objects={["message", "decision", "message"]}
          steps={[
            "Validated submission",
            "Check required settings",
            missing.length ? "Stop before sending" : "Attempt the request",
          ]}
        />
        <p>
          {missing.length
            ? "A required setting is missing, so the return runs before the request."
            : "All checked settings are present. The code can attempt sending. This example cannot confirm delivery."}
        </p>
      </div>
    </details>
  );
}

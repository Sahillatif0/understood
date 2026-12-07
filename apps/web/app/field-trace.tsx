"use client";

import { useEffect, useState } from "react";
import { fieldGuideAssets } from "./field-guide";

export type TraceCitation = {
  id: string;
  path: string;
  start_line: number;
  end_line: number;
  content: string;
  symbol_name: string | null;
  commit_sha?: string;
};
export type TraceStep = {
  id: string;
  title: string;
  simple: string;
  technical: string;
  evidence: TraceCitation[];
  support: string;
};
type LinkStatus = "resolved" | "inferred" | "unresolved";

function ComponentObject({ role }: { role?: string }) {
  const glyph = /database|persist|storage/i.test(role ?? "")
    ? "M8 7q8-6 16 0v16q-8 7-16 0ZM8 7q8 6 16 0M8 15q8 6 16 0"
    : /http|route|api|interface/i.test(role ?? "")
      ? "M6 7h20v17H6ZM6 12h20m-15 5h7m-7 3h11"
      : "m15 7-10 9 10 8m3-17 9 9-9 8";
  return (
    <>
      <svg
        viewBox="0 0 150 110"
        preserveAspectRatio="none"
        aria-hidden="true"
        className="fg-component-plate"
      >
        <path
          className="fg-plate-shadow"
          d="m9 24 13-12 116-1 10 10-1 75-9 10-123 1-9-10Z"
        />
        <path
          className="fg-plate-top"
          d="m6 18 14-11 114-2 12 9-12 10-122 1Z"
        />
        <path className="fg-plate-side" d="m135 21 11-7v77l-12 12-2-8Z" />
        <path
          className="fg-plate-face"
          d="m4 19 7-3 117-1 8 7-2 72-6 8-115-1-9-8Z"
        />
        <path
          className="fg-plate-ink"
          d="M10 26l3-5 112-1 6 4-1 69-4 4-111-1-6-6Zm126-2 7-6m-7 16 8-7m-8 16 8-7m-8 16 8-7m-8 16 8-7m-8 16 8-7m-8 16 8-7m-8 16 8-7m-8 16 8-7M23 9l-7 6M30 9l-7 6m12-4h33m36-2h23m4 4 4-4M17 92h15m5-1h6m65 1h16"
        />
      </svg>
      <svg
        viewBox="0 0 32 32"
        aria-hidden="true"
        className="fg-component-glyph"
      >
        <path d={glyph} />
      </svg>
    </>
  );
}

export function FieldTrace({
  title,
  steps,
  technical,
  setTechnical,
  open,
  revision,
  relationship,
  componentRole,
}: {
  title: string;
  steps: TraceStep[];
  technical: boolean;
  setTechnical: (value: boolean) => void;
  open: (path: string, line: number) => void;
  revision?: string;
  relationship: (from: TraceStep, to: TraceStep) => LinkStatus;
  componentRole: (step: TraceStep) => string | undefined;
}) {
  const [active, setActive] = useState(0);
  const [running, setRunning] = useState(false);
  const [inspector, setInspector] = useState(true);
  const [width, setWidth] = useState(31);
  const [reduced, setReduced] = useState(false);
  const [selectedEvidence, selectEvidence] = useState<string>();
  const index = Math.min(active, steps.length - 1);
  const step = steps[index];
  const current =
    step?.evidence.find((item) => item.id === selectedEvidence) ??
    step?.evidence[0];
  const windowStart = Math.max(0, Math.min(index - 2, steps.length - 5));
  const visible = steps.slice(windowStart, windowStart + 5);
  useEffect(() => {
    const media = matchMedia("(prefers-reduced-motion: reduce)");
    function preference() {
      setReduced(media.matches);
      if (media.matches) setRunning(false);
    }
    function visibility() {
      if (document.hidden) setRunning(false);
    }
    preference();
    media.addEventListener("change", preference);
    document.addEventListener("visibilitychange", visibility);
    return () => {
      media.removeEventListener("change", preference);
      document.removeEventListener("visibilitychange", visibility);
    };
  }, []);
  useEffect(() => {
    if (!running || reduced) return;
    const timer = window.setTimeout(() => {
      if (index >= steps.length - 1) {
        setRunning(false);
        return;
      }
      setActive(index + 1);
      selectEvidence(undefined);
    }, 1850);
    return () => window.clearTimeout(timer);
  }, [index, reduced, running, steps.length]);
  function seek(next: number) {
    setRunning(false);
    setActive(next);
    selectEvidence(undefined);
  }
  if (!step) return null;
  const label = (position: number) =>
    visible[position]?.title.replace(/^Behavior implemented by /, "");
  return (
    <section
      className="fg-trace-layout"
      data-inspector={inspector}
      style={{
        gridTemplateColumns: inspector
          ? `minmax(0,1fr) minmax(0,${width}%)`
          : "minmax(0,1fr)",
      }}
    >
      <div className="fg-trace-main">
        <header className="fg-trace-heading">
          {/* biome-ignore lint/performance/noImgElement: supplied static compass SVG */}
          <img src={`${fieldGuideAssets}/illustrations/compass.svg`} alt="" />
          <div>
            <p className="fg-kicker">Architecture and execution</p>
            <h2>{title}</h2>
          </div>
          {!inspector && (
            <button
              type="button"
              className="action"
              onClick={() => setInspector(true)}
              aria-expanded={false}
            >
              Open source inspector
            </button>
          )}
        </header>
        <div className="fg-trace-scroll">
          <div
            className="fg-trace-art"
            style={{ minWidth: `${visible.length * 132}px` }}
          >
            <svg
              aria-hidden="true"
              viewBox="0 0 1000 100"
              preserveAspectRatio="none"
              className="fg-trace-edges"
            >
              {visible.slice(1).map((to, position) => {
                const from = visible[position];
                const state = relationship(from, to);
                const x = (1000 / visible.length) * (position + 0.5);
                const next = x + 1000 / visible.length;
                const distance = next - x;
                const path = `M${x},50 C${x + distance * 0.33},34 ${next - distance * 0.33},66 ${next},50`;
                const moving =
                  running && !reduced && index === windowStart + position;
                return (
                  <g key={to.id} data-relation={state}>
                    <path d={path} vectorEffect="non-scaling-stroke" />
                    <circle
                      className="fg-edge-joint"
                      cx={(x + next) / 2}
                      cy="50"
                      r="3.5"
                    />
                    {moving && (
                      <circle r="8" className="fg-trace-marker">
                        <animateMotion
                          dur="1.75s"
                          path={path}
                          repeatCount="1"
                        />
                      </circle>
                    )}
                  </g>
                );
              })}
            </svg>
            <fieldset className="fg-trace-nodes">
              <legend className="sr-only">Indexed execution steps</legend>
              {visible.map((item, position) => (
                <button
                  type="button"
                  key={item.id}
                  aria-pressed={windowStart + position === index}
                  onClick={() => seek(windowStart + position)}
                >
                  <ComponentObject role={componentRole(item)} />
                  <strong>{label(position)?.replaceAll("_", " ")}</strong>
                  <small>
                    {componentRole(item) ??
                      item.evidence[0]?.path.split("/").at(-1)}
                  </small>
                </button>
              ))}
            </fieldset>
          </div>
        </div>
        <p className="fg-trace-legend">
          <span>Resolved</span>
          <span>Inferred handoff</span>
          <span>Unresolved</span>
          <small>Static trace of indexed source</small>
        </p>
        <div className="fg-player">
          {!reduced && (
            <button
              type="button"
              className="action fg-primary"
              onClick={() => {
                if (!running && index === steps.length - 1) setActive(0);
                selectEvidence(undefined);
                setRunning(!running);
              }}
              disabled={steps.length < 2}
            >
              {running ? "Ⅱ Pause" : "▶ Play"}
            </button>
          )}
          <button
            type="button"
            className="action"
            disabled={index === 0}
            onClick={() => seek(index - 1)}
            aria-label="Previous step"
          >
            ←
          </button>
          <button
            type="button"
            className="action"
            disabled={index >= steps.length - 1}
            onClick={() => seek(index + 1)}
            aria-label="Next step"
          >
            →
          </button>
          <input
            type="range"
            min={0}
            max={steps.length - 1}
            value={index}
            onChange={(event) => seek(Number(event.target.value))}
            aria-label="Execution step"
            aria-valuetext={`${index + 1} of ${steps.length}, ${step.title}`}
          />
          <span>
            {index + 1} / {steps.length}
          </span>
        </div>
        <section className="fg-trace-description">
          <fieldset className="fg-depth">
            <legend className="sr-only">Explanation depth</legend>
            <button
              type="button"
              className="action"
              aria-pressed={!technical}
              onClick={() => setTechnical(false)}
            >
              Simple
            </button>
            <button
              type="button"
              className="action"
              aria-pressed={technical}
              onClick={() => setTechnical(true)}
            >
              Technical
            </button>
          </fieldset>
          <h3>{step.title}</h3>
          {(technical ? step.technical : step.simple) && (
            <p>{technical ? step.technical : step.simple}</p>
          )}
          {step.support && <p className="text-xs text-muted">{step.support}</p>}
          <details className="fg-trace-details">
            <summary>Implementation details</summary>
            {step.evidence.map((item) => (
              <button
                key={item.id}
                type="button"
                className="fg-source-link"
                onClick={() => {
                  selectEvidence(item.id);
                  setInspector(true);
                }}
              >
                {item.path}:{item.start_line}
              </button>
            ))}
            <ol>
              {steps.map((item, position) => (
                <li key={item.id}>
                  <button
                    type="button"
                    aria-current={index === position ? "step" : undefined}
                    onClick={() => seek(position)}
                  >
                    {item.title}
                  </button>
                </li>
              ))}
            </ol>
          </details>
        </section>
      </div>
      {inspector && (
        <aside
          className="fg-source-inspector"
          aria-label="Synchronized source inspector"
        >
          <div className="fg-inspector-top">
            <h2>Source inspector</h2>
            <button
              type="button"
              className="action"
              onClick={() => setInspector(false)}
              aria-label="Close source inspector"
            >
              ×
            </button>
          </div>
          <label className="fg-inspector-size">
            Inspector width{" "}
            <input
              type="range"
              min={26}
              max={43}
              value={width}
              onChange={(event) => setWidth(Number(event.target.value))}
            />
          </label>
          {current ? (
            <>
              <p className="fg-inspector-path">{current.path}</p>
              <div className="fg-inspector-code" key={current.id}>
                <header>
                  <code>{current.path.split("/").at(-1)}</code>
                  <code>
                    {revision ??
                      (current.commit_sha &&
                        `Commit ${current.commit_sha.slice(0, 10)}`)}
                  </code>
                </header>
                {/* biome-ignore lint/a11y/noNoninteractiveTabindex: keyboard access to the scrollable source excerpt */}
                <pre tabIndex={0}>
                  {current.content
                    .trimEnd()
                    .split("\n")
                    .map((line, offset) => (
                      <span
                        className="fg-inspector-line"
                        data-range-start={offset === 0}
                        // biome-ignore lint/suspicious/noArrayIndexKey: immutable source line number
                        key={current.start_line + offset}
                      >
                        <span aria-hidden="true">
                          {current.start_line + offset}
                        </span>
                        {line || " "}
                      </span>
                    ))}
                </pre>
              </div>
              <button
                type="button"
                className="fg-source-link"
                onClick={() => open(current.path, current.start_line)}
              >
                Open revision ↗
              </button>
            </>
          ) : (
            <p>There is no retained source excerpt for this step.</p>
          )}
        </aside>
      )}
    </section>
  );
}

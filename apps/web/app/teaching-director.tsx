"use client";

import { useMutation } from "@tanstack/react-query";
import { useCallback, useRef, useState } from "react";
import { api } from "./api";
import type { TeachingClaim } from "./question-teaching";
import type { Depth } from "./teaching";
import { LessonEmblem, LessonMap, type SceneObject } from "./teaching-scene";

type Story = {
  title: string;
  introduction: string;
  nodes: { id: string; label: string; object: SceneObject; claim: number }[];
  links: { origin: string; target: string; label: string; claim: number }[];
};

type Experiment = {
  title: string;
  control: string;
  operation: "filter_min" | "sort" | "map_add" | "count" | "total";
  initial: number;
  samples: { label: string; value: number }[];
};

type Prediction = {
  title: string;
  question: string;
  claim: number;
  cases: { label: string; outcome: boolean }[];
};

type Brief = {
  subject: string;
  metaphor: string;
  objects: string[];
  composition: string;
  purpose: string;
  alt: string;
};

export type TeachingVisual = {
  story?: Story;
  experiment?: Experiment;
  prediction?: Prediction;
  illustration?: Brief;
};

export function DirectedStory({
  story,
  claims,
  depth,
  sources,
  analogy,
}: {
  story: Story;
  claims: TeachingClaim[];
  depth: Depth;
  sources: (claim: TeachingClaim) => React.ReactNode;
  analogy?: string | null;
}) {
  const [active, select] = useState(0);
  const [arrival, setArrival] = useState("");
  const current = useRef<HTMLDivElement>(null);
  const selectStop = useCallback((index: number) => {
    select(index);
    setArrival("");
  }, []);
  const stop = story.nodes[active];
  const claim = stop && claims[stop.claim];
  if (!claim) return null;
  const links = story.links.filter((link) => link.origin === stop.id);
  const hasLinearPath =
    story.links.length === story.nodes.length - 1 &&
    story.nodes
      .slice(0, -1)
      .every((node, index) =>
        story.links.some(
          (link) =>
            link.origin === node.id &&
            link.target === story.nodes[index + 1].id,
        ),
      );
  return (
    <section className="fg-lesson-section fg-director-story">
      <p className="fg-director-introduction">{story.introduction}</p>
      {analogy && <p className="fg-lesson-analogy">{analogy}</p>}
      <LessonMap
        stops={story.nodes.map((node) => ({
          ...node,
          boundary: claims[node.claim]?.support === "inferred",
        }))}
        active={active}
        select={selectStop}
        storyboard
        allowPlayback={hasLinearPath}
      />
      <div
        ref={current}
        tabIndex={-1}
        className="fg-lesson-current fg-director-current"
        aria-live="polite"
      >
        <strong>{stop.label}</strong>
        {arrival && (
          <>
            <span className="fg-director-arrival" aria-hidden="true">
              →
            </span>
            <span className="sr-only">{arrival}</span>
          </>
        )}
        {claim.support === "inferred" && <small>Static inference</small>}
        <p>{depth === "simple" ? (claim.simple ?? claim.text) : claim.text}</p>
        {sources(claim)}
      </div>
      {links.length > 0 && (
        <ul
          className="fg-director-links"
          aria-label="Connections from this stop"
        >
          {links.map((link) => {
            const next = story.nodes.findIndex(
              (node) => node.id === link.target,
            );
            const basis = claims[link.claim];
            if (next < 0 || !basis) return null;
            return (
              <li key={link.target}>
                <button
                  type="button"
                  className="fg-source-link"
                  onClick={() => {
                    select(next);
                    setArrival(link.label);
                    current.current?.focus();
                  }}
                >
                  {link.label} → {story.nodes[next].label}
                </button>
                {basis.support === "inferred" && (
                  <small>Static inference</small>
                )}
                {(depth !== "simple" || basis.support === "inferred") && (
                  <p>
                    {depth === "simple"
                      ? (basis.simple ?? basis.text)
                      : basis.text}
                  </p>
                )}
                {depth === "technical" && sources(basis)}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

export function SourcePrediction({
  prediction,
  explanation,
  sources,
}: {
  prediction: Prediction;
  explanation: string;
  sources: React.ReactNode;
}) {
  const [active, select] = useState(0);
  const [guess, predict] = useState<boolean | null>(null);
  const focusSample = useRef(false);
  const attachSample = useCallback((sample: HTMLParagraphElement | null) => {
    if (!sample || !focusSample.current) return;
    focusSample.current = false;
    sample.focus({ preventScroll: true });
    sample.scrollIntoView({ block: "nearest", behavior: "instant" });
  }, []);

  const current = prediction.cases[active];
  const other = prediction.cases[1 - active];
  if (!current || !other) return null;
  return (
    <details className="fg-teaching-check fg-prediction">
      <summary>Try a prediction</summary>
      <section className="fg-prediction-body" aria-label={prediction.title}>
        <h3>{prediction.title}</h3>
        <p
          className="fg-prediction-sample"
          key={active}
          ref={attachSample}
          tabIndex={-1}
        >
          Sample {active + 1} of 2 · {current.label}
        </p>
        <fieldset>
          <legend>{prediction.question}</legend>
          <div className="fg-prediction-answers">
            {[true, false].map((answer) => (
              <button
                key={answer ? "yes" : "no"}
                type="button"
                className="action"
                aria-pressed={guess === answer}
                onClick={() => predict(answer)}
              >
                {answer ? "Yes" : "No"}
              </button>
            ))}
          </div>
        </fieldset>
        <div className="fg-prediction-feedback" role="status">
          {guess !== null && (
            <>
              <p>
                <strong>
                  {guess === current.outcome ? "Correct." : "Not quite."}
                </strong>{" "}
                The answer for this sample is {current.outcome ? "yes" : "no"}.
              </p>
              <p>{explanation}</p>
            </>
          )}
        </div>
        {guess !== null && sources}
        <footer className="fg-prediction-footer">
          <p>Illustrates the cited rule. Does not run the project.</p>
          <button
            type="button"
            className="fg-source-link"
            aria-label={`Switch to ${other.label}`}
            onClick={() => {
              focusSample.current = true;
              select(1 - active);
              predict(null);
            }}
          >
            Switch sample
          </button>
        </footer>
      </section>
    </details>
  );
}

export function ComposedExperiment({ experiment }: { experiment: Experiment }) {
  const { operation, initial, samples } = experiment;
  const [value, setValue] = useState(initial);
  const [reversed, setReversed] = useState(false);
  const [selected, setSelected] = useState(
    samples.map((sample) => sample.label),
  );
  const [showReason, setShowReason] = useState(false);
  const active = samples.filter((sample) => selected.includes(sample.label));
  const output =
    operation === "sort"
      ? [...active].sort((a, b) => (a.value - b.value) * (reversed ? -1 : 1))
      : samples;
  const total = active.reduce((sum, sample) => sum + sample.value, 0);
  const result = {
    filter_min: `${active.filter((sample) => sample.value >= value).length} meet the minimum of ${value}`,
    sort: reversed ? "Highest values first" : "Lowest values first",
    map_add: `Add ${value} to each selected item`,
    count: `${active.length} selected`,
    total: active.length
      ? `${active.map((sample) => sample.value).join(" + ")} = ${total}`
      : "0 items contribute to the total",
  }[operation];
  return (
    <section
      className="fg-lesson-section fg-director-experiment"
      aria-label={experiment.title}
    >
      <h3>{experiment.title}</h3>
      <p>
        Illustrative exercise with sample values. Project behavior is described
        in the source-linked lesson.
      </p>
      <div className="fg-director-controls">
        {operation === "filter_min" || operation === "map_add" ? (
          <label>
            {experiment.control} <output>{value}</output>
            <input
              type="range"
              min={0}
              max={100}
              value={value}
              onChange={(event) => setValue(event.target.valueAsNumber)}
            />
          </label>
        ) : operation === "sort" ? (
          <button
            type="button"
            className="action"
            onClick={() => setReversed(!reversed)}
          >
            Reverse the order
          </button>
        ) : (
          <p>Select the items that contribute to the result.</p>
        )}
        <button
          type="button"
          className="fg-source-link"
          onClick={() => {
            setSelected(samples.map((sample) => sample.label));
            setValue(initial);
            setReversed(false);
            setShowReason(false);
          }}
        >
          Reset example
        </button>
      </div>
      <ul className="fg-director-samples" aria-label="Sample results">
        {output.map((sample) => (
          <SampleResult
            key={sample.label}
            sample={sample}
            operation={operation}
            threshold={value}
            selected={selected.includes(sample.label)}
            toggle={() =>
              setSelected((current) =>
                current.includes(sample.label)
                  ? current.filter((id) => id !== sample.label)
                  : [...current, sample.label],
              )
            }
          />
        ))}
      </ul>
      <p className="fg-director-result" role="status">
        {result}
      </p>
      <button
        type="button"
        className="fg-source-link"
        aria-expanded={showReason}
        onClick={() => setShowReason(!showReason)}
      >
        {showReason ? "Hide reasoning" : "Show reasoning"}
      </button>
      {showReason && (
        <p className="fg-lesson-analogy">
          {
            {
              filter_min:
                "Compare each value with the minimum. A value equal to the minimum is included.",
              sort: "Compare the values to put the items in order. Items with the same value keep their original order.",
              map_add:
                "Apply the same addition to every item. Each item keeps its name and receives a new value.",
              count:
                "Each checked item contributes one, whatever value it carries.",
              total:
                "Add only the values of the checked items. Unchecked items contribute nothing.",
            }[operation]
          }
        </p>
      )}
    </section>
  );
}

function SampleResult({
  sample,
  operation,
  threshold,
  selected,
  toggle,
}: {
  sample: Experiment["samples"][number];
  operation: Experiment["operation"];
  threshold: number;
  selected: boolean;
  toggle: () => void;
}) {
  const excluded =
    !selected || (operation === "filter_min" && sample.value < threshold);
  return (
    <li data-excluded={excluded}>
      <LessonEmblem kind="record" />
      {operation === "count" || operation === "total" ? (
        <label>
          <input type="checkbox" checked={selected} onChange={toggle} />{" "}
          {sample.label}
        </label>
      ) : (
        <span>{sample.label}</span>
      )}
      <strong>
        {operation === "map_add"
          ? `${sample.value} → ${sample.value + threshold}`
          : sample.value}
      </strong>
      {operation === "filter_min" && (
        <small>{excluded ? "Below minimum" : "Included"}</small>
      )}
    </li>
  );
}

export function LessonIllustration({
  brief,
  base,
}: {
  brief: Brief;
  base: string;
}) {
  const [description, setDescription] = useState("");
  const [consent, setConsent] = useState(false);
  const picture = useMutation({
    retry: false,
    mutationFn: (reviewedBrief: string) =>
      api<{ png_base64: string; cached: boolean }>(
        `${base}/teaching/illustrations`,
        {
          method: "POST",
          body: JSON.stringify({ brief: reviewedBrief, consent }),
        },
      ),
  });
  return (
    <details className="fg-teaching-check fg-director-art">
      <summary>Illustrate the analogy</summary>
      <p>
        <strong>{brief.subject}</strong> · {brief.purpose}
      </p>
      <p>
        {brief.metaphor} {brief.composition}
      </p>
      <p>Suggested objects: {brief.objects.join(", ")}.</p>
      <p>
        Write a short description of the familiar scene. Only that description
        and the Field Guide style are sent to the image service.
      </p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (consent) picture.mutate(description);
        }}
      >
        <label className="field">
          Illustration description
          <textarea
            required
            minLength={8}
            maxLength={400}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </label>
        <label>
          <input
            type="checkbox"
            checked={consent}
            onChange={(event) => setConsent(event.target.checked)}
          />{" "}
          Send this description to OpenAI Images
        </label>
        <button
          className="action"
          type="submit"
          disabled={!consent || picture.isPending}
        >
          {picture.isPending ? "Drawing…" : "Generate illustration"}
        </button>
      </form>
      {picture.isError && <p role="status">{picture.error.message}</p>}
      {picture.data && (
        <figure>
          {/* The API accepts bounded PNG bytes only. */}
          {/* biome-ignore lint/performance/noImgElement: validated inline PNG, with no remote browser request */}
          <img
            src={`data:image/png;base64,${picture.data.png_base64}`}
            alt={`Concept illustration requested: ${picture.variables ?? description}`}
            width={1024}
            height={1024}
          />
          <figcaption>
            {picture.data.cached
              ? "Saved illustration"
              : "Generated concept illustration"}
          </figcaption>
        </figure>
      )}
    </details>
  );
}

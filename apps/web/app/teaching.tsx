"use client";

import { useEffect, useRef, useState } from "react";
import type { Version } from "./api";
import { GuideIcon, InkArrow } from "./field-guide";
import { SourcePreview } from "./source-preview";

export type Depth = "simple" | "detailed" | "technical";
export const depths: Depth[] = ["simple", "detailed", "technical"];
export type TeachingCitation = {
  id: string;
  side: "before" | "after";
  version_id: string;
  path: string;
  start_line: number;
  end_line: number;
  content: string;
};
type Edition = {
  revision_id: string;
  evidence_id: string;
  line: number;
  keep_true: boolean;
};
export type FilterLesson = {
  schema_version: 1;
  subject_kind: "change";
  subject_id: string;
  project_id: string;
  evidence_digest: string;
  capability_id: string | null;
  title: string;
  evidence: TeachingCitation[];
  experience: {
    kind: "filter_reversal";
    behavior_basis: "source_established";
    field: string;
    collection: string;
    before: Edition;
    after: Edition;
  };
  depths: Record<Depth, [string, string, string]>;
  check: "predict_boolean" | null;
  limitations: string[];
};

export function readTeaching(key: string) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}
export function saveTeaching(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Keep this interaction usable in browsers that block storage.
  }
}
export function DepthSelect({
  value,
  change,
  label = "Explanation depth",
}: {
  value: Depth;
  change: (value: Depth) => void;
  label?: string;
}) {
  return (
    <label className="fg-teaching-depth">
      <span>{label}</span>
      <select
        className="action"
        aria-label={label}
        value={value}
        onChange={(event) => change(event.target.value as Depth)}
      >
        {depths.map((depth) => (
          <option key={depth} value={depth}>
            {depth[0].toUpperCase() + depth.slice(1)}
          </option>
        ))}
      </select>
    </label>
  );
}

const stepTitles = [
  "Start with two entries",
  "Apply the rule",
  "See what comes back",
];

export function filterSummary(lesson: FilterLesson, depth: Depth) {
  const { field, before, after, collection } = lesson.experience;
  const previous = String(before.keep_true);
  const current = String(after.keep_true);
  if (depth === "technical")
    return `The predicate on ${field} in ${collection} reversed. For Boolean values, the match changed from ${previous} to ${current}.`;
  if (depth === "detailed")
    return `The filter checks ${field.replaceAll("_", " ")} on each entry. Its rule for Boolean values switched from ${previous} to ${current}.`;
  return `An entry with ${field.replaceAll("_", " ")} set to ${previous} passed the earlier rule. The selected rule keeps entries with ${current}.`;
}

export function FilterStory({
  lesson,
  versions,
  latest,
  depth,
  setDepth,
  close,
  backLabel = "Back to briefing",
  technical,
}: {
  lesson: FilterLesson;
  versions: Version[];
  latest?: string;
  depth: Depth;
  setDepth: (value: Depth) => void;
  close: () => void;
  backLabel?: string;
  technical: () => void;
}) {
  const key = progressKey(lesson);
  const [step, setStep] = useState(0);
  const [side, setSide] = useState<"before" | "after">("after");
  const [prediction, predict] = useState<boolean>();
  const [sample, setSample] = useState(false);
  const [citation, setCitation] = useState<TeachingCitation>();
  const heading = useRef<HTMLHeadingElement>(null);
  const stepHeading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    const saved = Number(readTeaching(key));
    if (saved >= 0 && saved < stepTitles.length && Number.isInteger(saved))
      setStep(saved);
    heading.current?.focus();
  }, [key]);
  const { experience } = lesson;
  const edition = experience[side];
  const field = experience.field.replaceAll("_", " ");
  const excerpt = lesson.evidence.find(
    (item) =>
      item.id === edition.evidence_id &&
      item.version_id === edition.revision_id,
  );
  const copy = lesson.depths[depth]?.[step];
  const expected = sample === edition.keep_true;
  function move(next: number) {
    setStep(next);
    saveTeaching(key, String(next));
    stepHeading.current?.focus();
  }
  function inspect(which: "before" | "after") {
    const pick = experience[which];
    const item = lesson.evidence.find(
      (e) => e.id === pick.evidence_id && e.version_id === pick.revision_id,
    );
    if (item) setCitation({ ...item, start_line: pick.line });
  }
  return (
    <section className="fg-teaching-story" aria-labelledby="fg-story-title">
      <div className="fg-teaching-bar">
        <p className="fg-kicker">Guided lesson</p>
        <DepthSelect value={depth} change={setDepth} />
      </div>
      <h2 tabIndex={-1} ref={heading} id="fg-story-title">
        {lesson.title}
      </h2>
      <p>
        The earlier rule kept entries with {field} set to{" "}
        <strong>{String(experience.before.keep_true)}</strong>. The selected
        rule keeps entries with {field} set to{" "}
        <strong>{String(experience.after.keep_true)}</strong>.
      </p>
      <div className="fg-teaching-bar">
        <fieldset className="fg-teaching-options">
          <legend className="sr-only">Filter revision</legend>
          {(["before", "after"] as const).map((value) => (
            <button
              className="action"
              type="button"
              key={value}
              aria-pressed={side === value}
              onClick={() => {
                setSide(value);
                predict(undefined);
              }}
            >
              {value === "before" ? "Earlier rule" : "Selected rule"}
            </button>
          ))}
        </fieldset>
        <span className="fg-teaching-stage">Step {step + 1} of 3</span>
      </div>
      <div className="fg-teaching-spread">
        <div className="fg-teaching-reading">
          <h3 tabIndex={-1} ref={stepHeading}>
            {stepTitles[step]}
          </h3>
          <p>
            {copy ??
              "This depth is unavailable for this step. The exact indexed source is available below."}
          </p>
          {step > 0 && (
            <p>
              The {side === "before" ? "earlier" : "selected"} rule keeps the
              entry whose {field} value is{" "}
              <strong>{String(edition.keep_true)}</strong>.
            </p>
          )}
          {depth === "technical" && excerpt && (
            <pre>
              <code>
                {excerpt.content
                  .split("\n")
                  [edition.line - excerpt.start_line]?.trim()}
              </code>
            </pre>
          )}
          <div className="fg-teaching-options">
            {step > 0 && (
              <button
                type="button"
                className="action"
                onClick={() => move(step - 1)}
              >
                Previous step
              </button>
            )}
            {step < 2 && (
              <button
                type="button"
                className="action"
                onClick={() => move(step + 1)}
              >
                Next step
              </button>
            )}
          </div>
        </div>
        <figure className="fg-teaching-figure" key={side}>
          {[true, false].map((value) => (
            <div className="fg-teaching-entry" key={String(value)}>
              <span>
                {field} is <strong>{String(value)}</strong>
              </span>
              {step > 0 && (
                <>
                  <InkArrow />
                  <strong data-kept={value === edition.keep_true}>
                    {value === edition.keep_true ? "Kept" : "Left out"}
                  </strong>
                </>
              )}
            </div>
          ))}
          <figcaption>Source-based model using sample values</figcaption>
        </figure>
      </div>
      {lesson.check === "predict_boolean" && (
        <details className="fg-teaching-check">
          <summary>
            <GuideIcon name="Knowledge" /> Try a prediction
          </summary>
          <label>
            <input
              type="checkbox"
              checked={sample}
              onChange={(event) => {
                setSample(event.target.checked);
                predict(undefined);
              }}
            />{" "}
            Sample entry has {field} set to true
          </label>
          <p>
            With {field} set to <strong>{String(sample)}</strong>, will this
            entry be returned?
          </p>
          <div className="fg-teaching-options">
            {[true, false].map((value) => (
              <button
                type="button"
                className="action"
                key={String(value)}
                aria-pressed={prediction === value}
                onClick={() => predict(value)}
              >
                {value ? "Returned" : "Left out"}
              </button>
            ))}
          </div>
          <p role="status">
            {prediction !== undefined &&
              `${prediction === expected ? "Correct. " : "Try tracing the rule again. "}${
                expected
                  ? "The entry is returned because its value matches the rule."
                  : "The entry is left out because its value does not match the rule."
              }`}
          </p>
        </details>
      )}
      <details className="fg-teaching-check">
        <summary>Show how we know</summary>
        <div className="fg-teaching-options">
          <button
            type="button"
            className="fg-source-link"
            onClick={() => inspect("before")}
          >
            Open earlier source
          </button>
          <button
            type="button"
            className="fg-source-link"
            onClick={() => inspect("after")}
          >
            Open selected source
          </button>
        </div>
        {lesson.limitations.map((limit) => (
          <p key={limit}>{limit}</p>
        ))}
      </details>
      <div className="fg-teaching-bar">
        <button type="button" className="fg-source-link" onClick={close}>
          {backLabel}
        </button>
        <button type="button" className="action" onClick={technical}>
          Investigate technically
        </button>
      </div>
      {citation && (
        <SourcePreview
          root={`/repositories/${lesson.project_id}/versions`}
          citation={citation}
          version={versions.find((item) => item.id === citation.version_id)}
          latestPublishedId={latest}
          close={() => setCitation(undefined)}
        />
      )}
    </section>
  );
}

function progressKey(lesson: FilterLesson) {
  return `understood:teaching:${lesson.schema_version}:${lesson.project_id}:${lesson.experience.before.revision_id}:${lesson.experience.after.revision_id}:${lesson.subject_id}:${lesson.evidence_digest}`;
}

export function hasProgress(lesson: FilterLesson) {
  return readTeaching(progressKey(lesson)) !== null;
}

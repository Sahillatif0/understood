"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api, type Version } from "./api";
import { GuideIcon } from "./field-guide";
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

function entryName(field: string, value: boolean) {
  if (field === "archived") return value ? "Archived notes" : "Active notes";
  return value
    ? `Entries marked ${field}`
    : `Entries without the ${field} mark`;
}

export function FilterContrast({ lesson }: { lesson: FilterLesson }) {
  const { field, before, after } = lesson.experience;
  return (
    <dl className="fg-rule-contrast" aria-label="What the filter keeps">
      <div>
        <dt>Earlier rule kept</dt>
        <dd>{entryName(field, before.keep_true)}</dd>
      </div>
      <div>
        <dt>Current rule keeps</dt>
        <dd>{entryName(field, after.keep_true)}</dd>
      </div>
    </dl>
  );
}

export function filterSummary(lesson: FilterLesson, depth: Depth) {
  const { field, before, after, collection } = lesson.experience;
  const previous = String(before.keep_true);
  const current = String(after.keep_true);
  if (depth === "technical")
    return `The predicate on ${field} in ${collection} reversed. For Boolean values, the match changed from ${previous} to ${current}.`;
  if (depth === "detailed")
    return `The filter checks ${field.replaceAll("_", " ")} on each entry. Its rule for Boolean values switched from ${previous} to ${current}.`;
  return `Earlier, the list kept ${entryName(field, before.keep_true).toLowerCase()}. Now it keeps ${entryName(field, after.keep_true).toLowerCase()}.`;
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
  onStep,
}: {
  lesson: FilterLesson;
  versions: Version[];
  latest?: string;
  depth: Depth;
  setDepth: (value: Depth) => void;
  close: () => void;
  backLabel?: string;
  technical: () => void;
  onStep?: (step: number) => void;
}) {
  const key = progressKey(lesson);
  const [step, setStep] = useState(0);
  const [side, setSide] = useState<"before" | "after">("after");
  const [prediction, predict] = useState<boolean>();
  const [sample, setSample] = useState(false);
  const [run, replay] = useState(0);
  const [paused, pause] = useState(false);
  const [citation, setCitation] = useState<TeachingCitation>();
  const client = useQueryClient();
  const savePractice = useMutation({
    mutationFn: ({
      rule,
      sample,
      predicted,
    }: {
      rule: "before" | "after";
      sample: boolean;
      predicted: boolean;
    }) =>
      api(
        `/repositories/${lesson.project_id}/versions/${lesson.experience.after.revision_id}/development/practice?baseline=${lesson.experience.before.revision_id}`,
        {
          method: "POST",
          body: JSON.stringify({
            subject: lesson.subject_id,
            evidence_digest: lesson.evidence_digest,
            rule,
            sample,
            predicted,
          }),
        },
      ),
    onSuccess: () =>
      client.invalidateQueries({
        predicate: (query) => query.queryKey.includes("learning-activity"),
      }),
  });
  const heading = useRef<HTMLHeadingElement>(null);
  const stepHeading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    const saved = Number(readTeaching(key));
    if (saved >= 0 && saved < stepTitles.length && Number.isInteger(saved)) {
      setStep(saved);
      onStep?.(saved);
    }
    setSide(readTeaching(`${key}:rule`) === "before" ? "before" : "after");
    heading.current?.focus();
  }, [key, onStep]);
  const { experience } = lesson;
  const edition = experience[side];
  const field = experience.field.replaceAll("_", " ");
  const sampleNames =
    experience.field === "archived"
      ? ["Sketch tomorrow’s ideas", "Notes from last week"]
      : ["First sample", "Second sample"];
  const excerpt = lesson.evidence.find(
    (item) =>
      item.id === edition.evidence_id &&
      item.version_id === edition.revision_id,
  );
  const copy = lesson.depths[depth]?.[step];
  const expected = sample === edition.keep_true;
  function move(next: number) {
    setStep(next);
    onStep?.(next);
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
      <p>{filterSummary(lesson, "simple")}</p>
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
                saveTeaching(`${key}:rule`, value);
                predict(undefined);
                savePractice.reset();
              }}
            >
              {value === "before" ? "Earlier rule" : "Selected rule"}
            </button>
          ))}
        </fieldset>
        <span className="fg-teaching-stage">
          <progress aria-hidden="true" max={3} value={step + 1} />
          Step {step + 1} of 3
        </span>
      </div>
      <div className="fg-teaching-spread">
        <div className="fg-teaching-reading">
          <h3 tabIndex={-1} ref={stepHeading}>
            {stepTitles[step]}
          </h3>
          <p>
            {depth === "simple" && step === 0 && experience.field === "archived"
              ? "An active note is still in use. An archived note is set aside. Imagine sorting two slips of paper by that label."
              : (copy ??
                "This depth is unavailable for this step. The exact indexed source is available below.")}
          </p>
          {step > 0 && (
            <p>
              This rule lets{" "}
              <strong>
                {entryName(field, edition.keep_true).toLowerCase()}
              </strong>{" "}
              through.
            </p>
          )}
          {depth !== "simple" && step > 0 && excerpt && (
            <div className="fg-code-notes">
              <pre>
                <code>
                  {excerpt.content
                    .split("\n")
                    [edition.line - excerpt.start_line]?.trim()}
                </code>
              </pre>
              <dl>
                <dt>Read each item</dt>
                <dd>
                  The <code>for</code> clause takes items from{" "}
                  <code>{experience.collection}</code> in order.
                </dd>
                <dt>Test it</dt>
                <dd>
                  The <code>if</code> clause reads{" "}
                  <code>{experience.field}</code>
                  {!edition.keep_true && (
                    <>
                      {" "}
                      and <code>not</code> reverses the test
                    </>
                  )}
                  .
                </dd>
                <dt>Keep the original</dt>
                <dd>
                  The expression before <code>for</code> adds that same item to
                  the new list.
                </dd>
              </dl>
            </div>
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
            {step === 2 && (
              <button
                type="button"
                className="action"
                onClick={() => {
                  saveTeaching(`${key}:complete`, "yes");
                  close();
                }}
              >
                Finish lesson
              </button>
            )}
          </div>
        </div>
        <figure className="fg-teaching-figure fg-sorting">
          <div className="fg-sort-head">
            <span>Incoming notes</span>
            <span>Rule</span>
            <span>Sorted notes</span>
          </div>
          <div
            className="fg-sort-board"
            key={`${side}:${step}:${run}`}
            data-paused={paused}
          >
            {[false, true].map((value) => (
              <div className="fg-sort-lane" key={String(value)}>
                <span aria-hidden="true">··········</span>
                <div
                  className="fg-sort-slip"
                  data-kept={value === edition.keep_true}
                  data-sort={step > 0}
                >
                  <strong>{sampleNames[Number(value)]}</strong>
                  <small>
                    {entryName(field, value)}
                    {depth !== "simple" && ` · ${String(value)}`}
                  </small>
                </div>
                <span className="fg-sort-destination">
                  {step > 0 &&
                    (value === edition.keep_true ? "Kept" : "Left out")}
                </span>
              </div>
            ))}
          </div>
          <figcaption>
            Illustration using invented samples and the indexed rule.
          </figcaption>
          {step > 0 && (
            <div className="fg-teaching-options">
              <button
                type="button"
                className="action"
                onClick={() => {
                  pause(false);
                  replay(run + 1);
                }}
              >
                Replay sorting
              </button>
              <button
                type="button"
                className="action"
                onClick={() => pause(!paused)}
              >
                {paused ? "Resume movement" : "Pause movement"}
              </button>
            </div>
          )}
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
                savePractice.reset();
              }}
            />{" "}
            {experience.field === "archived"
              ? "Try the archived note instead of the active note"
              : `Mark the sample as ${field}`}
          </label>
          <p>
            Will <strong>{sampleNames[Number(sample)]}</strong> be returned by
            this rule?
          </p>
          <div className="fg-teaching-options">
            {[true, false].map((value) => (
              <button
                type="button"
                className="action"
                key={String(value)}
                aria-pressed={prediction === value}
                onClick={() => {
                  predict(value);
                  savePractice.reset();
                }}
              >
                {value ? "Returned" : "Left out"}
              </button>
            ))}
          </div>
          <p role="status">
            {prediction !== undefined &&
              `${prediction === expected ? "Correct. " : "Follow the label before choosing an outcome. "}${sampleNames[Number(sample)]} belongs with ${entryName(field, sample).toLowerCase()}. The rule keeps ${entryName(field, edition.keep_true).toLowerCase()}, so this entry is ${expected ? "returned" : "left out"}. Try changing the sample or the rule.`}
          </p>
          {prediction !== undefined && (
            <button
              type="button"
              className="fg-source-link"
              disabled={savePractice.isPending || savePractice.isSuccess}
              onClick={() =>
                savePractice.mutate({
                  rule: side,
                  sample,
                  predicted: prediction,
                })
              }
            >
              {savePractice.isSuccess
                ? "Saved to practice history"
                : "Save this attempt"}
            </button>
          )}
          {savePractice.error && (
            <p role="status">{savePractice.error.message}</p>
          )}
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

export function lessonFinished(lesson: FilterLesson) {
  return readTeaching(`${progressKey(lesson)}:complete`) === "yes";
}

"use client";

import { useQuery } from "@tanstack/react-query";
import { type CSSProperties, useId, useState } from "react";
import { api } from "./api";
import { NormalizeExperiment } from "./teaching-journey";
import "./visual-decision.css";

type SelectEvidence = (point?: {
  path: string;
  line: number;
  title: string;
}) => void;

type DecisionJourney = {
  id: string;
  title: string;
  steps: string[];
  end: {
    title: string;
    text: string;
    source: { path: string; line: number };
  } | null;
  handler: boolean;
  preparation?: { title: string; path: string; line: number }[];
  roles?: { labels: string[]; path: string; line: number };
  entry?: { title: string; path: string; line: number; requestLine: number };
  tracking?: {
    title: string;
    path: string;
    line: number;
    referenceLine: number;
  };
};

export type DecisionExample = {
  journey?: DecisionJourney;
  id?: string;
  condition?: string;
  pickerTitle?: string;
  presentation?: "document-retake";
  note?: string;
  title: string;
  introduction: string;
  screen: string;
  object: string;
  action: string;
  cases: readonly {
    id: string;
    choice: string;
    visual: "retake" | "ready" | "stop" | "continue";
    outcome: string;
    explanation: string;
    source: { path: string; line: number; label: string };
  }[];
};

export function VisualDecision({
  example,
  open,
  onContinue,
}: {
  example: DecisionExample;
  onContinue?: () => void;
  open: (path: string, line: number) => void;
}) {
  const id = useId();
  const [choice, setChoice] = useState(example.cases[0]?.id);
  const [result, setResult] = useState<(typeof example.cases)[number]>();
  return (
    <section className="visual-decision" aria-labelledby={id}>
      <p className="fg-kicker">Interactive example</p>
      <h2 id={id}>{example.title}</h2>
      <p>{example.introduction}</p>
      <div className="visual-decision__layout">
        <form
          className="visual-decision__screen"
          onSubmit={(event) => {
            event.preventDefault();
            setResult(example.cases.find((option) => option.id === choice));
          }}
        >
          <header>{example.screen}</header>
          <fieldset>
            <legend>{example.object}</legend>
            {example.cases.map((option) => (
              <label key={option.id} className="visual-decision__choice">
                <input
                  name={id}
                  type="radio"
                  value={option.id}
                  checked={choice === option.id}
                  onChange={() => {
                    setChoice(option.id);
                    setResult(undefined);
                  }}
                />
                <span
                  className="visual-decision__symbol"
                  data-visual={option.visual}
                  aria-hidden="true"
                >
                  <span />
                </span>
                <span>{option.choice}</span>
              </label>
            ))}
          </fieldset>
          <button
            className="action fg-primary"
            type="submit"
            disabled={!choice}
          >
            {example.action}
          </button>
        </form>
        <div className="visual-decision__result" data-outcome={result?.visual}>
          <p className="fg-kicker">What the app does</p>
          <div role="status" aria-live="polite" aria-atomic="true">
            <h3>{result?.outcome ?? "What happens next?"}</h3>
            <p>
              {result?.explanation ??
                "Choose a starting point to see what the program does."}
            </p>
          </div>
          {result && (
            <button
              className="fg-text-action"
              type="button"
              onClick={() => open(result.source.path, result.source.line)}
            >
              {result.source.label}
            </button>
          )}
          {result?.id === "continue" && onContinue && (
            <button className="action" type="button" onClick={onContinue}>
              Follow the next step
            </button>
          )}
        </div>
      </div>
      {example.condition && (
        <details className="visual-decision__technical">
          <summary>Show the code condition</summary>
          <code>{example.condition}</code>
        </details>
      )}
      <p className="visual-decision__note">
        {example.note ??
          "A source-based simulation. No photos are uploaded or checked."}
      </p>
    </section>
  );
}

function PhotoPrediction({
  example,
  open,
  next,
  selectEvidence,
}: {
  selectEvidence?: SelectEvidence;
  example: DecisionExample;
  open: (path: string, line: number) => void;
  next: () => void;
}) {
  const id = useId();
  const [picked, pick] = useState(example.cases[0]?.id);
  const [guess, predict] = useState("");
  const [checked, check] = useState(false);
  const photo = example.cases.find((value) => value.id === picked);
  const result = checked ? photo : undefined;
  return (
    <section className="lesson-first__prediction" aria-label={example.title}>
      <div>
        <p className="visual-journey__eyebrow">
          The applicant’s screen · Synthetic example
        </p>
        <h2>Review the document photo</h2>
        <div className="lesson-first__photo" data-retake={picked === "error"}>
          <svg viewBox="0 0 136 84" aria-hidden="true">
            <rect width="136" height="84" fill="#cad8ce" />
            <g fill="#52675a">
              <circle cx="30" cy="31" r="7" />
              <path d="M20 50c0-13 20-13 20 0Z" />
              <path
                d="M55 22h54m-54 11h63m-63 11h45m-45 11h58m-94 12h98"
                stroke="#52675a"
                strokeWidth="3"
              />
            </g>
          </svg>
          <p>
            <strong>{photo?.choice}</strong>
            <br />
            Other required details and documents are present in this example.
          </p>
        </div>
        <div className="lesson-first__choices">
          {example.cases.map((item) => (
            <button
              key={item.id}
              className="action"
              type="button"
              aria-pressed={picked === item.id}
              onClick={() => {
                selectEvidence?.({ ...item.source, title: item.choice });
                pick(item.id);
                predict("");
                check(false);
              }}
            >
              {item.id === "error" ? "Retake flagged" : "Clear replacement"}
            </button>
          ))}
        </div>
      </div>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const initialComparison = example.cases.find(
            (item) => item.visual === "ready" || item.visual === "continue",
          );
          if (initialComparison)
            selectEvidence?.({
              ...initialComparison.source,
              title: initialComparison.choice,
            });
          check(true);
        }}
      >
        <p className="visual-journey__eyebrow">Your prediction</p>
        <fieldset>
          <legend>What happens when she submits?</legend>
          <label>
            <input
              name={id}
              required
              type="radio"
              value="error"
              checked={guess === "error"}
              onChange={() => {
                predict("error");
                check(false);
              }}
            />{" "}
            Submission stops for a retake
          </label>
          <label>
            <input
              name={id}
              required
              type="radio"
              value="continue"
              checked={guess === "continue"}
              onChange={() => {
                predict("continue");
                check(false);
              }}
            />{" "}
            This check lets submission continue
          </label>
        </fieldset>
        <button className="action fg-primary" type="submit">
          Check what happens
        </button>
        <div className="lesson-first__answer" role="status">
          {result && (
            <>
              <strong>
                {guess === picked ? "Correct." : "Not quite."}{" "}
                {result.id === "error"
                  ? "Retake required."
                  : "The photo check passes."}
              </strong>
              <p>{result.explanation}</p>
            </>
          )}
        </div>
        {result?.id === "continue" && (
          <button className="action" type="button" onClick={next}>
            Follow the next step
          </button>
        )}
      </form>
      <details className="lesson-first__evidence">
        <summary>See where this happens in the code</summary>
        {example.cases.map((item) => (
          <button
            key={item.id}
            className="fg-text-action"
            type="button"
            onClick={() => open(item.source.path, item.source.line)}
          >
            {item.source.label}
          </button>
        ))}
      </details>
      {checked && (
        <PhotoComparison
          selectEvidence={selectEvidence}
          example={example}
          open={open}
        />
      )}
    </section>
  );
}

function PhotoComparison({
  example,
  open,
  selectEvidence,
}: {
  selectEvidence?: SelectEvidence;
  example: DecisionExample;
  open: (path: string, line: number) => void;
}) {
  const [comparison, setComparison] = useState(50);
  const before = example.cases.find(
    (item) => item.visual === "retake" || item.visual === "stop",
  );
  const after = example.cases.find(
    (item) => item.visual === "ready" || item.visual === "continue",
  );
  if (!before || !after) return null;
  function compare(value: number) {
    setComparison(value);
    const sample = value < 50 ? before : after;
    if (sample) selectEvidence?.({ ...sample.source, title: sample.choice });
  }
  return (
    <section className="photo-comparison" aria-label="Compare outcomes">
      <div className="photo-comparison__panel">
        <header className="photo-comparison__heading">
          <p className="visual-journey__eyebrow">The side-by-side experiment</p>
          <span>Learning simulation</span>
          <h3>What changes when you replace the photo?</h3>
        </header>
        <div
          className="photo-comparison__scene"
          style={{ "--compare-position": comparison / 100 } as CSSProperties}
        >
          {[before, after].map((sample, index) => (
            <div
              className="photo-comparison__sample"
              data-emphasis={index === (comparison < 50 ? 0 : 1)}
              key={sample.id}
            >
              <strong>{index === 0 ? "Before" : "After"}</strong>
              <span>{index === 0 ? "Retake needed" : "Ready to review"}</span>
              <svg
                viewBox="0 0 200 165"
                aria-label={`Synthetic ${index === 0 ? "first" : "replacement"} document`}
                role="img"
              >
                <path
                  d="m27 20 144-9 7 144-156 7Z"
                  fill="#eadab8"
                  opacity=".65"
                />
                <path
                  d="M31 23 166 14l4 138-143 3q8-63 4-132Z"
                  fill="#fffaf0"
                  stroke="#31543b"
                  strokeWidth="3"
                />
                <text
                  x="100"
                  y="45"
                  textAnchor="middle"
                  fill="#31543b"
                  fontSize="18"
                >
                  SAMPLE
                </text>
                <path
                  d="m51 65 96-7m-97 18 89-5m-90 17 61-5m-62 18 98-5m-99 18 47-3m-48 16 35-2m33-12 32-3 1 14-33 2Z"
                  fill="none"
                  stroke="#75816b"
                  strokeWidth="3"
                />
              </svg>
              <p>{sample.choice}</p>
            </div>
          ))}
          <div className="photo-comparison__check" aria-hidden="true">
            <svg viewBox="0 0 48 40" aria-hidden="true">
              <path
                d="M3 11h9l4-6h15l4 6h10v25H3z"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.5"
              />
              <circle
                cx="24"
                cy="23"
                r="7"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.5"
              />
            </svg>
            <strong>Photo check</strong>
          </div>
          <div className="photo-comparison__divider" aria-hidden="true" />
          <label className="photo-comparison__control">
            <span className="sr-only">Compare the samples</span>
            <input
              type="range"
              min="0"
              max="100"
              value={comparison}
              aria-valuetext={
                comparison < 50
                  ? "Before: Retake needed"
                  : "After: Ready to review"
              }
              onChange={(event) => compare(Number(event.target.value))}
            />
          </label>
        </div>
        <p role="status">
          {comparison < 50
            ? "A flagged photo stops this step for a retake."
            : "Replacing the flagged sample clears this check."}
        </p>
        <details>
          <summary>Explore the check</summary>
          <p>
            The samples are synthetic. This check uploads no photo and submits
            no application. “Ready to review” applies to this photo check.
          </p>
          <button
            type="button"
            className="fg-source-link"
            onClick={() =>
              open(
                (comparison < 50 ? before : after).source.path,
                (comparison < 50 ? before : after).source.line,
              )
            }
          >
            Open the source for this outcome
          </button>
        </details>
      </div>
      <fieldset className="photo-comparison__buttons">
        <legend>Compare samples</legend>
        <button type="button" className="action" onClick={() => compare(0)}>
          Focus on before
        </button>
        <button type="button" className="action" onClick={() => compare(100)}>
          Focus on after
        </button>
      </fieldset>
    </section>
  );
}

function JourneyPlayer({
  examples,
  journey,
  open,
  lessonFirst = false,
  selectEvidence,
}: {
  selectEvidence?: SelectEvidence;
  examples: DecisionExample[];
  lessonFirst?: boolean;
  journey: DecisionJourney;
  open: (path: string, line: number) => void;
}) {
  const preparation = journey.preparation ?? [];
  const first = preparation.length ? -2 : journey.entry ? -1 : 0;
  const [position, setPosition] = useState(first);
  const [practiceOpen, setPracticeOpen] = useState(false);
  const [showDocuments, setShowDocuments] = useState(false);
  function move(next: number) {
    const target =
      next === -2
        ? preparation[0]
        : next === -1
          ? journey.entry
          : next === examples.length
            ? journey.end?.source
            : examples[next]?.cases[0]?.source;
    const title =
      next === -2
        ? preparation[0]?.title
        : next === -1
          ? journey.entry?.title
          : next === examples.length
            ? journey.end?.title
            : examples[next]?.title;
    selectEvidence?.(
      target && title
        ? { path: target.path, line: target.line, title }
        : undefined,
    );
    setPosition(next);
    setPracticeOpen(false);
    setShowDocuments(false);
  }
  const [showTracking, revealTracking] = useState(false);
  const step = examples[position];
  const entry = journey.entry;
  const tracking = journey.tracking;
  const trial = examples.findIndex(
    (item) => item.presentation === "document-retake",
  );
  const documents = preparation.filter((item) => /\bdoc/i.test(item.title));
  const canRevisitDocuments = trial >= 0 && documents.length > 0;
  function openDocuments() {
    move(first);
    setShowDocuments(true);
    selectEvidence?.({ ...documents[0], title: "Add documents" });
  }
  return (
    <section
      className={lessonFirst ? "visual-journey lesson-first" : "visual-journey"}
      aria-label={`${journey.title} journey`}
      data-trial={position === trial && trial >= 0 && practiceOpen}
      data-documents={showDocuments}
    >
      <header className="visual-journey__masthead">
        <div>
          <p className="visual-journey__eyebrow">Learning map</p>
          <h3>
            {journey.title}
            {lessonFirst && tracking ? ` → ${tracking.title}` : ""}
          </h3>
          <p>
            {entry
              ? "Follow the feature from the screen to what the code does next."
              : "Follow a real decision in the code, one step at a time."}
          </p>
        </div>
        <span className="visual-journey__count">
          <strong>{String(position - first + 1).padStart(2, "0")}</strong>
          <span>of {examples.length - first + 1}</span>
        </span>
      </header>
      <ol className="visual-journey__steps" aria-label="Journey steps">
        {preparation.length > 0 && (
          <li aria-current={position === -2 ? "step" : undefined}>
            <button type="button" onClick={() => move(-2)}>
              <strong>Prepare</strong>
              <span>Start and fill in the form</span>
            </button>
          </li>
        )}
        {entry && (
          <li aria-current={position === -1 ? "step" : undefined}>
            <button type="button" onClick={() => move(-1)}>
              <strong>Start on the screen</strong>
              <span>{entry.title}</span>
            </button>
          </li>
        )}
        {examples.map((item, index) => (
          <li
            key={item.id}
            aria-current={position === index ? "step" : undefined}
          >
            <button type="button" onClick={() => move(index)}>
              <strong>{index + 1}. Check</strong>
              <span>{item.title}</span>
            </button>
          </li>
        ))}
        <li aria-current={position === examples.length ? "step" : undefined}>
          <button type="button" onClick={() => move(examples.length)}>
            <strong>{examples.length + 1}. Result</strong>
            <span>What the code does next</span>
          </button>
        </li>
      </ol>
      <section
        className="visual-journey__map"
        aria-label="Illustrated learning path"
      >
        <svg
          viewBox="0 0 600 390"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <path
            d="M99 151 C170 150 191 188 244 166 Q277 151 300 151 C373 151 384 185 436 166 Q466 151 501 151"
            fill="none"
            stroke="#c9911c"
            strokeWidth="3"
          />
          <path
            d="m217 171 13-1-9-8m203 7 12-3-9-6"
            fill="none"
            stroke="#c9911c"
            strokeWidth="3"
            strokeLinecap="round"
          />
          {canRevisitDocuments && (
            <path
              d="M268 185c-85 23-80 105-6 106m-9-8 10 8-10 6m82-24c21-16 19-58-16-81m2 12-3-13 13 2"
              fill="none"
              stroke="#c9911c"
              strokeWidth="2.5"
            />
          )}
        </svg>
        <button
          type="button"
          aria-current={
            position === first && !showDocuments ? "step" : undefined
          }
          onClick={() => move(first)}
        >
          <JourneyIcon kind="screen" />
          <strong>{entry?.title ?? "Start with the source"}</strong>
        </button>
        <button
          type="button"
          aria-current={
            showDocuments ||
            (!canRevisitDocuments && position === Math.max(trial, 0))
              ? "step"
              : undefined
          }
          onClick={
            canRevisitDocuments ? openDocuments : () => move(Math.max(trial, 0))
          }
        >
          <JourneyIcon
            kind={
              canRevisitDocuments
                ? "documents"
                : trial >= 0
                  ? "camera"
                  : "check"
            }
          />
          <strong>
            {canRevisitDocuments
              ? "Add documents"
              : (examples[Math.max(trial, 0)]?.title ?? "Follow the check")}
          </strong>
        </button>
        <button
          type="button"
          aria-current={position === examples.length ? "step" : undefined}
          onClick={() => move(examples.length)}
        >
          <JourneyIcon kind="check" />
          <strong>{journey.end?.title ?? "Known boundary"}</strong>
        </button>
        {trial >= 0 && (
          <button
            type="button"
            className="visual-journey__branch"
            aria-current={position === trial ? "step" : undefined}
            onClick={() => move(trial)}
          >
            <JourneyIcon kind="camera" />
            Retake a photo
          </button>
        )}
        {canRevisitDocuments && (
          <button
            type="button"
            className="visual-journey__revisit"
            onClick={openDocuments}
          >
            Revisit document inputs <span>(learning navigation)</span>
          </button>
        )}
      </section>
      <p role="status">
        {showDocuments
          ? "Document inputs"
          : step
            ? `Check ${position + 1} of ${examples.length}`
            : position < 0
              ? "Start on the screen"
              : "End of this example"}
      </p>
      {showDocuments ? (
        <section className="visual-decision visual-journey__stage visual-journey__documents">
          <p className="fg-kicker">Lesson</p>
          <h2>Add documents</h2>
          <JourneyIcon kind="documents" />
          <p>
            The indexed browser test adds these documents before reviewing the
            form.
          </p>
          <button
            type="button"
            className="action fg-primary"
            onClick={() => {
              move(trial);
              setPracticeOpen(true);
            }}
          >
            Try this step <span aria-hidden="true">→</span>
          </button>
          <details className="visual-journey__document-source">
            <summary>Document inputs in the source</summary>
            <ul>
              {documents.map((item) => (
                <li key={item.line}>
                  <button
                    type="button"
                    className="fg-source-link"
                    onClick={() => open(item.path, item.line)}
                  >
                    {item.title}
                  </button>
                </li>
              ))}
            </ul>
          </details>
        </section>
      ) : position === -2 && preparation.length ? (
        <div className="visual-decision visual-journey__stage">
          <p className="fg-kicker">Before you submit</p>
          <h2>Start and fill in the form</h2>
          <p>
            This is the order exercised by the browser test. No real details or
            documents are entered here.
          </p>
          <ol className="visual-journey__prep">
            {preparation.map((item, index) => (
              <li key={item.line}>
                <span className="visual-journey__number" aria-hidden="true">
                  {index + 1}
                </span>
                <strong>{item.title}</strong>
                <button
                  className="fg-text-action"
                  type="button"
                  aria-label={`Open source: ${item.title}`}
                  onClick={() => open(item.path, item.line)}
                >
                  Source
                </button>
              </li>
            ))}
          </ol>
          <button
            className="action fg-primary"
            type="button"
            onClick={() => move(-1)}
          >
            Continue to review
          </button>
          {lessonFirst && trial >= 0 && (
            <button
              className="fg-text-action lesson-first__shortcut"
              type="button"
              onClick={() => {
                move(trial);
                setPracticeOpen(true);
              }}
            >
              Try the photo check with a complete form
            </button>
          )}
        </div>
      ) : position === -1 && entry ? (
        <div className="visual-decision">
          <p className="fg-kicker">Screen preview</p>
          <h2>{entry.title}</h2>
          <p>
            This control sends a request. Follow what the receiving code checks.
          </p>
          <div className="visual-decision__screen">
            <header>Start the request</header>
            <button
              className="action fg-primary"
              type="button"
              onClick={() => move(0)}
            >
              {entry.title}
            </button>
          </div>
          {journey.roles && (
            <p className="visual-feature-map__role">
              Declared roles: {journey.roles.labels.join(", ")}. Other checks
              may also apply.
            </p>
          )}
          <details className="visual-journey__evidence">
            <summary>See the source</summary>
            <div className="visual-journey__sources">
              {journey.roles && (
                <button
                  className="fg-text-action"
                  type="button"
                  onClick={() => {
                    if (journey.roles)
                      open(journey.roles.path, journey.roles.line);
                  }}
                >
                  Open the role rule
                </button>
              )}
              <button
                className="fg-text-action"
                type="button"
                onClick={() => open(entry.path, entry.line)}
              >
                Open screen code
              </button>
              <button
                className="fg-text-action"
                type="button"
                onClick={() => open(entry.path, entry.requestLine)}
              >
                Open request code
              </button>
            </div>
          </details>
        </div>
      ) : step &&
        lessonFirst &&
        step.presentation === "document-retake" &&
        practiceOpen ? (
        <PhotoPrediction
          selectEvidence={selectEvidence}
          key={step.id}
          example={step}
          open={open}
          next={() => move(position + 1)}
        />
      ) : step && lessonFirst && step.presentation === "document-retake" ? (
        <section className="visual-decision visual-journey__stage">
          <p className="fg-kicker">Selected step</p>
          <h2>{step.title}</h2>
          <p>See how a document flagged for retake affects this check.</p>
          <p>
            This example follows a condition found in the indexed source. It
            does not upload or inspect a photo.
          </p>
          <button
            type="button"
            className="action fg-primary"
            onClick={() => setPracticeOpen(true)}
          >
            Try this step
          </button>
          <details>
            <summary>View supporting source</summary>
            {step.cases.map((item) => (
              <button
                key={item.id}
                type="button"
                className="fg-source-link"
                onClick={() => open(item.source.path, item.source.line)}
              >
                {item.source.label}
              </button>
            ))}
          </details>
        </section>
      ) : step ? (
        <VisualDecision
          key={step.id}
          example={step}
          open={open}
          onContinue={() => move(position + 1)}
        />
      ) : (
        <div className="visual-decision">
          <h2>{journey.end?.title ?? "The source can take us this far"}</h2>
          <p>
            {journey.end?.text ??
              "The checked steps passed. This example does not establish what the rest of the feature does."}
          </p>
          {journey.end && (
            <button
              className="fg-text-action"
              type="button"
              onClick={() => {
                if (journey.end)
                  open(journey.end.source.path, journey.end.source.line);
              }}
            >
              Open this result in the code
            </button>
          )}
          {tracking && (
            <section
              className="visual-decision__tracking"
              aria-label="Follow the reference"
            >
              <h3>Find the same reference again</h3>
              <p>
                The browser test expects a confirmation reference and looks for
                that same value after opening <strong>{tracking.title}</strong>.
                This is a test expectation, not a live result.
              </p>
              <div className="visual-decision__screen visual-journey__receipt">
                <div>
                  <p className="fg-kicker">Confirmation</p>
                  <strong>Example reference</strong>
                </div>
                <button
                  className="action"
                  type="button"
                  onClick={() => revealTracking(true)}
                >
                  Open {tracking.title}
                </button>
                {showTracking && (
                  <div role="status" className="visual-journey__receipt-result">
                    <span>Found in {tracking.title}:</span>
                    <strong>Example reference</strong>
                  </div>
                )}
              </div>
              <div className="visual-journey__sources">
                <button
                  className="fg-text-action"
                  type="button"
                  onClick={() => open(tracking.path, tracking.referenceLine)}
                >
                  Open the reference assertion
                </button>
                <button
                  className="fg-text-action"
                  type="button"
                  onClick={() => open(tracking.path, tracking.line)}
                >
                  Open the tracking assertion
                </button>
              </div>
            </section>
          )}
        </div>
      )}
      {position > first && (
        <button
          className="fg-text-action"
          type="button"
          onClick={() => {
            move(first);
            revealTracking(false);
          }}
        >
          Start again
        </button>
      )}
    </section>
  );
}

function JourneyIcon({
  kind,
}: {
  kind: "screen" | "camera" | "check" | "documents";
}) {
  return (
    <svg viewBox="-22 -6 134 86" aria-hidden="true">
      <ellipse cx="45" cy="64" rx="61" ry="7" fill="#dab578" opacity=".34" />
      {kind !== "camera" &&
        [false, true].map((right) => (
          <g
            key={String(right)}
            transform={right ? "translate(90 0) scale(-1 1)" : undefined}
          >
            <path
              d="M30 66Q-3 61-14 46Q-5 43 5 52Q-1 37-10 33Q9 26 18 57Q8 36 16 22Q27 32 26 57Z"
              fill="#879952"
            />
            <path
              d="M30 65Q-7 46-20 61Q-8 61 2 65M17 64Q11 43 1 42Q-3 53 17 64M20 66Q13 50 20 40Q27 45 24 63"
              fill="#506c42"
            />
            <path
              d="M-15 60Q-4 57 12 63M2 38Q10 44 14 56"
              fill="none"
              stroke="#c4c782"
            />
            <g transform="translate(-6 54)">
              <path
                d="M0 0C-10 2-7-7-2-4Q1-13 4-4Q12-5 6 2Q9 9 1 6Q-6 10 0 0"
                fill="#efba42"
              />
              <circle cx="2" cy="1" r="1.7" fill="#9a6b20" />
            </g>
          </g>
        ))}
      {(kind === "documents" || kind === "camera") && (
        <path
          d="M61 6l5-10m4 14 9-8m-4 14 12-3"
          stroke="#d4941c"
          strokeWidth="2"
          strokeLinecap="round"
        />
      )}
      {kind === "screen" ? (
        <g
          stroke="#304331"
          strokeWidth="2"
          strokeLinejoin="round"
          transform="rotate(-5 44 42)"
        >
          <path d="M7 51 6 13Q6 9 11 9H69Q73 9 73 14V52Z" fill="#837f70" />
          <path d="M11 14h57v34H11Z" fill="#fff9ea" />
          <path d="M7 51h66l15 11-57 5L8 55Z" fill="#c5bdab" />
          <path d="M21 54h50l6 5-46 3Z" fill="#535649" stroke="none" />
          <path
            d="M20 22h38v6H20zm0 11h25v7H20zm30 0h9v7h-9z"
            fill="none"
            stroke="#a39880"
            strokeWidth="1.4"
          />
        </g>
      ) : kind === "documents" ? (
        <g stroke="#31543b" strokeWidth="2">
          <rect
            x="36"
            y="12"
            width="37"
            height="53"
            rx="3"
            transform="rotate(12 54 38)"
            fill="#e5cfa6"
          />
          <path d="m44 22 21 6m-23 0 20 7m-22 0 19 6" stroke="#ac9270" />
          <rect
            x="19"
            y="16"
            width="44"
            height="49"
            rx="3"
            transform="rotate(-6 42 42)"
            fill="#fff9e9"
          />
          <path
            d="m41 28 15-1m-14 8 15-1m-30 12 29-3m-28 9 23-2m-22 8 24-3"
            stroke="#9d8e75"
            strokeLinecap="round"
          />
          <circle cx="32" cy="31" r="4" fill="#78886e" stroke="none" />
          <path d="M26 39q5-8 12 0v3H26Z" fill="#78886e" stroke="none" />
          <path d="M37 20v-7q0-5 5-5t5 5v10q0 4-4 4t-4-4v-8" fill="none" />
          <path
            d="m58 8 2-6m4 9 5-5m1 9 7-3"
            stroke="#b9831b"
            strokeLinecap="round"
          />
        </g>
      ) : kind === "camera" ? (
        <>
          <path
            d="M14 25h13l5-8h22l5 8h16v34H14z"
            fill="#f7f1e5"
            stroke="#31543b"
            strokeWidth="3"
          />
          <path d="M16 35h57v21H16Z" fill="#b6b9a8" />
          <path
            d="M19 29h9M38 23h10M62 30h8"
            stroke="#455242"
            strokeWidth="3"
          />
          <circle
            cx="46"
            cy="43"
            r="16"
            fill="#d5ceb8"
            stroke="#304431"
            strokeWidth="2"
          />
          <circle cx="46" cy="43" r="12" fill="#25382e" />
          <circle cx="43" cy="40" r="7" fill="#52665c" />
          <path
            d="M40 42q0-5 5-5"
            stroke="#fff8e2"
            strokeWidth="2"
            fill="none"
          />
        </>
      ) : (
        <>
          <rect
            x="23"
            y="8"
            width="44"
            height="54"
            rx="3"
            fill="#f7f1e5"
            stroke="#31543b"
            strokeWidth="3"
          />
          <path
            d="M33 7h6a6 6 0 0 1 12 0h6v8H33Z"
            fill="#f3cd62"
            stroke="#31543b"
            strokeWidth="2"
          />
          <path
            d="m32 26 5 5 9-11m-14 22 5 5 9-11m6-10h8m-8 16h8"
            fill="none"
            stroke="#718b5f"
            strokeWidth="3"
          />
        </>
      )}
    </svg>
  );
}

type DeclaredFeature = {
  roles: string[];
  roleLine: number;
  path: string;
  line: number;
  method: string;
  route: string;
};

type ScreenRoute = {
  roles: string[];
  path: string;
  line: number;
  title: string;
  route: string;
};

function ProjectMap({
  screens,
  open,
}: {
  screens: ScreenRoute[];
  open: (path: string, line: number) => void;
}) {
  const [role, setRole] = useState("");
  const roles = [...new Set(screens.flatMap((screen) => screen.roles))].sort();
  const ungated = screens.some((screen) => !screen.roles.length);
  const filter = role || roles[0] || "ungated";
  const matches = screens.filter((screen) =>
    filter === "ungated" ? !screen.roles.length : screen.roles.includes(filter),
  );
  if (!screens.length) return null;
  return (
    <details className="lesson-first__map">
      <summary>Who uses this project and what can they open?</summary>
      <p>
        This map reads the roles written in the screen routes. It does not
        establish runtime access or what an API permits.
      </p>
      <label>
        Route group{" "}
        <select
          value={filter}
          onChange={(event) => setRole(event.target.value)}
        >
          {roles.map((name) => (
            <option key={name}>{name}</option>
          ))}
          {ungated && (
            <option value="ungated">No explicit role on the route</option>
          )}
        </select>
      </label>
      <ul>
        {matches.map((screen) => (
          <li key={`${screen.path}:${screen.line}`}>
            <button
              className="fg-text-action"
              type="button"
              onClick={() => open(screen.path, screen.line)}
            >
              <strong>{screen.title}</strong> <code>{screen.route}</code>
            </button>
            {screen.route.includes("*") && (
              <small> Section; nested screens not resolved here.</small>
            )}
          </li>
        ))}
      </ul>
      {filter === "ungated" && (
        <p>
          These routes have no explicit role gate in the declaration. The screen
          or its parent can still check for sign-in.
        </p>
      )}
    </details>
  );
}

type TerminalPreview = {
  description: string;
  line: number;
  path: string;
  commands: { name: string; line: number; args: string[] }[];
};

function RoleMap({
  features,
  open,
}: {
  features: DeclaredFeature[];
  open: (path: string, line: number) => void;
}) {
  const id = useId();
  const [selected, select] = useState("");
  const roles = [...new Set(features.flatMap((item) => item.roles))].sort();
  const role = roles.includes(selected) ? selected : roles[0];
  if (!role) return null;
  const matches = features.filter((item) => item.roles.includes(role));
  return (
    <details className="visual-role-map">
      <summary>Explore declared roles</summary>
      <p>
        These operations explicitly name a role in source. They are not a full
        permission audit.
      </p>
      <label htmlFor={id}>Role </label>
      <select
        id={id}
        value={role}
        onChange={(event) => select(event.target.value)}
      >
        {roles.map((name) => (
          <option key={name}>{name}</option>
        ))}
      </select>
      <ul>
        {matches.map((item) => (
          <li key={`${item.path}:${item.line}`}>
            <button
              className="fg-text-action"
              type="button"
              onClick={() => open(item.path, item.roleLine)}
            >
              <strong>{item.method}</strong> <code>{item.route}</code>
              <span className="sr-only"> · Show role rule</span>
            </button>
          </li>
        ))}
      </ul>
    </details>
  );
}

function TerminalWalkthrough({
  item,
  open,
}: {
  item: TerminalPreview;
  open: (path: string, line: number) => void;
}) {
  const [index, select] = useState(0);
  const command = item.commands[index];
  if (!command) return null;
  return (
    <section className="visual-terminal" aria-label="Terminal preview">
      <p className="fg-kicker">Command-line preview</p>
      <h3>{item.description || "Explore command arguments"}</h3>
      <p>Built from argument declarations. No commands run here.</p>
      {item.commands.length > 1 && (
        <div className="visual-terminal__choices">
          {item.commands.map((choice, position) => (
            <button
              key={choice.line}
              type="button"
              aria-pressed={index === position}
              onClick={() => select(position)}
            >
              {choice.name}
            </button>
          ))}
        </div>
      )}
      <div className="visual-terminal__console">
        <code>$ {command.name || "<program>"} --help</code>
        <p>
          {command.args.length
            ? command.args.join(" · ")
            : "No arguments listed in this preview."}
        </p>
      </div>
      <button
        className="fg-text-action"
        type="button"
        onClick={() => open(item.path, command.line)}
      >
        Show command definition
      </button>
    </section>
  );
}

function useCodeExamples(base: string, enabled: boolean) {
  return useQuery({
    queryKey: [base, "visual-decisions"],
    queryFn: () =>
      api<{
        examples: DecisionExample[];
        roles?: DeclaredFeature[];
        screens?: ScreenRoute[];
        terminals?: TerminalPreview[];
        helpers?: { name: string; path: string; line: number }[];
      }>(`${base}/visual-decisions`),
    enabled,
    staleTime: Infinity,
  });
}

export function FeaturedCodeLesson({
  base,
  open,
}: {
  base: string;
  open: (path: string, line: number) => void;
}) {
  const query = useCodeExamples(base, true);
  if (query.isPending)
    return <p role="status">Looking for a walkthrough in this snapshot…</p>;
  if (query.isError)
    return (
      <p role="alert">
        The walkthrough could not load. You can still explore the project’s
        features.
      </p>
    );
  const examples = query.data.examples;
  const journeys = examples.flatMap((example) =>
    example.id === example.journey?.id && example.journey
      ? [example.journey]
      : [],
  );
  const journey =
    journeys.find((item) => item.entry && item.tracking) ??
    journeys.find((item) => item.entry) ??
    journeys[0];
  const steps =
    journey?.steps.flatMap(
      (id) => examples.find((example) => example.id === id) ?? [],
    ) ?? [];
  if (journey && steps.length > 0 && steps.length === journey.steps.length) {
    return (
      <>
        <JourneyPlayer
          key={journey.id}
          journey={journey}
          examples={steps}
          open={open}
          lessonFirst
        />
        <ProjectMap screens={query.data.screens ?? []} open={open} />
      </>
    );
  }
  const tool = query.data.terminals?.[0];
  if (tool) return <TerminalWalkthrough item={tool} open={open} />;
  const helper = query.data.helpers?.[0];
  if (helper)
    return (
      <section className="visual-terminal" aria-label={helper.name}>
        <h2>{helper.name}</h2>
        <p>
          Try the final string operation. This does not run the entire function.
        </p>
        <NormalizeExperiment ascii />
        <button
          className="fg-text-action"
          type="button"
          onClick={() => open(helper.path, helper.line)}
        >
          Open the transformation
        </button>
      </section>
    );
  const example = examples[0];
  return (
    <>
      {example ? (
        <VisualDecision key={example.id} example={example} open={open} />
      ) : (
        <p>
          No supported walkthrough was found in this snapshot. Explore the
          project’s indexed features below.
        </p>
      )}
      <ProjectMap screens={query.data.screens ?? []} open={open} />
    </>
  );
}

export function ProjectVisualDecisions({
  base,
  open,
}: {
  base: string;
  open: (path: string, line: number) => void;
}) {
  const id = useId();
  const [enabled, setEnabled] = useState(false);
  const [selected, setSelected] = useState<string>();
  const results = useCodeExamples(base, enabled);
  const examples = results.data?.examples ?? [];
  const variants = examples.filter((item) => {
    const journey = item.journey;
    return (
      !journey ||
      item.id === journey.id ||
      !journey.steps.every((id) =>
        examples.some((candidate) => candidate.id === id),
      )
    );
  });
  const fromScreens = variants.filter((item) => item.journey?.entry);
  const example =
    variants.find((item) => item.id === selected) ??
    fromScreens.find((item) => item.journey?.tracking) ??
    fromScreens[0] ??
    variants[0];
  const journey = example?.journey;
  const ordered =
    journey?.steps.flatMap(
      (id) => examples.find((item) => item.id === id) ?? [],
    ) ?? [];
  return (
    <details
      className="fg-project-notes"
      onToggle={(event) => {
        if (event.currentTarget.open) setEnabled(true);
      }}
    >
      <summary>Try a decision from the code</summary>
      {enabled && results.isPending && (
        <p role="status">Reading the indexed code…</p>
      )}
      {results.error && <p role="alert">Couldn’t read the code examples.</p>}
      {results.isSuccess &&
        !example &&
        !results.data.terminals?.length &&
        !results.data.helpers?.length && (
          <p>No supported decision was found in this snapshot.</p>
        )}
      <ProjectMap screens={results.data?.screens ?? []} open={open} />
      {!!results.data?.roles?.length && (
        <RoleMap features={results.data.roles} open={open} />
      )}
      {!!results.data?.terminals?.length && (
        <details className="visual-role-map">
          <summary>Explore command-line tools</summary>
          {results.data.terminals.map((item) => (
            <TerminalWalkthrough key={item.path} item={item} open={open} />
          ))}
        </details>
      )}
      {!!results.data?.helpers?.length && (
        <details className="visual-role-map">
          <summary>Try a function’s input and output</summary>
          {results.data.helpers.map((item) => (
            <section
              className="visual-terminal"
              key={`${item.path}:${item.line}`}
              aria-label={item.name}
            >
              <h3>{item.name}</h3>
              <p>
                Explore just the final string operation, not the entire
                function.
              </p>
              <NormalizeExperiment ascii />
              <button
                className="fg-text-action"
                type="button"
                onClick={() => open(item.path, item.line)}
              >
                Open the transformation
              </button>
            </section>
          ))}
        </details>
      )}
      {example && (
        <>
          {fromScreens.length > 0 && (
            <section
              className="visual-feature-map"
              aria-label="Features you can try"
            >
              <h3>Features you can try</h3>
              <p>
                These paths have screen and request evidence. This is not a full
                feature inventory.
              </p>
              <ul>
                {fromScreens.map((item) => (
                  <li key={item.id}>
                    <button
                      className="action"
                      type="button"
                      aria-pressed={example.id === item.id}
                      onClick={() => setSelected(item.id)}
                    >
                      {item.journey?.title}
                      {item.journey?.tracking
                        ? ` · ${item.journey.tracking.title}`
                        : ""}
                    </button>
                    {item.journey?.roles && (
                      <p className="visual-feature-map__role">
                        Declared roles: {item.journey.roles.labels.join(", ")}
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          )}
          {variants.length > 1 && (
            <label htmlFor={id}>
              Choose a code check{" "}
              <select
                id={id}
                value={example.id}
                onChange={(event) => setSelected(event.target.value)}
              >
                {variants.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.pickerTitle ?? item.title} ·{" "}
                    {item.id?.split("/").at(-1)}
                  </option>
                ))}
              </select>
            </label>
          )}
          {journey && ordered.length === journey.steps.length ? (
            <JourneyPlayer
              key={journey.id}
              examples={ordered}
              journey={journey}
              open={open}
            />
          ) : (
            <VisualDecision key={example.id} example={example} open={open} />
          )}
        </>
      )}
    </details>
  );
}

export function LinkedScreenDecision({
  base,
  path,
  start,
  end,
  open,
  autoStart = false,
  selectEvidence,
}: {
  selectEvidence?: SelectEvidence;
  base: string;
  path: string;
  start: number;
  end: number;
  open: (path: string, line: number) => void;
  autoStart?: boolean;
}) {
  const [expanded, setExpanded] = useState(autoStart);
  const [selected, setSelected] = useState<string>();
  const query = useCodeExamples(base, expanded);
  const examples = query.data?.examples ?? [];
  const matches = examples.flatMap((example) => {
    const journey = example.journey;
    return journey &&
      example.id === journey.id &&
      journey.entry?.path === path &&
      journey.entry.line >= start &&
      journey.entry.line <= end
      ? [journey]
      : [];
  });
  const journey =
    matches.find((item) => item.id === selected) ??
    matches.find((item) => item.tracking) ??
    matches[0];
  const steps =
    journey?.steps.flatMap(
      (id) => examples.find((item) => item.id === id) ?? [],
    ) ?? [];
  return (
    <details
      open={expanded}
      onToggle={(event) => setExpanded(event.currentTarget.open)}
      className="fg-project-notes"
    >
      <summary>Try a linked decision</summary>
      {expanded && query.isPending && (
        <p role="status">Checking for a linked example…</p>
      )}
      {query.isError && <p role="alert">Couldn’t read the linked examples.</p>}
      {expanded && matches.length > 1 && (
        <label className="field">
          Which action do you want to try?
          <select
            value={journey?.id}
            onChange={(event) => {
              selectEvidence?.();
              setSelected(event.target.value);
            }}
          >
            {matches.map((item) => (
              <option value={item.id} key={item.id}>
                {item.entry?.title ?? item.title} (line{" "}
                {item.entry?.requestLine})
              </option>
            ))}
          </select>
        </label>
      )}
      {query.isSuccess &&
      journey &&
      steps.length > 0 &&
      steps.length === journey.steps.length ? (
        <JourneyPlayer
          selectEvidence={selectEvidence}
          key={journey.id}
          journey={journey}
          examples={steps}
          open={open}
          lessonFirst
        />
      ) : query.isSuccess ? (
        <p>
          No single decision walkthrough could be tied to this screen’s exact
          source range.
        </p>
      ) : null}
    </details>
  );
}

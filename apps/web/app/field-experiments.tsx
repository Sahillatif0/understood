"use client";

import { useEffect, useState } from "react";
import { GuideIcon, InkArrow } from "./field-guide";
import type { collectionFilter } from "./source-behavior";

const candidates = ["app.js", "app.ts", "app.tsx"];

export function MembershipExperiment() {
  const [available, setAvailable] = useState<string[]>(["app.ts"]);
  const [motion, setMotion] = useState<{
    path: string;
    kept: boolean;
    turn: number;
  }>();
  const retained = candidates.filter((path) => available.includes(path));
  return (
    <section className="fg-experiment" aria-labelledby="filter-heading">
      <h3 id="filter-heading">
        <GuideIcon name="Knowledge" /> General example: path membership
      </h3>
      <p className="text-sm">
        Check a path to add it to the example index. Only exact matches pass.
      </p>
      <div className="fg-filter-machine">
        {motion && (
          <div
            key={motion.turn}
            className="fg-filter-flight"
            data-kept={motion.kept}
            aria-hidden="true"
          >
            <code>{motion.path}</code>
          </div>
        )}
        <div className="fg-filter-stack">
          {candidates.map((path) => (
            <label key={path}>
              <input
                type="checkbox"
                checked={available.includes(path)}
                onChange={(event) => {
                  const kept = event.target.checked;
                  setAvailable(
                    kept
                      ? [...available, path]
                      : available.filter((item) => item !== path),
                  );
                  setMotion((previous) => ({
                    path,
                    kept,
                    turn: (previous?.turn ?? 0) + 1,
                  }));
                }}
              />
              <code>{path}</code>
            </label>
          ))}
        </div>
        <span className="fg-filter-arrow" aria-hidden="true">
          <InkArrow />
        </span>
        <div className="fg-filter-rule">
          <code>path in indexed_paths</code>
          <small>Keep exact matches</small>
        </div>
        <span className="fg-filter-arrow" aria-hidden="true">
          <InkArrow />
        </span>
        <div className="fg-filter-output" aria-live="polite">
          {retained.length ? (
            retained.map((path) => (
              <span key={path}>
                <code>{path}</code>
              </span>
            ))
          ) : (
            <span>No matching paths</span>
          )}
        </div>
      </div>
      <button
        type="button"
        className="fg-source-link"
        onClick={() => {
          setAvailable(["app.ts"]);
          setMotion(undefined);
        }}
      >
        Reset example
      </button>
    </section>
  );
}

export function IndexedFilterExercise({
  predicate,
}: {
  predicate: NonNullable<ReturnType<typeof collectionFilter>>;
}) {
  const [prediction, predict] = useState<boolean>();
  return (
    <section className="fg-experiment fg-prediction">
      <h3>
        <GuideIcon name="Knowledge" /> Try the indexed filter
      </h3>
      <p>Sample entries for the cited collection. Which entry would pass?</p>
      <code>
        {predicate.negated ? "not " : ""}entry["{predicate.field}"]
      </code>
      <div className="mt-2 flex flex-wrap gap-2">
        {[true, false].map((value) => (
          <button
            className="action"
            type="button"
            key={String(value)}
            aria-pressed={prediction === value}
            onClick={() => predict(value)}
          >
            {predicate.field} = {value ? "True" : "False"}
          </button>
        ))}
      </div>
      {prediction !== undefined && (
        <p className="fg-prediction-feedback" role="status">
          {prediction !== predicate.negated
            ? "This entry passes."
            : "This entry is filtered out."}{" "}
          The predicate keeps entries with a{" "}
          {predicate.negated ? "falsy" : "truthy"} {predicate.field} value.
        </p>
      )}
    </section>
  );
}

export function MembershipPrediction() {
  const [prediction, setPrediction] = useState<"both" | "ts">();
  return (
    <section className="fg-prediction">
      <h3>Predict the result</h3>
      <p>
        If only <code>app.js</code> and <code>app.ts</code> are indexed, which
        paths pass?
      </p>
      <button
        type="button"
        className="action"
        aria-pressed={prediction === "both"}
        onClick={() => setPrediction("both")}
      >
        Both paths
      </button>
      <button
        type="button"
        className="action"
        aria-pressed={prediction === "ts"}
        onClick={() => setPrediction("ts")}
      >
        Only app.ts
      </button>
      {prediction && (
        <p role="status">
          {prediction === "both"
            ? "Both paths are keys in the example index."
            : "The predicate checks membership, so both indexed paths pass."}
        </p>
      )}
    </section>
  );
}

export function QueueExperiment() {
  const [stage, setStage] = useState<"idle" | "queued" | "claimed">("idle");
  return (
    <section className="fg-optional-experiment">
      <h3>Job queue</h3>
      <p>Illustrative example. Submit a job, then let a worker poll for it.</p>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className="action"
          disabled={stage !== "idle"}
          onClick={() => setStage("queued")}
        >
          Queue a job
        </button>
        <button
          type="button"
          className="action"
          disabled={stage !== "queued"}
          onClick={() => setStage("claimed")}
        >
          Claim the job
        </button>
        <button
          type="button"
          className="action"
          onClick={() => setStage("idle")}
        >
          Reset queue
        </button>
      </div>
      <output aria-live="polite">
        {stage === "idle"
          ? "No waiting job"
          : stage === "queued"
            ? "Queued in job storage"
            : "Worker claimed the job"}
      </output>
    </section>
  );
}

function fallbackDigest(input: string): string {
  let h1 = 0xdeadbeef ^ input.length;
  let h2 = 0x41c6ce57 ^ input.length;
  for (let i = 0; i < input.length; i++) {
    const ch = input.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  h1 =
    Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^
    Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 =
    Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^
    Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return `${(h1 >>> 0).toString(16).padStart(8, "0")}${(h2 >>> 0).toString(16).padStart(8, "0")}`;
}

export function CacheExperiment() {
  const initial = "return 1";
  const [value, setValue] = useState(initial);
  const [hash, setHash] = useState("");
  const [entries, setEntries] = useState<string[]>([]);
  useEffect(() => {
    let active = true;
    if (typeof crypto !== "undefined" && crypto.subtle) {
      crypto.subtle
        .digest("SHA-256", new TextEncoder().encode(value))
        .then((buffer) => {
          if (active)
            setHash(
              Array.from(new Uint8Array(buffer), (byte) =>
                byte.toString(16).padStart(2, "0"),
              ).join(""),
            );
        })
        .catch(() => {
          if (active) setHash(fallbackDigest(value));
        });
    } else {
      setHash(fallbackDigest(value));
    }
    return () => {
      active = false;
    };
  }, [value]);
  return (
    <section className="fg-optional-experiment">
      <h3>Content-addressed cache</h3>
      <p>
        Illustrative example. Identical content reuses the same key. Edit the
        text to get a different key.
      </p>
      <label className="field">
        Example source{" "}
        <input
          value={value}
          maxLength={140}
          onChange={(event) => {
            setHash("");
            setValue(event.target.value);
          }}
        />
      </label>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className="action"
          disabled={!hash || entries.includes(hash)}
          onClick={() => setEntries([...entries, hash])}
        >
          Cache this content
        </button>
        <button
          type="button"
          className="action"
          onClick={() => {
            setValue(initial);
            setEntries([]);
          }}
        >
          Reset cache
        </button>
      </div>
      <output aria-live="polite">
        {hash
          ? `${entries.includes(hash) ? "Cache hit" : "Cache miss"} · SHA-256 ${hash.slice(0, 12)}`
          : "Hash pending"}
      </output>
    </section>
  );
}

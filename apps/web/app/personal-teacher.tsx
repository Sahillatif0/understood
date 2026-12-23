"use client";

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "./api";
import { SearchPanel } from "./search-panel";
import { type Depth, DepthSelect } from "./teaching";
import { Experiment } from "./teaching-experiment";
import {
  chooseExperience,
  type ExperienceId,
  experienceId,
  scenes,
} from "./teaching-strategies";

type Action = "example" | "analogy" | "check" | "question" | "why" | "failure";
export function PersonalTeacher({
  base,
  subject,
  initialDepth,
  source,
  open,
  contextLabel,
  explanation,
}: {
  base: string;
  subject: string;
  initialDepth: Depth;
  source?: { path: string; line: number };
  open?: (path: string, line: number) => void;
  contextLabel?: string;
  explanation?: string;
}) {
  const [depth, setDepth] = useState(initialDepth);
  const [mode, setMode] = useState<Action>();
  const [intent, setIntent] = useState("");
  const fallback = chooseExperience(subject, intent);
  const [override, setOverride] = useState<ExperienceId>();
  const id = override ?? fallback;
  const plan = useMutation({
    mutationFn: () =>
      api<{ data?: { experience: unknown }; status: string }>(
        `${base}/teaching-plan`,
        {
          method: "POST",
          body: JSON.stringify({
            subject: subject.slice(0, 160),
            intent,
            depth,
            path: source?.path,
            line: source?.line,
          }),
        },
      ),
    onSuccess: (result) => setOverride(experienceId(result.data?.experience)),
  });
  return (
    <details className="fg-teacher">
      <summary>Ask about this section</summary>
      <div>
        <p>
          Exploring <strong>{subject}</strong>
          {contextLabel ? ` · ${contextLabel}` : ""}
        </p>
        <p>
          {explanation ??
            "Use an example to build intuition, then check its limits against your source."}
        </p>
        <div className="fg-teaching-options">
          <button
            className="action fg-primary"
            type="button"
            onClick={() => setMode(depth === "simple" ? "analogy" : "example")}
          >
            {depth === "simple"
              ? "Start with an analogy"
              : "Try the recommended example"}
          </button>
          {source && open && (
            <button
              className="fg-source-link"
              type="button"
              onClick={() => open(source.path, source.line)}
            >
              Show the actual code
            </button>
          )}
        </div>
        <details className="fg-teaching-check">
          <summary>Other ways to learn</summary>
          <DepthSelect
            value={depth}
            change={setDepth}
            label="Teacher explanation depth"
          />
          <div className="fg-teaching-options">
            <button
              className="action"
              type="button"
              onClick={() => {
                setDepth("simple");
                setMode("analogy");
              }}
            >
              Explain more simply
            </button>
            <button
              className="action"
              type="button"
              onClick={() => {
                setDepth("technical");
                setMode("example");
              }}
            >
              Explain technically
            </button>
            <button
              className="action"
              type="button"
              onClick={() => setMode("analogy")}
            >
              Explain with an analogy
            </button>
            <button
              className="action"
              type="button"
              onClick={() => setMode("example")}
            >
              Show an experiment
            </button>
            <button
              className="action"
              type="button"
              onClick={() => setMode("check")}
            >
              Check my understanding
            </button>
            <button
              className="action"
              type="button"
              onClick={() => setMode("why")}
            >
              Why use this?
            </button>
            <button
              className="action"
              type="button"
              onClick={() => setMode("failure")}
            >
              What could fail?
            </button>
            <button
              className="action"
              type="button"
              onClick={() => setMode("question")}
            >
              Ask a follow-up
            </button>
          </div>
        </details>
        {mode === "question" ? (
          <SearchPanel
            base={base}
            open={open}
            suggested="How does this work here?"
            context={subject.slice(0, 160)}
            preferredDepth={depth}
          />
        ) : mode ? (
          <>
            <p className="text-sm">
              General teaching example. Use the indexed source to check how your
              project behaves.
            </p>
            <Experiment
              key={id}
              id={id}
              depth={depth}
              mode={mode}
              storageKey={`understood:practice:${base}:${subject}:${id}`}
            />
            <details className="fg-teaching-check">
              <summary>Choose a different example</summary>
              <label className="field">
                What would you like to explore?
                <input
                  maxLength={240}
                  value={intent}
                  onChange={(event) => {
                    setIntent(event.target.value);
                    setOverride(undefined);
                  }}
                />
              </label>
              <label className="field">
                Example
                <select
                  value={id}
                  aria-label="Example"
                  className="action"
                  onChange={(event) =>
                    setOverride(experienceId(event.target.value))
                  }
                >
                  {Object.entries(scenes).map(([key, scene]) => (
                    <option key={key} value={key}>
                      {scene.title}
                    </option>
                  ))}
                </select>
              </label>
              {source && (
                <button
                  className="action"
                  type="button"
                  disabled={plan.isPending}
                  onClick={() => plan.mutate()}
                >
                  Suggest from source
                </button>
              )}
              {plan.data && !plan.data.data && (
                <p role="status">
                  A source-based suggestion is unavailable. You can use the
                  examples below.
                </p>
              )}
              {plan.error && (
                <p role="status">
                  The suggestion could not be loaded. You can choose an example
                  directly.
                </p>
              )}
            </details>
          </>
        ) : null}
      </div>
    </details>
  );
}

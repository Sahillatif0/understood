"use client";

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "./api";
import { SearchPanel } from "./search-panel";
import {
  type Depth,
  DepthSelect,
  readTeaching,
  saveTeaching,
} from "./teaching";
import {
  chooseExperience,
  type ExperienceId,
  experienceId,
  sceneState,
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
      <summary>Ask the field guide</summary>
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
            className="action"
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
              Try an analogy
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
          />
        ) : mode ? (
          <>
            <p className="text-sm">
              General teaching example. Use the indexed source to check how your
              project behaves.
            </p>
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
            <Experiment
              key={id}
              id={id}
              depth={depth}
              mode={mode}
              storageKey={`understood:practice:${base}:${subject}:${id}`}
            />
          </>
        ) : null}
      </div>
    </details>
  );
}

function Experiment({
  id,
  depth,
  mode,
  storageKey,
}: {
  id: ExperienceId;
  depth: Depth;
  mode: Exclude<Action, "question">;
  storageKey: string;
}) {
  const [branch, setBranch] = useState<0 | 1>(0);
  const [step, setStep] = useState<0 | 1 | 2>(0);
  const [attempt, setAttempt] = useState<0 | 1>();
  const [lastAttempt, setLastAttempt] = useState(() =>
    readTeaching(storageKey),
  );
  const scene = scenes[id];
  function answer(choice: 0 | 1) {
    setAttempt(choice);
    const result = choice === branch ? "matched" : "practiced";
    saveTeaching(storageKey, result);
    setLastAttempt(result);
    setStep(2);
  }
  return (
    <section aria-label={scene.title}>
      <h3>{scene.title}</h3>
      <p>
        {mode === "analogy" || depth === "simple"
          ? scene.analogy
          : scene.technical}
      </p>
      {depth === "technical" && mode === "analogy" && <p>{scene.technical}</p>}
      {mode === "why" && (
        <p>
          {scene.outcome} Real project choices and their intent require
          supporting source.
        </p>
      )}
      {mode === "failure" && (
        <p>
          {scene.alternate} Try the second input to see where the paths diverge.
        </p>
      )}
      <div className="fg-teaching-options">
        {([0, 1] as const).map((choice) => (
          <button
            className="action"
            key={choice}
            type="button"
            aria-pressed={branch === choice}
            onClick={() => {
              setBranch(choice);
              setStep(0);
              setAttempt(undefined);
            }}
          >
            {scene.actions[choice]}
          </button>
        ))}
      </div>
      <div className="fg-teacher-track">
        {([0, 1, 2] as const).map((index) => (
          <span key={index} aria-current={index === step ? "step" : undefined}>
            {index > 0 && <span aria-hidden="true"> → </span>}
            {index > step
              ? index === 1
                ? "Middle step"
                : "Result"
              : sceneState(id, branch, index)}
          </span>
        ))}
      </div>
      {mode === "check" && (
        <>
          <p>{scene.question} Which path does the chosen input take?</p>
          <div className="fg-teaching-options">
            <button className="action" type="button" onClick={() => answer(0)}>
              Completes the illustrated path
            </button>
            <button className="action" type="button" onClick={() => answer(1)}>
              Takes the alternate path
            </button>
          </div>
        </>
      )}
      <p role="status">
        {step === 2 &&
          `${attempt === undefined ? "" : attempt === branch ? "Correct. " : "Look at the middle step again. "}${branch === 0 ? scene.outcome : scene.alternate}`}
      </p>
      <div className="fg-teaching-options">
        <button
          type="button"
          className="action"
          disabled={step === 2}
          onClick={() => setStep(step === 0 ? 1 : 2)}
        >
          Step through example
        </button>
        <button
          type="button"
          className="action"
          onClick={() => {
            setStep(0);
            setAttempt(undefined);
          }}
        >
          Replay example
        </button>
        <button
          type="button"
          className="action"
          onClick={() => {
            setBranch(0);
            setStep(0);
            setAttempt(undefined);
          }}
        >
          Reset example
        </button>
      </div>
      {lastAttempt && (
        <small>
          {lastAttempt === "matched"
            ? "You predicted this example’s outcome."
            : "You practiced this example."}{" "}
          Saved in this browser.
        </small>
      )}
    </section>
  );
}

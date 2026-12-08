"use client";

import { useState } from "react";
import { type Depth, readTeaching, saveTeaching } from "./teaching";
import { objectFor, SampleFlow } from "./teaching-scene";
import { type ExperienceId, sceneState, scenes } from "./teaching-strategies";

export function Experiment({
  id,
  depth,
  mode,
  storageKey,
}: {
  id: ExperienceId;
  depth: Depth;
  mode: "example" | "analogy" | "check" | "why" | "failure";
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
      <SampleFlow
        active={step}
        alternate={branch === 1}
        objects={[
          objectFor(scene.states[0]),
          objectFor(scene.states[1]),
          objectFor(scene.states[2]),
        ]}
        steps={[
          sceneState(id, branch, 0),
          sceneState(id, branch, 1),
          sceneState(id, branch, 2),
        ]}
      />
      {mode === "check" && (
        <>
          <p>What happens to the input you selected?</p>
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
          `${attempt === undefined ? "" : attempt === branch ? "Correct. " : "Look at the middle step again. "}${sceneState(id, branch, 1)}. ${branch === 0 ? scene.outcome : scene.alternate}`}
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

"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "./api";
import { LinkedScreenDecision } from "./visual-decision";

type Walkthrough = {
  path: string;
  line: number;
  end: number;
  fields: { label: string; line: number }[];
  actions: {
    label: string;
    line: number;
    handler_line: number;
    disabled_when: string;
    requests: { method: string; target: string; line: number }[];
  }[];
};

export function ScreenWalkthrough({
  base,
  path,
  line,
  open,
}: {
  base: string;
  path: string;
  line: number;
  open: (path: string, line: number) => void;
}) {
  const [step, setStep] = useState(0);
  const [choice, setChoice] = useState(0);
  const query = useQuery({
    queryKey: [base, "screen-walkthrough", path, line],
    queryFn: () =>
      api<{ walkthrough: Walkthrough | null }>(
        `${base}/intelligence/screen-walkthrough?${new URLSearchParams({ path, line: String(line) })}`,
      ),
    staleTime: Infinity,
  });
  if (query.isPending)
    return <p role="status">Following the screen into its code…</p>;
  if (query.isError)
    return <p role="alert">The screen walkthrough couldn’t load.</p>;
  const lesson = query.data.walkthrough;
  if (!lesson)
    return (
      <p>
        No screen walkthrough found in this snapshot. You can still open the
        route source.
      </p>
    );
  const action = lesson.actions[choice];
  const source = (at: number, label: string) => (
    <button
      type="button"
      className="fg-source-link"
      onClick={() => open(lesson.path, at)}
    >
      {label}
    </button>
  );
  return (
    <section className="screen-walkthrough" aria-label="Follow this screen">
      <div className="screen-walkthrough__intro">
        <p className="fg-section-marker">From the screen to the code</p>
        <h3>Follow this screen</h3>
        <p>
          No actions are run. These steps show what the indexed component
          declares.
        </p>
      </div>
      <ol className="screen-walkthrough__rail">
        {["Inputs", "Action", "Request"].map((title, index) => (
          <li key={title}>
            <button
              type="button"
              aria-current={index === step ? "step" : undefined}
              className="action"
              onClick={() => setStep(index)}
            >
              {index + 1}. {title}
            </button>
          </li>
        ))}
      </ol>
      <div className="screen-walkthrough__body">
        {step === 0 && (
          <>
            <h4>What you fill in</h4>
            {lesson.fields.length ? (
              <ul className="screen-walkthrough__fields">
                {lesson.fields.map((field) => (
                  <li key={field.label}>{source(field.line, field.label)}</li>
                ))}
              </ul>
            ) : (
              <p>No input bindings were established from this screen.</p>
            )}
            <button type="button" className="action" onClick={() => setStep(1)}>
              Follow an action
            </button>
          </>
        )}
        {step === 1 && (
          <>
            <h4>What the screen can trigger</h4>
            {lesson.actions.length > 0 ? (
              <>
                <label className="field">
                  Action declared in the code
                  <select
                    value={choice}
                    onChange={(event) => setChoice(Number(event.target.value))}
                  >
                    {lesson.actions.map((option, index) => (
                      <option key={option.handler_line} value={index}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </label>
                {action &&
                  source(action.handler_line, "Open the action’s code")}
                {action?.disabled_when && (
                  <details>
                    <summary>When this control is disabled</summary>
                    <code className="break-all">{action.disabled_when}</code>
                  </details>
                )}
                <button
                  type="button"
                  className="action"
                  onClick={() => setStep(2)}
                >
                  See the request
                </button>
              </>
            ) : (
              <p>No directly linked local action was found.</p>
            )}
          </>
        )}
        {step === 2 && (
          <>
            <h4>Which request the action declares</h4>
            {action?.requests.length ? (
              <ul className="screen-walkthrough__fields">
                {action.requests.map((request) => (
                  <li key={`${request.line}:${request.target}`}>
                    {source(
                      request.line,
                      `${request.method} ${request.target}`,
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <p>No supported outgoing request was found for this action.</p>
            )}
            <p>
              Seeing a request in the code does not prove it succeeded or
              changed stored data.
            </p>
          </>
        )}
      </div>
      <LinkedScreenDecision
        base={base}
        path={lesson.path}
        start={lesson.line}
        end={lesson.end}
        open={open}
      />
    </section>
  );
}

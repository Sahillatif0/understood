"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "./api";
import { LinkedScreenDecision } from "./visual-decision";

type RequestStep = {
  method: string;
  target: string;
  line: number;
  path?: string;
  condition?: { label: string; when_present: boolean; line: number } | null;
};

type Walkthrough = {
  path: string;
  line: number;
  end: number;
  error_display?: number | null;
  fields: { label: string; line: number }[];
  actions: {
    label: string;
    line: number;
    handler_line: number;
    disabled_when: string;
    requests: RequestStep[];
    outcomes?: { label: string; detail: string; path: string; line: number }[];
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
  const source = (at: number, label: string, filename = lesson.path) => (
    <button
      type="button"
      className="fg-source-link"
      onClick={() => open(filename, at)}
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
        {["Inputs", "Action", "Request & result"].map((title, index) => (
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
                      request.path,
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <p>No supported outgoing request was found for this action.</p>
            )}
            {action && (
              <RequestPrediction
                key={action.handler_line}
                requests={action.requests}
                showSource={(at) => open(lesson.path, at)}
              />
            )}
            {!!action?.outcomes?.length && (
              <>
                <h4>What the client does with the result</h4>
                <ul className="screen-walkthrough__fields">
                  {action.outcomes.map((item) => (
                    <li key={`${item.path}:${item.line}`}>
                      {source(item.line, item.label, item.path)}
                      {item.detail && (
                        <p>
                          <code>{item.detail}</code>
                        </p>
                      )}
                    </li>
                  ))}
                </ul>
              </>
            )}
            {lesson.error_display &&
              source(lesson.error_display, "See where the screen shows errors")}
            <p>
              This traces the client code. It does not verify that the server
              accepted or stored a change.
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

function RequestPrediction({
  requests,
  showSource,
}: {
  requests: RequestStep[];
  showSource: (line: number) => void;
}) {
  const [answer, setAnswer] = useState<boolean>();
  const [a, b] = requests;
  if (
    requests.length !== 2 ||
    !a?.condition ||
    !b?.condition ||
    a.condition.line !== b.condition.line ||
    a.condition.label !== b.condition.label ||
    a.condition.when_present === b.condition.when_present
  )
    return null;
  const correct = a.condition.when_present ? b : a;
  const question = a.condition;
  return (
    <section className="fg-project-notes" aria-label="Predict the request">
      <h4>Try a change</h4>
      <p>
        If there is no {question.label.toLowerCase()}, which request would the
        client choose?
      </p>
      <div className="fg-teaching-options">
        {[a, b].map((request) => (
          <button
            type="button"
            className="action"
            aria-pressed={answer === request.condition?.when_present}
            key={request.method + request.target}
            onClick={() => setAnswer(request.condition?.when_present)}
          >
            {request.method} {request.target}
          </button>
        ))}
      </div>
      {answer !== undefined && (
        <p role="status">
          {answer ? "Not this time." : "That’s right."} Without{" "}
          {question.label.toLowerCase()}, the code chooses {correct.method}{" "}
          {correct.target}.{" "}
          <button
            type="button"
            className="fg-source-link"
            onClick={() => showSource(question.line)}
          >
            See the choice in code
          </button>
        </p>
      )}
    </section>
  );
}

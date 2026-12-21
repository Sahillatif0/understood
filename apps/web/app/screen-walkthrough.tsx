"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { useDepth } from "./depth-context";
import { IndexedStepSource } from "./indexed-step-source";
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

export function useScreenWalkthrough(
  base: string,
  path: string,
  line: number,
  enabled = true,
) {
  return useQuery({
    queryKey: [base, "screen-walkthrough", path, line],
    queryFn: () =>
      api<{ walkthrough: Walkthrough | null }>(
        `${base}/intelligence/screen-walkthrough?${new URLSearchParams({ path, line: String(line) })}`,
      ),
    enabled,
    staleTime: Infinity,
  });
}

// Keep the preview and the full walkthrough on the same source-backed action.
export function previewActionIndex(lesson: Walkthrough) {
  const outcome = lesson.actions.findIndex((item) => item.outcomes?.length);
  if (outcome !== -1) return outcome;
  return Math.max(
    0,
    lesson.actions.findIndex((item) => item.requests?.length),
  );
}

export function ScreenWalkthrough({
  base,
  path,
  line,
  title,
  open,
}: {
  base: string;
  path: string;
  line: number;
  title?: string;
  open: (path: string, line: number) => void;
}) {
  const [step, selectStep] = useState(0);
  const [waypoint, setWaypoint] = useState<{
    title: string;
    path: string;
    line: number;
  }>();
  function setStep(value: number) {
    setWaypoint(undefined);
    selectStep(value);
  }
  const [selectedAction, setChoice] = useState<number>();
  const practice = useRef<HTMLDivElement>(null);
  const { depth: globalDepth } = useDepth();
  const [depth, setDepth] = useState<"Simple" | "Detailed" | "Technical">(
    globalDepth === "technical"
      ? "Technical"
      : globalDepth === "detailed"
        ? "Detailed"
        : "Simple",
  );
  useEffect(() => {
    setDepth(
      globalDepth === "technical"
        ? "Technical"
        : globalDepth === "detailed"
          ? "Detailed"
          : "Simple",
    );
  }, [globalDepth]);
  const query = useScreenWalkthrough(base, path, line);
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
  const choice = selectedAction ?? previewActionIndex(lesson);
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
    <section
      className="screen-walkthrough screen-walkthrough--journey"
      aria-label="Follow this screen"
    >
      <div className="screen-walkthrough__intro">
        <p className="fg-section-marker">From the screen to the code</p>
        <h3>Learn {title || "this feature"} by following the code</h3>
        <p>
          Start with what the screen asks for and the actions it offers, then
          follow an action into the code. This is based on the indexed
          component; it does not run the feature or establish everything the
          server does.
        </p>
      </div>
      <details
        className="screen-walkthrough__overview"
        aria-label="Feature overview"
      >
        <summary>Inputs and actions at a glance</summary>
        <p>
          <strong>Information:</strong>{" "}
          {lesson.fields.length
            ? lesson.fields.map((field, index) => (
                <span key={`${field.line}:${field.label}`}>
                  {index > 0 && ", "}
                  {source(field.line, field.label)}
                </span>
              ))
            : "No input fields were established from this screen."}
        </p>
        <p>
          <strong>Actions:</strong>{" "}
          {lesson.actions.length
            ? lesson.actions.map((item, index) => (
                <span key={`${item.handler_line}:${item.label}`}>
                  {index > 0 && ", "}
                  {source(item.handler_line, item.label)}
                </span>
              ))
            : "No directly linked action was established."}
        </p>
        <p>
          <strong>What happens next:</strong>{" "}
          {lesson.actions.some((item) => item.outcomes?.length)
            ? "The indexed client code describes a response to at least one action. Choose the action below to explore it."
            : "The indexed screen alone does not establish a complete outcome. Explore its actions and source below."}
        </p>
      </details>
      <fieldset className="journey-depth" aria-label="Explanation depth">
        {(["Simple", "Detailed", "Technical"] as const).map((level) => (
          <button
            key={level}
            type="button"
            aria-pressed={depth === level}
            onClick={() => setDepth(level)}
          >
            {level}
          </button>
        ))}
      </fieldset>
      <div
        className="journey-practice"
        ref={practice}
        hidden={depth === "Technical"}
      >
        <LinkedScreenDecision
          selectEvidence={setWaypoint}
          base={base}
          path={lesson.path}
          start={lesson.line}
          end={lesson.end}
          open={open}
          autoStart
        />
      </div>
      {waypoint && depth !== "Simple" && (
        <section className="waypoint-reading">
          <div>
            <p className="atlas-eyebrow">Selected waypoint</p>
            <h3>{waypoint.title}</h3>
            <p>
              Follow this step in its source. The screen controls below explore
              the rest of the feature.
            </p>
            {source(
              waypoint.line,
              waypoint.path + ":" + waypoint.line,
              waypoint.path,
            )}
          </div>
          {depth === "Technical" && (
            <IndexedStepSource
              base={base}
              path={waypoint.path}
              line={waypoint.line}
              open={open}
            />
          )}
        </section>
      )}
      <section className="journey-map" aria-label="Feature learning path">
        <svg
          className="journey-map__line"
          viewBox="0 0 600 180"
          aria-hidden="true"
          preserveAspectRatio="none"
        >
          <path
            d="M80 96 C150 30 220 160 300 96 S450 30 520 96"
            fill="none"
            stroke="var(--violet, #cb941d)"
            strokeWidth="3"
            strokeDasharray="5 4"
          />
        </svg>
        {[
          {
            label: "Information",
            detail: lesson.fields.length
              ? `${lesson.fields.length} identified inputs`
              : "Inputs not established",
            icon: "document",
          },
          {
            label: "Action",
            detail: action?.label ?? "Action not established",
            icon: "action",
          },
          {
            label: "What happens next",
            detail: action?.outcomes?.length
              ? "Client outcomes found"
              : "Outcome not established",
            icon: "result",
          },
        ].map((node, index) => (
          <button
            key={node.label}
            type="button"
            className="journey-node"
            aria-current={step === index ? "step" : undefined}
            onClick={() => setStep(index)}
          >
            <svg viewBox="0 0 80 70" aria-hidden="true">
              <rect
                x="10"
                y="8"
                width="60"
                height="50"
                rx="5"
                fill="var(--solid, #f8f2e6)"
                stroke="var(--explore-active, #31543b)"
                strokeWidth="2"
              />
              {node.icon === "document" ? (
                <path d="M22 23h36M22 32h28M22 41h32" />
              ) : node.icon === "action" ? (
                <path d="M22 33h34m-10-9 10 9-10 9" />
              ) : (
                <path d="m23 33 9 9 23-22" />
              )}
            </svg>
            <strong>{node.label}</strong>
            <span>{node.detail}</span>
          </button>
        ))}
      </section>
      {depth !== "Simple" && (
        <p className="text-sm text-muted">
          {depth === "Technical"
            ? "Select a step below to inspect the indexed source. The path is static analysis, not a runtime trace."
            : "Follow the inputs, action and client-side result. External behavior may remain unknown."}
        </p>
      )}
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
      <div className="screen-walkthrough__details">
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
              <button
                type="button"
                className="action"
                onClick={() => setStep(1)}
              >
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
                      onChange={(event) => {
                        setWaypoint(undefined);
                        setChoice(Number(event.target.value));
                      }}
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
              <h4>
                {depth === "Simple"
                  ? "What happens next"
                  : "Which request the action declares"}
              </h4>
              {depth === "Simple" ? (
                <p>
                  {action?.requests.length
                    ? "The selected action contacts another service or part of the app. What happens afterward requires further evidence."
                    : "The indexed source does not establish a connected request for this action."}
                </p>
              ) : action?.requests.length ? (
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
                source(
                  lesson.error_display,
                  "See where the screen shows errors",
                )}
              <button
                type="button"
                className="action fg-primary"
                onClick={() => {
                  setDepth("Simple");
                  requestAnimationFrame(() => {
                    const details = practice.current?.querySelector("details");
                    if (details) details.open = true;
                    practice.current?.scrollIntoView({
                      block: "start",
                      behavior: "instant",
                    });
                  });
                }}
              >
                Try this step
              </button>
              <p>
                This traces the client code. It does not verify that the server
                accepted or stored a change.
              </p>
            </>
          )}
        </div>
        {depth === "Technical" && !waypoint && (
          <IndexedStepSource
            base={base}
            path={
              step === 2
                ? (action?.requests[0]?.path ?? lesson.path)
                : lesson.path
            }
            line={
              step === 0
                ? (lesson.fields[0]?.line ?? lesson.line)
                : step === 1
                  ? (action?.handler_line ?? lesson.line)
                  : (action?.requests[0]?.line ??
                    action?.handler_line ??
                    lesson.line)
            }
            open={open}
          />
        )}
      </div>
      <footer className="journey-controls">
        <button
          type="button"
          className="action"
          disabled={step === 0}
          onClick={() => setStep(step - 1)}
        >
          Previous
        </button>
        <span>Step {step + 1} of 3</span>
        <button
          type="button"
          className="action"
          disabled={step === 2}
          onClick={() => setStep(step + 1)}
        >
          Next
        </button>
      </footer>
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

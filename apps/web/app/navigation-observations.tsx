"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "./api";
import { ScreenWalkthrough } from "./screen-walkthrough";
import { FunctionWalkthrough, SearchPanel } from "./search-panel";

type Observation = {
  id: string;
  label: string;
  kind?: "navigation" | "screen";
  component?: string;
  heading?: string | null;
  state_key?: string;
  renderer?: { path: string; line: number };
  implementation?: { path: string; line: number };
  fields?: { label: string; required: boolean; line: number }[];
  context_actions?: { event: string; line: number }[];
  route?: string;
  path: string;
  line: number;
  roles: string[];
  visibility?: "current-user" | "no-current-user" | null;
};

function displayName(item: Observation) {
  if (item.kind !== "screen" || item.heading) return item.label;
  const spaced = item.label.replace(/([a-z0-9])([A-Z])/g, "$1 $2");
  return spaced.replace(/\s+(?:Page|Screen|Route)$/, "") || spaced;
}
type TraceStep = { label: string; detail: string; path: string; line: number };
type HandoffTrace = {
  entry: string;
  task: string;
  steps: TraceStep[];
  predict_conversion?: boolean;
};
type Entry = {
  id: string;
  path: string;
  line: number;
  label: string;
  description?: string;
  handler_line?: number;
  inputs?: string[];
  exported?: boolean;
  traces?: HandoffTrace[];
  navigation?: Observation;
};
const surfaces = [
  ["screen", "Screens and links"],
  ["api", "API endpoints"],
  ["worker", "Background tasks"],
  ["command", "Commands"],
  ["function", "Callable functions"],
] as const;
type Surface = (typeof surfaces)[number][0];
type MapResponse = {
  entries: Record<Surface, Entry[]>;
  coverage_partial: boolean;
  opening_copy?: {
    text: string;
    path: string;
    line: number;
    origin?: "html_metadata";
  } | null;
};

export function CapabilityMap({
  base,
  open,
}: {
  base: string;
  open: (path: string, line: number) => void;
}) {
  const [surface, setSurface] = useState<Surface>();
  const [selected, setSelected] = useState<string>();
  const [showAll, setShowAll] = useState(false);
  const map = useQuery({
    queryKey: [base, "source-capability-map"],
    queryFn: () => api<MapResponse>(`${base}/intelligence/capability-map`),
    staleTime: Infinity,
  });
  if (map.isPending)
    return <p role="status">Finding ways into this project…</p>;
  if (!map.data)
    return (
      <p>The project map didn’t load. You can still search the source below.</p>
    );
  const { entries, coverage_partial, opening_copy } = map.data;
  const available = surfaces.filter(([kind]) => entries[kind].length > 0);
  const active = surface ?? available[0]?.[0];
  return (
    <section
      className="fg-project-notes space-y-3"
      aria-label="Project capability map"
    >
      <h2>What can you do with this project?</h2>
      {opening_copy && (
        <figure
          aria-label={
            opening_copy.origin === "html_metadata"
              ? "Description from the project’s HTML"
              : "Description from the opening screen"
          }
          className="space-y-1"
        >
          <blockquote className="max-w-prose">{opening_copy.text}</blockquote>
          <figcaption>
            <button
              type="button"
              className="fg-source-link"
              onClick={() => open(opening_copy.path, opening_copy.line)}
            >
              {opening_copy.origin === "html_metadata"
                ? "See the description in the source"
                : "See how the opening screen describes the project"}
            </button>
          </figcaption>
        </figure>
      )}
      {available.length === 0 ? (
        <p>
          No supported entry points were found in this snapshot. Try source
          search below. This doesn’t mean the project has no features.
        </p>
      ) : (
        <>
          <p>
            Pick a starting point found in the source. Undetected features and
            behavior may be missing.
          </p>
          {available.length > 1 && (
            <fieldset
              className="flex flex-wrap gap-2"
              aria-label="Ways to use the project"
            >
              {available.map(([kind, label]) => (
                <button
                  key={kind}
                  type="button"
                  className={active === kind ? "action" : "fg-source-link"}
                  aria-pressed={active === kind}
                  onClick={() => {
                    setSurface(kind);
                    setSelected(undefined);
                    setShowAll(false);
                  }}
                >
                  {label}
                </button>
              ))}
            </fieldset>
          )}
          {active === "screen" ? (
            <ScreenEntries
              base={base}
              open={open}
              items={entries.screen.flatMap((entry) =>
                entry.navigation ? [entry.navigation] : [],
              )}
            />
          ) : (
            active && (
              <>
                <p className="text-sm text-muted">
                  {active === "api"
                    ? "These are declarations. The deployed URL and access rules may differ."
                    : active === "worker"
                      ? "Task declarations don’t tell us when the tasks run or what queues deliver them."
                      : active === "command"
                        ? "These commands or options are declared by the parser. They haven’t been run."
                        : "These functions are documented or explicitly exported in source. Not all are public APIs."}
                </p>
                <ul className="space-y-2">
                  {(showAll
                    ? entries[active]
                    : entries[active].slice(0, 8)
                  ).map((entry) => (
                    <li key={entry.id}>
                      <button
                        type="button"
                        className="fg-source-link break-all text-left"
                        aria-expanded={selected === entry.id}
                        onClick={() =>
                          setSelected(
                            selected === entry.id ? undefined : entry.id,
                          )
                        }
                      >
                        {entry.label}
                      </button>
                      {selected === entry.id && (
                        <div className="pl-3 space-y-2">
                          {entry.description && (
                            <p>Source description: {entry.description}</p>
                          )}
                          {Boolean(entry.inputs?.length) && (
                            <p>Declared inputs: {entry.inputs?.join(", ")}.</p>
                          )}
                          <button
                            type="button"
                            className="action"
                            onClick={() => open(entry.path, entry.line)}
                          >
                            Open its source
                          </button>
                          {entry.traces?.map((trace) => (
                            <WorkerHandoff
                              key={`${trace.entry}:${trace.task}:${trace.steps[1]?.line}`}
                              trace={trace}
                              open={open}
                            />
                          ))}
                          {entry.handler_line && (
                            <FunctionWalkthrough
                              base={base}
                              item={{
                                path: entry.path,
                                start_line: entry.handler_line,
                              }}
                              open={open}
                            />
                          )}
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
                {entries[active].length > 8 && (
                  <button
                    type="button"
                    className="action"
                    onClick={() => setShowAll(!showAll)}
                  >
                    {showAll
                      ? "Show fewer entries"
                      : `Show all ${entries[active].length} entries`}
                  </button>
                )}
              </>
            )
          )}
        </>
      )}
      {coverage_partial && (
        <p className="text-sm text-muted">
          Some source files or entries were not included in this bounded scan.
        </p>
      )}
    </section>
  );
}

function ScreenEntries({
  base,
  items,
  open,
}: {
  base: string;
  items: Observation[];
  open: (path: string, line: number) => void;
}) {
  const [selected, setSelected] = useState<string>();
  const [showAll, setShowAll] = useState(false);
  const [role, setRole] = useState("");
  const roleLabels = [...new Set(items.flatMap((item) => item.roles))].sort();
  const filtered = (
    role ? items.filter((item) => item.roles.includes(role)) : [...items]
  ).sort(
    (a, b) =>
      Number(/(?:Redirect|NotFound|Fallback)$/.test(a.component ?? "")) -
      Number(/(?:Redirect|NotFound|Fallback)$/.test(b.component ?? "")),
  );
  const names = new Map<string, Observation>();
  for (const item of items) {
    if (item.kind === "navigation" && item.route && !names.has(item.route)) {
      names.set(item.route, item);
    }
  }
  const screenRoutes = new Set(
    filtered.filter((item) => item.kind === "screen").map((item) => item.route),
  );
  const entries = filtered.filter(
    (item) => !(item.kind === "navigation" && screenRoutes.has(item.route)),
  );
  entries.sort(
    (a, b) =>
      Number(names.has(b.route ?? "")) - Number(names.has(a.route ?? "")),
  );
  const visible = showAll
    ? entries
    : entries.filter((item, index) => index < 8 || item.id === selected);
  const chosen = items.find((item) => item.id === selected);
  return (
    <div className="space-y-3">
      <h2>Pick a screen to learn</h2>
      {["no-current-user", "current-user"].map((audience) => {
        const byLabel = new Map(
          items
            .filter((item) => item.visibility === audience)
            .map((item) => [item.label, item]),
        );
        const links = [...byLabel.values()].slice(0, 5);
        return links.length ? (
          <div key={audience}>
            <p>
              <strong>
                {audience === "current-user"
                  ? "With a current user"
                  : "Without a current user"}
              </strong>
            </p>
            <ul className="flex flex-wrap gap-x-4 gap-y-1">
              {links.map((link) => {
                const targets = items.filter(
                  (item) => item.kind === "screen" && item.route === link.route,
                );
                const target = targets.length === 1 ? targets[0] : link;
                return (
                  <li key={link.id}>
                    <button
                      type="button"
                      className="fg-source-link"
                      aria-label={`Start with ${link.label}`}
                      aria-expanded={
                        targets.length <= 1 ? selected === target.id : undefined
                      }
                      onClick={() => {
                        if (targets.length > 1) {
                          open(link.path, link.line);
                          return;
                        }
                        setRole("");
                        setSelected(
                          selected === target.id ? undefined : target.id,
                        );
                      }}
                    >
                      {link.label}
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        ) : null;
      })}
      <p>
        These names come from link labels, headings, or component names in the
        source. They may not appear in the app, and other screens and actions
        may be missing. Visibility and permissions have not been verified.
      </p>
      {roleLabels.length > 0 && (
        <label className="field">
          Filter by a role label in the source
          <select
            value={role}
            onChange={(event) => {
              setRole(event.target.value);
              setSelected(undefined);
              setShowAll(false);
            }}
          >
            <option value="">All named items</option>
            {roleLabels.map((label) => (
              <option key={label} value={label}>
                {label}
              </option>
            ))}
          </select>
          <span className="text-sm text-muted">
            Some items have no role label. These labels do not prove access
            permissions.
          </span>
        </label>
      )}
      <ul className="space-y-2">
        {visible.map((item) => (
          <li key={item.id}>
            <button
              type="button"
              className="fg-source-link text-left"
              aria-expanded={chosen?.id === item.id}
              onClick={() =>
                setSelected(chosen?.id === item.id ? undefined : item.id)
              }
            >
              {(item.kind === "screen" && names.get(item.route ?? "")?.label) ||
                displayName(item)}
            </button>
            {chosen?.id === item.id && (
              <div className="pl-3 space-y-2">
                {item.kind === "screen" && !item.state_key && (
                  <>
                    <p className="text-sm text-muted">
                      {names.has(item.route ?? "")
                        ? "This label links to the same path declared by the screen."
                        : "This screen name is formatted from a component name in the code."}
                    </p>
                    {names.has(item.route ?? "") && (
                      <button
                        className="fg-source-link"
                        type="button"
                        onClick={() => {
                          const label = names.get(item.route ?? "");
                          if (label) open(label.path, label.line);
                        }}
                      >
                        See where this appears in navigation
                      </button>
                    )}
                    <details>
                      <summary>Technical details</summary>
                      <p>
                        Component: {item.component}. Route pattern from nested
                        declarations: {item.route}. Runtime behavior is not
                        verified.
                      </p>
                    </details>
                  </>
                )}
                {item.roles.length > 0 && (
                  <p className="text-sm text-muted">
                    Role labels listed alongside this item:{" "}
                    {item.roles.join(", ")}. This does not establish access
                    rules.
                  </p>
                )}
                <button
                  type="button"
                  className="action"
                  onClick={() => open(item.path, item.line)}
                >
                  Open its source
                </button>
                {item.state_key && item.implementation && item.renderer && (
                  <StateScreen item={item} open={open} />
                )}
                {item.kind === "screen" && !item.state_key && (
                  <ScreenWalkthrough
                    base={base}
                    path={item.path}
                    line={item.line}
                    open={open}
                  />
                )}
                <SearchPanel
                  key={`${base}:${item.id}`}
                  base={base}
                  open={open}
                  oneClick
                  context={item.component}
                  suggested={
                    item.kind === "screen"
                      ? `Explain what the ${item.component} screen lets someone do, what information it needs and what happens next. Use only the indexed source and say what remains unknown.`
                      : `What does the navigation item ${JSON.stringify(item.label)} do? Explain its purpose, inputs and outcomes only where the indexed source establishes them.`
                  }
                />
              </div>
            )}
          </li>
        ))}
      </ul>
      {entries.length > 8 && (
        <button
          type="button"
          className="action"
          onClick={() => setShowAll(!showAll)}
        >
          {showAll ? "Show fewer names" : `Show all ${entries.length} names`}
        </button>
      )}
    </div>
  );
}

function StateScreen({
  item,
  open,
}: {
  item: Observation;
  open: (path: string, line: number) => void;
}) {
  const code = item.implementation;
  const renderer = item.renderer;
  if (!code || !renderer) return null;
  return (
    <section
      className="screen-walkthrough space-y-2"
      aria-label="Follow this state-selected screen"
    >
      <p>
        The app chooses this screen from its current state, rather than a URL
        path.
      </p>
      {Boolean(item.fields?.length) && (
        <>
          <h3>Inputs declared by the screen</h3>
          <ul>
            {item.fields?.map((field) => (
              <li key={field.label}>
                <button
                  type="button"
                  className="fg-source-link"
                  onClick={() => open(code.path, field.line)}
                >
                  {field.label}
                  {field.required ? " (required)" : ""}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      {Boolean(item.context_actions?.length) && (
        <>
          <h3>What it hands off</h3>
          <p>
            These events go to another part of the app. This doesn’t verify a
            request or its result.
          </p>
          <ul>
            {item.context_actions?.map((action) => (
              <li key={action.event}>
                <button
                  type="button"
                  className="fg-source-link"
                  onClick={() => open(code.path, action.line)}
                >
                  See the {action.event} event
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      <details>
        <summary>How the screen is selected</summary>
        <p>
          State key: <code>{item.state_key}</code>. Component:{" "}
          <code>{item.component}</code>.
        </p>
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            className="fg-source-link"
            onClick={() => open(renderer.path, renderer.line)}
          >
            Where the app displays it
          </button>
          <button
            type="button"
            className="fg-source-link"
            onClick={() => open(code.path, code.line)}
          >
            What the screen contains
          </button>
        </div>
      </details>
    </section>
  );
}

function WorkerHandoff({
  trace,
  open,
}: {
  trace: HandoffTrace;
  open: (path: string, line: number) => void;
}) {
  const [answer, setAnswer] = useState<"api" | "worker">();
  const [prediction, setPrediction] = useState<"queue" | "stop">();
  const canPractice =
    trace.steps.some((s) => s.label === "Immediate API response") &&
    trace.steps.some((s) => s.label === "Worker return");
  return (
    <section
      className="screen-walkthrough space-y-3"
      aria-label="Follow the background task"
    >
      <h3>Follow the background task</h3>
      <p>
        {trace.entry} hands work to <code>{trace.task}</code>. The API response
        and the worker’s return are separate steps.
      </p>
      <ol className="space-y-2 border-l border-line pl-3">
        {trace.steps.map((step) => (
          <li key={step.label}>
            <p>
              <strong>{step.label}</strong>: {step.detail}
            </p>
            <button
              type="button"
              className="fg-source-link"
              onClick={() => open(step.path, step.line)}
            >
              View source for {step.label.toLowerCase()}
            </button>
          </li>
        ))}
      </ol>
      {canPractice && (
        <details>
          <summary>Check your understanding</summary>
          <p>Where does the task ID appear in this example?</p>
          <div className="flex flex-wrap gap-2">
            <button
              className="action"
              type="button"
              onClick={() => setAnswer("api")}
            >
              API response
            </button>
            <button
              className="action"
              type="button"
              onClick={() => setAnswer("worker")}
            >
              Worker return
            </button>
          </div>
          <p aria-live="polite">
            {answer === "api"
              ? "Right. The API handler reads the task ID from the queued task handle."
              : answer === "worker"
                ? "Not this time. The worker has its own return, separate from the task ID."
                : ""}
          </p>
        </details>
      )}
      {trace.predict_conversion && (
        <details>
          <summary>Predict what changes</summary>
          <p>
            If <code>abc</code> reaches the number conversion, does this call
            queue the task?
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              className="action"
              type="button"
              onClick={() => setPrediction("queue")}
            >
              Queues the task
            </button>
            <button
              className="action"
              type="button"
              onClick={() => setPrediction("stop")}
            >
              Stops before queuing
            </button>
          </div>
          <p aria-live="polite">
            {prediction === "stop"
              ? "Right. Python has to convert the argument before calling the queue method."
              : prediction === "queue"
                ? "Not this time. The conversion fails before the queue method can run."
                : ""}
          </p>
        </details>
      )}
      <p className="text-sm text-muted">
        This follows source declarations. It does not verify delivery, retries,
        or how another client displays the result.
      </p>
    </section>
  );
}

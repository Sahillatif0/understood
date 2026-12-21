"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import flow from "./atlas-flow.module.css";
import { IndexedStepSource } from "./indexed-step-source";
import {
  previewActionIndex,
  ScreenWalkthrough,
  useScreenWalkthrough,
} from "./screen-walkthrough";
import { FunctionWalkthrough, SearchPanel } from "./search-panel";

type Observation = {
  id: string;
  label: string;
  kind?: "navigation" | "screen";
  origin?: "next_app";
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
export type MapResponse = {
  entries: Record<Surface, Entry[]>;
  coverage_partial: boolean;
  readme_path?: string | null;
  opening_copy?: {
    text: string;
    path: string;
    line: number;
    origin?: "html_metadata" | "readme";
  } | null;
};

export function useCapabilityMap(base: string) {
  return useQuery({
    queryKey: [base, "source-capability-map"],
    queryFn: () => api<MapResponse>(`${base}/intelligence/capability-map`),
    staleTime: Infinity,
  });
}

export function CapabilityMap({
  base,
  open,
  findSource,
}: {
  base: string;
  open: (path: string, line: number) => void;
  findSource?: () => void;
}) {
  const [surface, setSurface] = useState<Surface>();
  const map = useCapabilityMap(base);
  if (map.isPending)
    return <p role="status">Finding ways into this project…</p>;
  if (!map.data)
    return (
      <div className="atlas-start">
        <p>
          The project map didn’t load. You can still browse the indexed code.
        </p>
        {findSource && (
          <button type="button" className="action" onClick={findSource}>
            Search the source
          </button>
        )}
        <button
          type="button"
          className="fg-source-link"
          onClick={() => map.refetch()}
        >
          Retry project map
        </button>
      </div>
    );
  const { entries, coverage_partial, opening_copy, readme_path } = map.data;
  const available = surfaces.filter(([kind]) => entries[kind].length > 0);
  const active = surface ?? available[0]?.[0];
  return (
    <section
      className="fg-project-notes capability-map space-y-3"
      aria-label="Project capability map"
    >
      <h2 className="sr-only">What can you do with this project?</h2>
      {opening_copy ? (
        <figure
          aria-label={
            opening_copy.origin === "html_metadata"
              ? "Description from the project’s HTML"
              : opening_copy.origin === "readme"
                ? "Description from the project README"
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
                : opening_copy.origin === "readme"
                  ? "Read this in the project README"
                  : "See how the opening screen describes the project"}
            </button>
          </figcaption>
        </figure>
      ) : (
        <p className="atlas-purpose">
          Choose an entry point to see how the project works.
        </p>
      )}
      {available.length === 0 ? (
        <div className="atlas-start">
          <h3>Start with the project files</h3>
          <p>
            This snapshot has no entry points Understood can identify. Open the
            README or search for something you want to learn about.
          </p>
          {readme_path && (
            <button
              type="button"
              className="action fg-primary"
              onClick={() => open(readme_path, 1)}
            >
              Open README
            </button>
          )}
          {findSource && (
            <button type="button" className="action" onClick={findSource}>
              Search the source
            </button>
          )}
        </div>
      ) : (
        <>
          {available.length > 1 && (
            <fieldset
              className="atlas-surfaces"
              aria-label="Ways to use the project"
            >
              {available.map(([kind, label]) => (
                <button
                  key={kind}
                  type="button"
                  aria-pressed={active === kind}
                  onClick={() => {
                    setSurface(kind);
                  }}
                >
                  {label} <span aria-hidden="true">{entries[kind].length}</span>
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
                <GeneralEntries
                  key={active}
                  base={base}
                  kind={active}
                  items={entries[active]}
                  open={open}
                />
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

const entryGuides = {
  api: {
    name: "API route",
    introduction:
      "An API route accepts a request from another program. Pick a route to see where it is declared and follow its handler when available.",
  },
  worker: {
    name: "Background task",
    introduction:
      "A background task does work outside the main request. Pick a task to find its code and any calls Understood can trace to it.",
  },
  command: {
    name: "Command",
    introduction:
      "A command starts work from a terminal. Pick one to see the options it declares in the code.",
  },
  function: {
    name: "Function",
    introduction:
      "A function takes inputs and performs a focused job. Pick one to see how it is documented in the code. Not all are public APIs.",
  },
} satisfies Record<
  Exclude<Surface, "screen">,
  { name: string; introduction: string }
>;

function GeneralEntries({
  base,
  kind,
  items,
  open,
}: {
  base: string;
  kind: Exclude<Surface, "screen">;
  items: Entry[];
  open: (path: string, line: number) => void;
}) {
  const [selected, setSelected] = useState<string>();
  const [started, setStarted] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const [filter, setFilter] = useState("");
  const lesson = useRef<HTMLElement>(null);
  const startButton = useRef<HTMLButtonElement>(null);
  const q = filter.trim().toLowerCase();
  const filtered = q
    ? items.filter(
        (item) =>
          item.label.toLowerCase().includes(q) ||
          item.path.toLowerCase().includes(q) ||
          (item.description ?? "").toLowerCase().includes(q),
      )
    : items;
  const chosen = filtered.find((item) => item.id === selected) ?? filtered[0];
  const guide = entryGuides[kind];
  useEffect(() => {
    if (started) lesson.current?.focus();
  }, [started]);
  if (!items.length) return null;
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="atlas-entry-intro">{guide.introduction}</p>
        {!started && items.length > 6 && (
          <input
            type="search"
            value={filter}
            onChange={(event) => {
              setFilter(event.target.value);
              setSelected(undefined);
            }}
            placeholder={`Filter ${items.length} ${guide.name.toLowerCase()}s…`}
            aria-label={`Filter ${guide.name.toLowerCase()}s`}
            className="rounded border border-line bg-bg px-2.5 py-1 text-xs"
          />
        )}
      </div>
      {!chosen ? (
        <p className="text-sm text-muted">No matching entries.</p>
      ) : (
        <>
          <div className="atlas-feature-layout" data-started={started}>
            <ul className="atlas-feature-list">
              {(showAll ? filtered : filtered.slice(0, 8)).map((item) => {
                const badge = entryBadge(kind, item);
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      className="atlas-feature-choice flex items-center justify-between gap-2"
                      aria-pressed={chosen.id === item.id}
                      onClick={() => {
                        setSelected(item.id);
                        setStarted(false);
                      }}
                    >
                      <span className="truncate">
                        {kind === "api"
                          ? item.label.replace(
                              /^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)(\s*\/\s*(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS))*\s+/,
                              "",
                            )
                          : item.label}
                      </span>
                      <span
                        className="shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase"
                        style={{
                          background: badge.bg,
                          color: badge.fg,
                        }}
                      >
                        {badge.text}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
            <aside
              className="atlas-feature-preview"
              aria-label="Selected feature preview"
            >
              <p className="atlas-eyebrow">{guide.name}</p>
              <h3>{chosen.label}</h3>
              <EntryIllustration
                kind={kind}
                item={chosen}
                handler={Boolean(chosen.handler_line)}
              />
              {chosen.description ? (
                <p>{chosen.description}</p>
              ) : chosen.handler_line && chosen.handler_line !== chosen.line ? (
                <p>
                  Declared in {chosen.path}:{chosen.line}.
                </p>
              ) : null}
              <button
                type="button"
                className="action fg-primary"
                ref={startButton}
                onClick={() => setStarted(true)}
              >
                {chosen.handler_line || chosen.traces?.length
                  ? "Start walkthrough"
                  : "Explore declaration"}
              </button>{" "}
              <button
                type="button"
                className="fg-source-link"
                onClick={() => open(chosen.path, chosen.line)}
              >
                View source
              </button>
            </aside>
          </div>
          {!started && filtered.length > 8 && (
            <button
              type="button"
              className="action"
              onClick={() => setShowAll(!showAll)}
            >
              {showAll
                ? "Show fewer entries"
                : `Show all ${filtered.length} entries`}
            </button>
          )}
          {started && (
            <section
              className="atlas-general-lesson"
              key={chosen.id}
              ref={lesson}
              tabIndex={-1}
              aria-label={`${guide.name} lesson`}
            >
              <button
                type="button"
                className="fg-source-link"
                onClick={() => {
                  setStarted(false);
                  requestAnimationFrame(() => startButton.current?.focus());
                }}
              >
                ← Back to feature atlas
              </button>
              <h3>{chosen.label}</h3>
              {chosen.description && <p>{chosen.description}</p>}
              {!!chosen.inputs?.length && (
                <p>Declared inputs: {chosen.inputs.join(", ")}.</p>
              )}
              <IndexedStepSource
                base={base}
                path={chosen.path}
                line={chosen.line}
                open={open}
              />
              {chosen.traces?.map((trace) => (
                <WorkerHandoff
                  key={`${trace.entry}:${trace.task}:${trace.steps[1]?.line}`}
                  trace={trace}
                  open={open}
                />
              ))}
              {chosen.handler_line && (
                <FunctionWalkthrough
                  base={base}
                  item={{ path: chosen.path, start_line: chosen.handler_line }}
                  open={open}
                />
              )}
            </section>
          )}
        </>
      )}
    </>
  );
}

function entryBadge(
  kind: Exclude<Surface, "screen">,
  item: Entry,
): { text: string; bg: string; fg: string } {
  if (kind === "api") {
    const verb = item.label.split(/\s+/)[0]?.toUpperCase() ?? "API";
    if (verb === "POST") return { text: "POST", bg: "#f4e3c1", fg: "#7b4b08" };
    if (verb === "PUT" || verb === "PATCH")
      return { text: verb, bg: "#d9ece8", fg: "#16544b" };
    if (verb === "DELETE") return { text: "DEL", bg: "#f4d7d4", fg: "#842621" };
    return { text: verb, bg: "#dce8da", fg: "#1f4a2c" };
  }
  if (kind === "worker") {
    return { text: "TASK", bg: "#e5dff0", fg: "#432c6b" };
  }
  if (kind === "command") {
    return { text: "CLI", bg: "#e3e2dc", fg: "#2d302c" };
  }
  const ext = item.path.split(".").pop()?.toUpperCase() ?? "FN";
  return item.exported
    ? { text: `${ext} API`, bg: "#dce8da", fg: "#1f4a2c" }
    : { text: ext, bg: "#ece6d8", fg: "#574c3a" };
}

function apiGlyph(
  label: string,
  path: string,
): { d: string; accent: string; role: string } {
  const hay = `${label} ${path}`.toLowerCase();
  const verb = label.split(/\s+/)[0]?.toUpperCase() ?? "GET";
  if (/auth|login|token|session|role|admin|key|password/.test(hay)) {
    return {
      d: "M120 74v-10a20 20 0 0 1 40 0v10M106 74h68v46h-68zM140 92v12",
      accent: "#7b4b08",
      role: "Auth & Access",
    };
  }
  if (/search|query|find|filter|lookup/.test(hay)) {
    return {
      d: "M132 64a22 22 0 1 0 0 44a22 22 0 1 0 0-44zm17 39 18 18",
      accent: "#1f4a2c",
      role: "Search & Query",
    };
  }
  if (/health|ready|status|ping|metric/.test(hay)) {
    return {
      d: "M96 92h22l10-22 14 40 10-18h28",
      accent: "#16544b",
      role: "Health & Status",
    };
  }
  if (/upload|file|photo|image|doc|media|import/.test(hay)) {
    return {
      d: "M110 112h60v-22M140 102V64m-14 14 14-14 14 14",
      accent: "#2d5573",
      role: "Files & Ingestion",
    };
  }
  if (verb === "DELETE") {
    return {
      d: "M114 70h52m-42 0v48h32V70m-22-10h12v10",
      accent: "#842621",
      role: "Delete Resource",
    };
  }
  if (verb === "POST") {
    return {
      d: "M110 64h60v52h-60zM140 78v24m-12-12h24",
      accent: "#7b4b08",
      role: "Create / Trigger",
    };
  }
  if (verb === "PUT" || verb === "PATCH") {
    return {
      d: "M114 112l8-24 28-28 16 16-28 28-24 8z",
      accent: "#16544b",
      role: "Update State",
    };
  }
  return {
    d: "M104 66h72v18h-72zm0 26h72v24h-72zm12-17h18m-18 28h40",
    accent: "#1f4a2c",
    role: "Read Resource",
  };
}

function EntryIllustration({
  kind,
  item,
  handler,
}: {
  kind: Exclude<Surface, "screen">;
  item: Entry;
  handler: boolean;
}) {
  const badge = entryBadge(kind, item);
  const routePath =
    kind === "api"
      ? item.label.replace(
          /^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)(\s*\/\s*(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS))*\s+/,
          "",
        )
      : item.label;
  const params =
    kind === "api"
      ? [...routePath.matchAll(/\{([^}]+)\}|:([A-Za-z_]\w*)|<([^>]+)>/g)].map(
          (m) => m[1] || m[2] || m[3],
        )
      : (item.inputs ?? []).slice(0, 3);
  const glyph =
    kind === "api"
      ? apiGlyph(item.label, item.path)
      : kind === "worker"
        ? {
            d: "M96 64h88v18H96zm0 26h88v18H96zm0 26h56v14H96z",
            accent: "#432c6b",
            role: "Async Worker",
          }
        : kind === "command"
          ? {
              d: "M96 62h88v56H96zm14 18 12 10-12 10m18 0h24",
              accent: "#2d302c",
              role: "CLI Command",
            }
          : {
              d: "M122 66l-16 24 16 24m36-48 16 24-16 24m-12-46-12 44",
              accent: "#1f4a2c",
              role: item.exported ? "Public Function" : "Module Function",
            };

  return (
    <figure className="atlas-entry-art">
      <div>
        <svg viewBox="86 36 108 100" width="64" height="60" aria-hidden="true">
          <path
            d={glyph.d}
            fill="none"
            stroke={glyph.accent}
            strokeWidth="4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
        <strong>{glyph.role}</strong>
        <span style={{ background: badge.bg, color: badge.fg }}>
          {badge.text}
        </span>
      </div>
      <svg viewBox="0 0 38 24" width="38" height="24" aria-hidden="true">
        <path
          d="M2 12h33m-9-9 9 9-9 9"
          fill="none"
          stroke="#966419"
          strokeWidth="2.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <figcaption>
        <strong>
          {handler ? "Handler implementation" : "Source declaration"}
        </strong>
        <code>
          {item.path}:{item.handler_line ?? item.line}
        </code>
        {params.length > 0 ? (
          <span>
            {kind === "api" ? "Route parameters" : "Inputs"}:{" "}
            {params.join(", ")}
          </span>
        ) : handler ? (
          <span>AST walkthrough ready</span>
        ) : null}
      </figcaption>
    </figure>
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
  const [audience, setAudience] = useState<
    "" | "current-user" | "no-current-user"
  >("");
  const [search, setSearch] = useState("");
  const [started, setStarted] = useState(false);
  const walkthrough = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (started) {
      walkthrough.current?.focus({ preventScroll: true });
      walkthrough.current?.scrollIntoView({
        block: "start",
        behavior: "instant",
      });
    }
  }, [started]);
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
  const audienceRoutes = new Set(
    items
      .filter((item) => item.visibility === audience && item.route)
      .map((item) => item.route),
  );
  const entries = filtered
    .filter(
      (item) => !(item.kind === "navigation" && screenRoutes.has(item.route)),
    )
    .filter(
      (item) => !audience || (item.route && audienceRoutes.has(item.route)),
    )
    .filter((item) => {
      const query = search.trim().toLocaleLowerCase();
      return (
        !query ||
        [
          displayName(item),
          item.label,
          names.get(item.route ?? "")?.label,
          item.route,
        ].some((value) => value?.toLocaleLowerCase().includes(query))
      );
    });
  entries.sort(
    (a, b) =>
      Number(names.has(b.route ?? "")) - Number(names.has(a.route ?? "")),
  );
  const visible = showAll
    ? entries
    : entries.filter((item, index) => index < 8 || item.id === selected);
  const chosen = entries.find((item) => item.id === selected) ?? entries[0];
  return (
    <div className="space-y-3">
      <h2 className="sr-only">Pick a screen to learn</h2>
      <div className="atlas-toolbar">
        {items.some((item) => item.visibility) && (
          <fieldset
            className="atlas-role-filter"
            aria-label="Navigation observed by sign-in state"
          >
            {(
              [
                ["", "All"],
                ["no-current-user", "Signed out"],
                ["current-user", "Signed in"],
              ] as const
            ).map(([value, label]) => (
              <button
                type="button"
                key={label}
                aria-pressed={audience === value}
                onClick={() => {
                  setAudience(value);
                  setSelected(undefined);
                  setStarted(false);
                  setShowAll(false);
                }}
              >
                {label}
              </button>
            ))}
            <span className="sr-only">
              Filters navigation labels observed in source; they do not
              establish permissions.
            </span>
          </fieldset>
        )}
        <details className="atlas-disclosure">
          <summary>About these results</summary>
          <p>
            These names come from link labels, headings, or component names in
            the source. Other screens and actions may be missing. Visibility and
            permissions have not been verified. The sign-in filters show links
            associated with that state in the indexed navigation.
          </p>
        </details>
        <details className="atlas-search">
          <summary>Find a screen or feature</summary>
          <label className="field">
            <span className="sr-only">Find a screen or feature</span>
            <input
              type="search"
              value={search}
              placeholder="Search names or routes"
              onChange={(event) => {
                setSearch(event.target.value);
                setSelected(undefined);
                setStarted(false);
                setShowAll(false);
              }}
            />
          </label>
        </details>
      </div>
      {(search.trim() || audience || role) && entries.length === 0 && (
        <p role="status">
          No matching screens were found in the indexed entries. Other features
          may still exist.
        </p>
      )}
      {roleLabels.length > 0 && (
        <fieldset
          className="atlas-role-filter"
          aria-label="Filter by role labels found in source"
        >
          {["", ...roleLabels].map((label) => (
            <button
              key={label || "all"}
              type="button"
              aria-pressed={role === label}
              onClick={() => {
                setRole(label);
                setSelected(undefined);
                setStarted(false);
                setShowAll(false);
              }}
            >
              {label || "All"}
            </button>
          ))}
          <span className="sr-only">
            Some items have no role label. These labels do not prove access
            permissions.
          </span>
        </fieldset>
      )}
      <div className="atlas-feature-layout" data-started={started}>
        <ul className="atlas-feature-list space-y-2">
          {visible.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className="atlas-feature-choice text-left"
                aria-pressed={chosen?.id === item.id}
                onClick={() => {
                  setSelected(item.id);
                  setStarted(false);
                }}
              >
                {(item.kind === "screen" &&
                  names.get(item.route ?? "")?.label) ||
                  displayName(item)}
              </button>
              {started && chosen?.id === item.id && (
                <div ref={walkthrough} tabIndex={-1} className="pl-3 space-y-2">
                  <button
                    type="button"
                    className="fg-source-link"
                    onClick={() => setStarted(false)}
                  >
                    ← Back to feature atlas
                  </button>
                  {item.kind === "screen" && !item.state_key && (
                    <>
                      <p className="text-sm text-muted">
                        {item.origin === "next_app"
                          ? "Next.js places this screen at the route shown here based on its file path."
                          : names.has(item.route ?? "")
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
                      title={
                        names.get(item.route ?? "")?.label || displayName(item)
                      }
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
        <aside
          className="atlas-feature-preview"
          aria-label="Selected feature preview"
        >
          {chosen ? (
            <>
              <p className="atlas-eyebrow">From the indexed code</p>
              <h3 aria-live="polite">
                {names.get(chosen.route ?? "")?.label || displayName(chosen)}
              </h3>
              <AtlasFlow
                base={base}
                item={chosen}
                open={open}
                start={() => setStarted(true)}
              />
            </>
          ) : (
            <p>Choose a screen to see its learning path.</p>
          )}
        </aside>
      </div>
      {!started && entries.length > 8 && (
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

function AtlasFlow({
  base,
  item,
  open,
  start,
}: {
  base: string;
  item: Observation;
  open: (path: string, line: number) => void;
  start: () => void;
}) {
  const isScreen = item.kind === "screen";
  const inspect = isScreen && !item.state_key;
  const query = useScreenWalkthrough(base, item.path, item.line, inspect);
  const lesson = inspect ? query.data?.walkthrough : null;
  const action = lesson?.actions[previewActionIndex(lesson)];
  const screen = lesson ?? item.implementation ?? item;
  const fields = lesson?.fields ?? item.fields ?? [];
  const handoff =
    item.state_key && item.implementation
      ? item.context_actions?.[0]
      : undefined;
  const previous = useRef(item.id);
  const chapter = useRef<HTMLOListElement>(null);
  const loading = inspect && query.isPending;
  useEffect(() => {
    if (loading || previous.current === item.id) return;
    previous.current = item.id;
    const rail = chapter.current;
    if (
      !rail?.animate ||
      !window.matchMedia("(prefers-reduced-motion: no-preference)").matches
    )
      return;
    const motion = rail.animate(
      [
        { opacity: 0.64, transform: "translateY(5px)" },
        { opacity: 1, transform: "translateY(0)" },
      ],
      { duration: 190, easing: "ease-out" },
    );
    return () => motion.cancel();
  }, [item.id, loading]);

  const link = (path: string, line: number, label?: string) =>
    path && Number.isSafeInteger(line) && line > 0 ? (
      <button
        type="button"
        className={flow.source}
        onClick={() => open(path, line)}
      >
        {label && <span>{label} </span>}
        <code>
          {path}:{line}
        </code>
      </button>
    ) : null;

  return (
    <>
      <ol
        ref={chapter}
        className={flow.rail}
        aria-label="Flow in the indexed code"
      >
        <li>
          <strong>{isScreen ? "Screen" : "Navigation link"}</strong>
          {item.route && <code>{item.route}</code>}
          {!!fields.length && (
            <span>
              Inputs:{" "}
              {fields
                .slice(0, 3)
                .map((field) => field.label)
                .join(", ")}
              {fields.length > 3 ? ` + ${fields.length - 3} more` : ""}
            </span>
          )}
          {link(screen.path, screen.line)}
        </li>
        {action && lesson ? (
          <>
            <li>
              <strong>Action</strong>
              <span>{action.label}</span>
              {link(lesson.path, action.line, "Control")}
              {action.handler_line !== action.line &&
                link(lesson.path, action.handler_line, "Handler")}
            </li>
            {!!action.requests?.length && (
              <li>
                <strong>
                  Possible request{action.requests.length === 1 ? "" : "s"}
                </strong>
                {action.requests.map((request) => (
                  <div
                    key={`${request.line}:${request.method}:${request.target}`}
                  >
                    {request.condition && (
                      <span>
                        With {request.condition.label}{" "}
                        {request.condition.when_present ? "present" : "absent"}:{" "}
                      </span>
                    )}
                    <code>
                      {request.method} {request.target}
                    </code>
                    {link(request.path ?? lesson.path, request.line)}
                  </div>
                ))}
              </li>
            )}
            <li>
              <strong>Client behavior</strong>
              {action.outcomes?.length ? (
                action.outcomes.map((outcome) => (
                  <div key={`${outcome.path}:${outcome.line}:${outcome.label}`}>
                    {outcome.label}
                    {outcome.detail && (
                      <>
                        {" "}
                        · <code>{outcome.detail}</code>
                      </>
                    )}
                    {link(outcome.path, outcome.line)}
                  </div>
                ))
              ) : (
                <span>No client result could be traced from this action.</span>
              )}
            </li>
          </>
        ) : handoff && item.implementation ? (
          <li>
            <strong>Event</strong>
            <code>{handoff.event}</code>
            {link(item.implementation.path, handoff.line)}
            <span>The event is visible in the code, but its result isn’t.</span>
          </li>
        ) : null}
      </ol>
      <div className={flow.note} role="status">
        {loading ? (
          "Reading the indexed screen…"
        ) : inspect && query.isError ? (
          <>
            The flow couldn’t load.{" "}
            <button
              type="button"
              className="fg-source-link"
              onClick={() => query.refetch()}
            >
              Retry flow
            </button>
          </>
        ) : !isScreen ? (
          "This link doesn’t establish what happens at its destination."
        ) : action ? (
          "Traced in source, not run. Server behavior isn’t verified."
        ) : !handoff ? (
          "No action could be linked to this screen in the indexed code."
        ) : null}
      </div>
      <button type="button" className="action fg-primary" onClick={start}>
        Start walkthrough
      </button>{" "}
      <button
        type="button"
        className="fg-source-link"
        onClick={() => open(screen.path, screen.line)}
      >
        View source
      </button>
    </>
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

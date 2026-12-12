"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { IndexedStepSource } from "./indexed-step-source";
import { ScreenWalkthrough } from "./screen-walkthrough";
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
type MapResponse = {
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
  const map = useQuery({
    queryKey: [base, "source-capability-map"],
    queryFn: () => api<MapResponse>(`${base}/intelligence/capability-map`),
    staleTime: Infinity,
  });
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
      className="fg-project-notes space-y-3"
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
              <p>
                {chosen.description ||
                  `Declared in ${chosen.path}:${chosen.line}. Start the walkthrough to inspect inputs, branches, and outputs.`}
              </p>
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
  const fileName = item.path.split("/").at(-1) ?? item.path;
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
    <svg className="atlas-entry-art" viewBox="0 0 600 184" aria-hidden="true">
      <rect x="24" y="14" width="232" height="142" rx="16" fill="#eee5cd" />
      <rect x="344" y="14" width="232" height="142" rx="16" fill="#e8ecd9" />
      <rect
        x="42"
        y="26"
        width="68"
        height="22"
        rx="6"
        fill={badge.bg}
        stroke={badge.fg}
        strokeWidth="1.5"
      />
      <text
        x="76"
        y="41"
        textAnchor="middle"
        fill={badge.fg}
        fontSize="11"
        fontWeight="700"
        fontFamily="monospace"
      >
        {badge.text}
      </text>
      <text x="122" y="41" fill="#4f4a42" fontSize="11" fontWeight="600">
        {glyph.role}
      </text>
      <path
        d={glyph.d}
        fill="none"
        stroke={glyph.accent}
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <text
        x="140"
        y="142"
        textAnchor="middle"
        fill="#294a32"
        fontSize="11"
        fontFamily="monospace"
      >
        {routePath.length > 26 ? `${routePath.slice(0, 25)}…` : routePath}
      </text>
      <path
        d="M268 85h64m-12-9 12 9-12 9"
        fill="none"
        stroke="#ad791b"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <rect
        x="366"
        y="34"
        width="188"
        height="102"
        rx="10"
        fill="#fff9e9"
        stroke="#31543b"
        strokeWidth="2.2"
      />
      <text
        x="460"
        y="62"
        textAnchor="middle"
        fill="#142e20"
        fontSize="12"
        fontWeight="700"
        fontFamily="monospace"
      >
        {fileName.length > 22 ? `${fileName.slice(0, 21)}…` : fileName}
      </text>
      <text
        x="460"
        y="84"
        textAnchor="middle"
        fill="#6d675f"
        fontSize="11"
        fontFamily="monospace"
      >
        Line {item.handler_line ?? item.line}
      </text>
      <text x="460" y="112" textAnchor="middle" fill="#31543b" fontSize="10">
        {(() => {
          const text =
            params.length > 0
              ? `Params: ${params.slice(0, 2).join(", ")}`
              : handler
                ? "AST walkthrough ready"
                : "Source declaration";
          return text.length > 26 ? `${text.slice(0, 25)}…` : text;
        })()}
      </text>
      <text x="140" y="177" textAnchor="middle">
        {glyph.role}
      </text>
      <text x="460" y="177" textAnchor="middle">
        {handler ? "Handler implementation" : "Source declaration"}
      </text>
    </svg>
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
              <p className="atlas-eyebrow">Selected from the project</p>
              <h3>
                {names.get(chosen.route ?? "")?.label || displayName(chosen)}
              </h3>
              <AtlasIllustration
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

function AtlasIllustration({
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
  const query = useQuery({
    queryKey: [base, "screen-walkthrough", item.path, item.line],
    queryFn: () =>
      api<{
        walkthrough: {
          path: string;
          line: number;
          fields: { label: string }[];
          actions: {
            label: string;
            outcomes?: { label: string; detail?: string }[];
          }[];
        } | null;
      }>(
        `${base}/intelligence/screen-walkthrough?${new URLSearchParams({ path: item.path, line: String(item.line) })}`,
      ),
    enabled: item.kind === "screen" && !item.state_key,
    staleTime: Infinity,
  });
  const walkthrough = query.data?.walkthrough;
  const publishAction = walkthrough?.actions.find((action) =>
    /\bpublish\b/i.test(action.label),
  );
  const displayAction = publishAction ?? walkthrough?.actions[0];
  const articleRedirect = publishAction?.outcomes?.some((outcome) =>
    outcome.detail?.startsWith("/article/"),
  );
  return (
    <>
      {articleRedirect && publishAction ? (
        <PublishingIllustration action={publishAction.label} />
      ) : (
        <svg
          className="atlas-illustration"
          viewBox="0 -38 800 278"
          role="img"
          aria-label="An illustrated screen and its indexed implementation"
        >
          <g className="atlas-annotation">
            <circle cx="40" cy="-16" r="15" />
            <text x="40" y="-11" textAnchor="middle">
              1
            </text>
            <text x="65" y="-11">
              Information
            </text>
            <circle cx="355" cy="-16" r="15" />
            <text x="355" y="-11" textAnchor="middle">
              2
            </text>
            <text x="380" y="-11">
              Action
            </text>
            {!!displayAction?.outcomes?.length && (
              <>
                <circle cx="620" cy="-16" r="15" />
                <text x="620" y="-11" textAnchor="middle">
                  3
                </text>
                <text x="645" y="-11">
                  Client result
                </text>
              </>
            )}
          </g>
          <path
            d="M45 47Q37 47 37 58v115q0 10 10 10h175q10 0 10-10V58q0-11-10-11Z"
            fill="#fffaf0"
            stroke="#294a32"
            strokeWidth="3"
          />
          <path
            d="M38 74h193M54 60h5m9 0h5m9 0h5"
            fill="none"
            stroke="#6b7e62"
            strokeWidth="2"
            strokeLinecap="round"
          />
          <path
            d="M49 203c9-34 26-44 35-47-1 16-6 31-18 47m7 0c15-27 33-29 44-27-9 15-20 24-36 27m410 0c-8-32-23-41-32-45 1 16 7 32 18 45m-5 0c-14-25-30-29-40-26 8 14 18 23 32 26"
            fill="#dce6cd"
            stroke="#73885f"
            strokeWidth="2"
          />
          {walkthrough?.fields.slice(0, 2).map((field, index) => (
            <g key={field.label}>
              <rect
                x="58"
                y={88 + index * 32}
                width="150"
                height="23"
                rx="3"
                fill="#f8f3e9"
                stroke="#b4bca7"
              />
              <text
                x="65"
                y={104 + index * 32}
                className="atlas-illustration__detail"
              >
                {field.label.length > 20
                  ? `${field.label.slice(0, 19)}…`
                  : field.label}
              </text>
            </g>
          ))}
          <path
            d="M245 112h85m-12-9 12 9-12 9"
            fill="none"
            stroke="#bd861c"
            strokeWidth="3"
            strokeLinecap="round"
          />
          {publishAction ? (
            <g>
              <path
                d="M405 95c12-14 25-18 25-33a22 22 0 1 1 42 0c0 15 13 19 25 33l-3 13h-86z"
                fill="#bd925d"
                stroke="#294a32"
                strokeWidth="3"
              />
              <path
                d="M385 111h130l12 39H373z"
                fill="#e3ca98"
                stroke="#294a32"
                strokeWidth="3"
              />
              <path
                d="M373 150h154v12H373z"
                fill="#69825b"
                stroke="#294a32"
                strokeWidth="3"
              />
              <path d="M398 120h104" stroke="#b18248" strokeWidth="2" />
            </g>
          ) : (
            <g>
              <path
                d="M355 55h180v120H355z"
                fill="#e8ecd9"
                stroke="#294a32"
                strokeWidth="3"
              />
              <circle
                cx="445"
                cy="94"
                r="20"
                fill="#f8f3e9"
                stroke="#294a32"
                strokeWidth="2"
              />
              <path
                d="M435 94h20m-7-7 7 7-7 7"
                fill="none"
                stroke="#294a32"
                strokeWidth="2"
              />
            </g>
          )}
          {displayAction && (
            <text
              x="445"
              y="143"
              textAnchor="middle"
              className="atlas-illustration__detail"
            >
              {displayAction.label.length > 20
                ? `${displayAction.label.slice(0, 19)}…`
                : displayAction.label}
            </text>
          )}
          {!!displayAction?.outcomes?.length && (
            <g>
              <path
                d="M545 112h55m-10-8 10 8-10 8"
                fill="none"
                stroke="#bd861c"
                strokeWidth="3"
              />
              <rect
                x="620"
                y="45"
                width="145"
                height="135"
                rx="6"
                fill="#fffaf0"
                stroke="#294a32"
                strokeWidth="3"
              />
              <path
                d="M620 68h145M638 93h108m-108 17h94m-94 17h101m-101 17h72"
                fill="none"
                stroke="#92a184"
                strokeWidth="2"
              />
              <text x="692" y="215" textAnchor="middle">
                Client outcome
              </text>
            </g>
          )}
          <text x="135" y="215" textAnchor="middle">
            Indexed screen
          </text>
          <text x="445" y="215" textAnchor="middle">
            {walkthrough?.actions.length
              ? "Action in the code"
              : "Implementation"}
          </text>
        </svg>
      )}
      {query.isFetching ? (
        <p role="status">Reading the indexed screen…</p>
      ) : articleRedirect ? null : walkthrough ? (
        <p>
          {walkthrough.fields.length
            ? `Information includes ${walkthrough.fields
                .slice(0, 3)
                .map((field) => field.label)
                .join(", ")}. `
            : "No inputs were established. "}
          {walkthrough.actions.length
            ? `Available actions include ${walkthrough.actions
                .slice(0, 2)
                .map((action) => action.label)
                .join(" and ")}.`
            : "No linked action was established."}
        </p>
      ) : (
        <p>
          Follow the indexed source to see what this screen does. A complete
          behavior may not be available.
        </p>
      )}
      <button type="button" className="action fg-primary" onClick={start}>
        Start walkthrough
      </button>{" "}
      <button
        type="button"
        className="fg-source-link"
        disabled={query.isFetching}
        onClick={() =>
          open(
            walkthrough?.path ?? item.implementation?.path ?? item.path,
            walkthrough?.line ?? item.implementation?.line ?? item.line,
          )
        }
      >
        View source
      </button>
    </>
  );
}

function PublishingIllustration({ action }: { action: string }) {
  return (
    <figure
      className="atlas-publishing"
      aria-label="Draft, publish action, and the client redirect"
    >
      <div className="atlas-publishing__caption">
        <span>1</span> Write a draft in the editor.
      </div>
      <div className="atlas-publishing__caption">
        <span>3</span> The response points to the article.
      </div>
      <svg viewBox="0 -18 800 350" aria-hidden="true">
        <path
          d="M99-13Q67 0 79 42l-12-11m12 11 8-16M717-12q20 22-2 51l-3-14m3 14 15-6M393 327q32-25 15-79l-9 16m9-16 18 8"
          fill="none"
          stroke="#ae761c"
          strokeWidth="2.5"
          strokeLinecap="round"
        />

        <g stroke="#334637" strokeWidth="2.4" strokeLinejoin="round">
          <path d="M31 74 220 55l23 219-191 18Z" fill="#e9ddc2" stroke="none" />
          <path d="M20 61 216 39l23 217-32 25-164 16Z" fill="#fff9ec" />
          <path d="m207 281 2-29 30 4" fill="#e8ddc3" />
          <g transform="rotate(-7 120 105)">
            <rect
              x="65"
              y="83"
              width="109"
              height="42"
              rx="6"
              fill="none"
              stroke="#b56f53"
            />
            <text
              x="119"
              y="112"
              textAnchor="middle"
              fill="#9e5038"
              stroke="none"
              className="atlas-publishing__draft"
            >
              Draft
            </text>
          </g>
          <path
            d="m61 156 134-15m-133 32 130-14m-127 32 112-12m-110 29 136-13m-134 30 109-11m-107 28 71-7"
            stroke="#9e9b88"
            strokeLinecap="round"
          />
          <path
            d="M254 169h59m-11-8 11 8-11 8M493 169h58m-10-8 10 8-10 8"
            fill="none"
            strokeDasharray="7 6"
            strokeLinecap="round"
          />
          <path d="m339 188 140-23 19 54-141 24-25-13Z" fill="#986639" />
          <path d="m342 178 133-23 13 47-137 24Z" fill="#d6a266" />
          <path d="m349 187 120-21 7 29-120 21Z" fill="#f2dfaf" />
          <path
            d="M383 155c0-10 9-19 9-37 0-14-15-28-16-44-2-24 16-40 36-39 21 0 36 18 33 41-2 16-19 30-19 44s10 22 11 33c-17 10-38 11-54 2Z"
            fill="#ba854d"
          />
          <path
            d="M440 59q7 21-13 46t6 47l-12 4q-20-28 0-53t19-44"
            fill="#926037"
            stroke="none"
          />
          <path
            d="M389 72c1-12 7-19 18-22m-12 98c10 4 21 3 30-1"
            stroke="#e8bb7b"
            strokeLinecap="round"
            fill="none"
          />
          <path
            d="m475 86 14-21m-3 32 24-12m-20 26 22-1"
            fill="none"
            stroke="#b88320"
            strokeWidth="3"
            strokeLinecap="round"
          />
          <text
            x="412"
            y="196"
            textAnchor="middle"
            transform="rotate(-10 412 196)"
            fill="#213b29"
            stroke="none"
            className="atlas-publishing__stamp"
          >
            {action}
          </text>
          <path d="M577 57 786 67l-4 221-211-1Z" stroke="none" fill="#e9ddc2" />
          <path d="M571 45q101 0 204 9l-5 223-207-1Z" fill="#fff9ec" />
          <path d="M571 67q103-1 203 8" fill="none" />
          <circle cx="584" cy="57" r="3.5" fill="#dca64d" />
          <circle cx="596" cy="57" r="3.5" fill="#9baa7d" />
          <circle cx="608" cy="58" r="3.5" fill="#9baa7d" />
          <text
            x="669"
            y="111"
            textAnchor="middle"
            fill="#213b29"
            stroke="none"
            className="atlas-publishing__draft"
          >
            Article page
          </text>
          <path d="M588 129h158v69H588Z" fill="#dce8e3" stroke="none" />
          <path
            d="M588 174q30-26 59-22 23 4 47 23l52-19v42H588Z"
            stroke="none"
            fill="#a7b398"
          />
          <path
            d="M588 183q35-19 72-10t86 5v20H588Z"
            stroke="none"
            fill="#718760"
          />
          <path
            d="M588 193q24-16 48-7t42 1 68-5v16H588Z"
            fill="#586c49"
            stroke="none"
          />
          <path
            d="M608 147q7-14 19-5 12-4 14 5Z"
            fill="#f7f2da"
            stroke="none"
          />
          <path
            d="m588 217 149 2m-149 12 149 2m-149 11 104 3"
            fill="none"
            stroke="#9e9b88"
            strokeLinecap="round"
          />
        </g>
      </svg>
      <div className="atlas-publishing__caption atlas-publishing__action">
        <span>2</span> Choose {action}.
      </div>
    </figure>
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

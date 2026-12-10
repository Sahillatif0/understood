"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "./api";
import { ScreenWalkthrough } from "./screen-walkthrough";
import { SearchPanel } from "./search-panel";

type Observation = {
  id: string;
  label: string;
  kind?: "navigation" | "screen";
  component?: string;
  route?: string;
  path: string;
  line: number;
  roles: string[];
  visibility?: "current-user" | "no-current-user" | null;
};

function displayName(item: Observation) {
  if (item.kind !== "screen") return item.label;
  const spaced = item.label.replace(/([a-z0-9])([A-Z])/g, "$1 $2");
  return spaced.replace(/\s+(?:Page|Screen|Route)$/, "") || spaced;
}
type Navigation = {
  items: Observation[];
  truncated: boolean;
  skipped_large_files: number;
  limitations: string[];
};

/** Literal navigation labels are clues for exploration, not verified features. */
export function NavigationObservations({
  base,
  open,
}: {
  base: string;
  open: (path: string, line: number) => void;
}) {
  const [selected, setSelected] = useState<string>();
  const [showAll, setShowAll] = useState(false);
  const [role, setRole] = useState("");
  const navigation = useQuery({
    queryKey: [base, "navigation-observations"],
    queryFn: () => api<Navigation>(`${base}/intelligence/navigation`),
    staleTime: Infinity,
  });
  if (navigation.isPending)
    return <p role="status">Looking for named navigation in the source…</p>;
  if (navigation.error || !navigation.data) return null;
  const { items, truncated, skipped_large_files } = navigation.data;
  if (!items.length) return null;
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
  const visible = showAll ? entries : entries.slice(0, 8);
  const chosen = items.find((item) => item.id === selected);
  return (
    <section
      className="fg-project-notes space-y-3"
      aria-label="Navigation names found in source"
    >
      <h2>Pick a screen to learn</h2>
      {["no-current-user", "current-user"].map((audience) => {
        const labels = [
          ...new Set(
            items
              .filter((item) => item.visibility === audience)
              .map((item) => item.label),
          ),
        ].slice(0, 5);
        return labels.length ? (
          <p key={audience}>
            <strong>
              {audience === "current-user"
                ? "With a current user"
                : "Without a current user"}
              :
            </strong>{" "}
            {labels.join(", ")}.
          </p>
        ) : null;
      })}
      <p>
        These names come from link descriptions or screen component names in the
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
                {item.kind === "screen" && (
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
                {item.kind === "screen" && (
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
      {(truncated || skipped_large_files > 0) && (
        <p className="text-sm text-muted">
          Some source files or names were not included in this bounded scan.
        </p>
      )}
    </section>
  );
}

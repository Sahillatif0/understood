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
  const visible = showAll ? filtered : filtered.slice(0, 8);
  const chosen = items.find((item) => item.id === selected);
  return (
    <section
      className="fg-project-notes space-y-3"
      aria-label="Navigation names found in source"
    >
      <h2>Pick a screen to learn</h2>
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
              {displayName(item)}
            </button>
            {chosen?.id === item.id && (
              <div className="pl-3 space-y-2">
                {item.kind === "screen" && (
                  <>
                    <p className="text-sm text-muted">
                      This screen name is formatted from a component name in the
                      code.
                    </p>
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
      {filtered.length > 8 && (
        <button
          type="button"
          className="action"
          onClick={() => setShowAll(!showAll)}
        >
          {showAll ? "Show fewer names" : `Show all ${filtered.length} names`}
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

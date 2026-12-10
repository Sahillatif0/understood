"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "./api";
import { SearchPanel } from "./search-panel";

type Observation = {
  id: string;
  label: string;
  path: string;
  line: number;
  roles: string[];
};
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
  const filtered = role
    ? items.filter((item) => item.roles.includes(role))
    : items;
  const visible = showAll ? filtered : filtered.slice(0, 8);
  const chosen = items.find((item) => item.id === selected);
  return (
    <section
      className="fg-project-notes space-y-3"
      aria-label="Navigation names found in source"
    >
      <h2>Possible places to explore</h2>
      <p>
        These names appear next to link destinations in the source. They may not
        appear in the app, and other screens and actions may be missing.
        Visibility and permissions have not been verified.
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
              {item.label}
            </button>
            {chosen?.id === item.id && (
              <div className="pl-3 space-y-2">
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
                <SearchPanel
                  key={`${base}:${item.id}`}
                  base={base}
                  open={open}
                  oneClick
                  suggested={`What does the navigation item ${JSON.stringify(item.label)} do? Explain its purpose, inputs and outcomes only where the indexed source establishes them.`}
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

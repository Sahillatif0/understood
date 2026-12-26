import { useState } from "react";
import type { Version } from "./api";
import { StudioIcon } from "./studio-icon";
export function snapshotChanges(versions: Version[]) {
  return versions
    .filter((v) => v.change_inventory?.previous_version_id)
    .sort((a, b) => a.published_at.localeCompare(b.published_at))
    .map((v) => {
      const files = v.change_inventory?.files;
      return {
        id: v.id,
        label: (v.snapshot_hash || v.commit_sha).slice(0, 6),
        primary: files?.modified.length ?? 0,
        secondary: (files?.added.length ?? 0) + (files?.removed.length ?? 0),
      };
    });
}

export function ActivityChart({
  versions,
  languages,
  loading,
}: {
  versions: Version[];
  languages: Record<string, number>;
  loading: boolean;
}) {
  const [range, setRange] = useState(7);
  const [active, setActive] = useState("");
  const history = snapshotChanges(versions);
  const [files, setFiles] = useState(false);
  const changes = history.length > 0 && !files;
  const rows = changes
    ? history.slice(-range)
    : Object.entries(languages)
        .sort((a, b) => b[1] - a[1])
        .slice(0, 7)
        .map(([label, primary]) => ({
          id: `lang:${label}`,
          label,
          primary,
          secondary: 0,
        }));
  const total = Object.values(languages).reduce((sum, count) => sum + count, 0);
  const max =
    Math.max(
      1,
      Math.ceil(Math.max(0, ...rows.map((r) => r.primary + r.secondary)) / 4),
    ) * 4;
  const selected = rows.find((r) => r.id === active) ?? rows.at(-1);
  return (
    <section className="dashboard-tile activity">
      <div className="dash-between">
        <div>
          <h2>{changes ? "Code activity" : "Code by language"}</h2>
          <p>
            {changes
              ? "File changes by snapshot"
              : Object.keys(languages).length > 7
                ? "Top 7 languages by file count"
                : "Indexed source files"}
          </p>
        </div>
        {history.length > 0 && (
          <label className="dash-period">
            <StudioIcon name="calendar" />
            <select
              aria-label="Chart view"
              value={files ? 0 : range}
              onChange={(e) => {
                const n = Number(e.target.value);
                setFiles(!n);
                if (n) setRange(n);
                setActive("");
              }}
            >
              <option value={7}>Last 7 revisions</option>
              <option value={4}>Last 4 revisions</option>
              <option value={0}>Languages</option>
            </select>
          </label>
        )}
      </div>
      {!changes && rows.length > 0 ? (
        <ul className="dash-languages">
          {rows.map((row) => (
            <li key={row.id}>
              <span>{row.label}</span>
              <strong>
                {row.primary.toLocaleString()}{" "}
                {row.primary === 1 ? "file" : "files"}
              </strong>
              <div aria-hidden="true">
                <div
                  style={{ width: `${(100 * row.primary) / (total || 1)}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      ) : rows.length ? (
        <>
          <div className="dash-numbers">
            <div>
              <small>Modified</small>
              <strong>
                {rows.reduce((n, r) => n + r.primary, 0).toLocaleString()}
              </strong>
            </div>
            <div>
              <small>Added or removed</small>
              <strong>
                {rows.reduce((n, r) => n + r.secondary, 0).toLocaleString()}
              </strong>
            </div>
          </div>
          <div className="dash-plot">
            <div className="dash-lines" aria-hidden="true">
              {[4, 3, 2, 1, 0].map((n) => (
                <div key={n}>
                  <small>{(max * n) / 4}</small>
                </div>
              ))}
            </div>
            <div className="dash-bars">
              {rows.map((row) => (
                <button
                  type="button"
                  key={row.id}
                  aria-label={
                    row.label +
                    " " +
                    row.primary +
                    " modified, " +
                    row.secondary +
                    " added or removed"
                  }
                  aria-pressed={row === selected}
                  onPointerEnter={() => setActive(row.id)}
                  onFocus={() => setActive(row.id)}
                  onClick={() => setActive(row.id)}
                >
                  <span style={{ height: `${(100 * row.primary) / max}%` }} />
                  {row.secondary > 0 && (
                    <span
                      style={{ height: `${(100 * row.secondary) / max}%` }}
                    />
                  )}
                  <small title={row.label}>{row.label}</small>
                  {row === selected && (
                    <b
                      style={{
                        bottom:
                          "calc(" +
                          (100 * (row.primary + row.secondary)) / max +
                          "% + 7px)",
                      }}
                    >
                      {row.primary}
                      {` / ${row.secondary}`}
                    </b>
                  )}
                </button>
              ))}
            </div>
          </div>
        </>
      ) : (
        <p role="status">
          {loading
            ? "Reading the index…"
            : "No language counts available for this revision."}
        </p>
      )}
    </section>
  );
}

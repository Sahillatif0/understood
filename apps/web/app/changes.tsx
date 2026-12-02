"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "./api";
import { SearchPanel } from "./search-panel";
import { type Evidence, type Project, SourceEvidence } from "./understand";

type History = {
  revisions: { sha: string; title: string; date: string | null }[];
};
type Brief = {
  mode: string;
  generation_error?: string | null;
  head: string;
  base: string | null;
  summary: string;
  implications: string[];
  concerns: string[];
  concepts: string[];
  truncated: boolean;
  groups: {
    title: string;
    features: string[];
    files: {
      path: string;
      status: string;
      url: string;
      evidence: Evidence | null;
      signals: string[];
    }[];
  }[];
};

export function useChanges(
  base: string,
  head = "",
  before = "",
  enabled = true,
) {
  const params = new URLSearchParams();
  if (head) params.set("head", head);
  if (before) params.set("base", before);
  return useQuery({
    queryKey: [base, "changes", head, before],
    queryFn: () => api<Brief>(`${base}/changes?${params}`),
    enabled,
    staleTime: Infinity,
  });
}

export function ChangeFeed({
  base,
  project,
  select,
  reflect,
}: {
  base: string;
  project?: Project;
  select: (id: string) => void;
  reflect?: (evidence: Evidence, title: string) => React.ReactNode;
}) {
  const [head, setHead] = useState("");
  const [before, setBefore] = useState("");
  const history = useQuery({
    queryKey: [base, "history"],
    queryFn: () => api<History>(`${base}/history`),
    staleTime: Infinity,
  });
  const brief = useChanges(base, head, before);
  const options = history.data?.revisions.map((item) => (
    <option key={item.sha} value={item.sha}>
      {item.sha.slice(0, 7)} · {item.title}
    </option>
  ));
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="field">
          Revision
          <select
            className="action max-w-full"
            value={head}
            onChange={(event) => setHead(event.target.value)}
          >
            <option value="">Latest indexed revision</option>
            {options}
          </select>
        </label>
        <label className="field">
          Compare against
          <select
            className="action max-w-full"
            value={before}
            onChange={(event) => setBefore(event.target.value)}
          >
            <option value="">Parent of selected commit</option>
            {options}
          </select>
        </label>
      </div>
      {history.error && (
        <p className="text-sm text-muted">{history.error.message}</p>
      )}
      {brief.isPending && (
        <p role="status" className="text-muted">
          Preparing the change briefing…
        </p>
      )}
      {brief.error && (
        <div>
          <p role="alert" className="text-warn">
            {brief.error.message}
          </p>
          <button
            type="button"
            className="action mt-2"
            onClick={() => {
              void history.refetch();
              void brief.refetch();
            }}
          >
            Retry
          </button>
        </div>
      )}
      {brief.data && (
        <>
          <p className="max-w-prose text-lg leading-8">{brief.data.summary}</p>
          <p className="text-xs text-muted">
            {brief.data.mode === "generated"
              ? "AI-generated briefing"
              : "Source-based fallback"}
            {brief.data.generation_error && ` · ${brief.data.generation_error}`}
          </p>
          {brief.data.groups.map((group) => (
            <section key={group.title} className="border-t border-line pt-4">
              <h2 className="font-semibold">{group.title}</h2>
              <ul className="mt-3 space-y-2">
                {group.files.map((file) => (
                  <li key={file.path}>
                    <a
                      href={file.url}
                      target="_blank"
                      rel="noreferrer"
                      className="break-all text-sm text-accent underline-offset-4 hover:underline"
                    >
                      {file.path}
                    </a>
                    <span className="ml-2 text-xs text-muted">
                      {file.status}
                    </span>
                    {file.signals.length > 0 && (
                      <p className="mt-1 text-xs text-muted">
                        {file.signals.join(" · ")}
                      </p>
                    )}
                    {file.evidence && (
                      <SourceEvidence evidence={file.evidence} />
                    )}
                  </li>
                ))}
              </ul>
              {group.features.map((id) => (
                <button
                  type="button"
                  key={id}
                  className="action mt-3 mr-2"
                  onClick={() => select(id)}
                >
                  Walk through{" "}
                  {project?.features.find((item) => item.id === id)?.title ??
                    group.title}
                </button>
              ))}
              {group.files[0]?.evidence &&
                reflect?.(group.files[0].evidence, group.title)}
              {group.files[0]?.evidence && (
                <details className="mt-3">
                  <summary className="cursor-pointer text-sm">
                    Ask about this implementation
                  </summary>
                  <SearchPanel
                    key={brief.data.head + group.files[0].path}
                    base={base}
                    path={group.files[0].path}
                    suggested={`How does the indexed code handle ${group.title.toLowerCase()}?`}
                  />
                </details>
              )}
            </section>
          ))}
          {brief.data.implications.length > 0 && (
            <section>
              <h2 className="font-semibold">Why it matters</h2>
              <ul className="mt-2 list-disc space-y-1 pl-5">
                {brief.data.implications.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </section>
          )}
          {brief.data.concerns.length > 0 && (
            <section>
              <h2 className="font-semibold">Potential concerns to check</h2>
              <ul className="mt-2 list-disc space-y-1 pl-5">
                {brief.data.concerns.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </section>
          )}
          {brief.data.concepts.length > 0 && (
            <p className="text-sm text-muted">
              Related concepts ·{" "}
              {brief.data.concepts
                .map((item) => item.replaceAll("-", " "))
                .join(", ")}
            </p>
          )}
          {brief.data.truncated && (
            <p className="text-sm text-muted">
              Showing the first 60 files returned by GitHub.
            </p>
          )}
        </>
      )}
    </div>
  );
}

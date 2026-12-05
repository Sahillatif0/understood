"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, type SourceFile, type SourceSlice, type Version } from "./api";
import type { LessonFocus } from "./contextual-lesson";

type Citation = {
  id: string;
  side: "before" | "after";
  path: string;
  version_id: string;
  start_line: number;
  end_line: number;
  content: string;
};
type Capability = {
  id: string;
  side: "before" | "after";
  responsibility: string;
};
type Annotation = {
  what_changed: string;
  before: string;
  after: string;
  implementation: string;
  significance: string;
  uncertainty: string;
  before_ids: string[];
  after_ids: string[];
};
type Patch = { path: string; text: string; truncated: boolean };
type Group = {
  id: string;
  title: string;
  kind: string;
  paths: Record<string, string>;
  symbols: Record<string, [string, string][]>;
  routes: Record<string, [string, string, string][]>;
  capability_changes?: string[];
  dependency_changes: number;
  capabilities: Capability[];
  concepts: { id: string; name: string; evidence_id: string; line?: number }[];
  diffs: Record<string, { text: string; truncated: boolean }>;
  evidence: Citation[];
  limitations: string[];
};
type Comparison = {
  baseline_id: string | null;
  target_id: string;
  state: "first_use" | "no_change" | "staging_only" | "changes";
  groups: Group[];
  git_patches?: { staged: Patch[]; unstaged: Patch[] };
  limitations: string[];
  stale_walkthroughs: { id: string; name: string; path: string }[];
  generation: {
    status: string;
    cache_hit: boolean;
    annotations: Record<string, Annotation>;
    limitations: string[];
  };
};

const kinds: Record<string, string> = {
  new: "New interface",
  modified: "Modified implementation",
  removed: "Removed interface",
  refactor: "Source cleanup",
  architecture: "Architecture and dependencies",
  tests: "Tests",
  support: "Supporting changes",
  unmapped: "Implementation changes",
};

export function DevelopmentBrief({
  repositoryId,
  current,
  snapshots,
  detailed,
  target,
  baseline,
  chooseTarget,
  chooseBaseline,
  showChanges,
  openCapability,
  openKnowledge,
  studyConcept,
}: {
  repositoryId: string;
  current: Version;
  snapshots: Version[];
  detailed: boolean;
  target: string;
  baseline: string;
  chooseTarget: (id: string) => void;
  chooseBaseline: (id: string) => void;
  showChanges: () => void;
  openCapability: (version: string, id: string) => void;
  openKnowledge: () => void;
  studyConcept: (version: string, focus: LessonFocus) => void;
}) {
  const client = useQueryClient();
  const [citation, setCitation] = useState<Citation>();
  const root = `/repositories/${repositoryId}/versions`;
  const key = ["development", repositoryId, target, baseline];
  const url = `${root}/${target}/development${baseline ? `?baseline=${baseline}` : ""}`;
  const comparison = useQuery({
    queryKey: key,
    queryFn: () => api<Comparison>(url),
    staleTime: Infinity,
  });
  const generate = useMutation({
    mutationFn: ({ endpoint }: { endpoint: string; cacheKey: string[] }) =>
      api<Comparison>(endpoint, { method: "POST" }),
    onSuccess: (data, request) => client.setQueryData(request.cacheKey, data),
  });
  const data = comparison.data;
  const model = data?.generation;
  const options = [
    current,
    ...snapshots
      .filter((item) => item.id !== current.id)
      .sort((a, b) => b.published_at.localeCompare(a.published_at)),
  ];
  const selectedCitation =
    citation &&
    data &&
    [data.baseline_id, data.target_id].includes(citation.version_id)
      ? citation
      : undefined;
  const highlights =
    data?.groups.filter((group) =>
      ["new", "modified", "removed", "architecture"].includes(group.kind),
    ) ?? [];
  const groups = detailed
    ? (data?.groups ?? [])
    : (highlights.length ? highlights : (data?.groups ?? [])).slice(0, 3);
  const conceptById = new Map<string, Group["concepts"][number]>();
  for (const item of (data?.groups ?? []).flatMap((group) => group.concepts)) {
    if (!conceptById.has(item.id)) conceptById.set(item.id, item);
  }
  const concepts = [...conceptById.values()].slice(0, 5);
  const recommendation = highlights
    .flatMap((group) => group.capabilities)
    .find((item) => item.side === "after");
  const versionLabel = (version: Version) =>
    `${version.branch ?? "detached"} · ${(version.snapshot_hash ?? version.commit_sha).slice(0, 12)}`;

  return (
    <section className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="field">
          Target snapshot
          <select
            className="action"
            value={target}
            onChange={(event) => chooseTarget(event.target.value)}
          >
            {options.map((item) => (
              <option key={item.id} value={item.id}>
                {versionLabel(item)}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Compare against
          <select
            className="action"
            value={baseline}
            onChange={(event) => chooseBaseline(event.target.value)}
          >
            <option value="">Previous indexed snapshot</option>
            {options.map((item) => (
              <option key={item.id} value={item.id}>
                {versionLabel(item)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {comparison.isPending && (
        <p role="status">Comparing indexed snapshots…</p>
      )}
      {comparison.error && (
        <p role="alert" className="text-warn">
          {comparison.error.message}
        </p>
      )}
      {data?.state === "first_use" && (
        <p>
          There is no earlier indexed snapshot. Explore the project now, then
          refresh after making a change.
        </p>
      )}
      {data?.state === "no_change" && (
        <p>
          The selected snapshots have the same indexed source. There are no
          behavior changes to explain.
        </p>
      )}
      {data?.state === "staging_only" && (
        <section className="space-y-2">
          <h2 className="font-semibold">Staging-only change</h2>
          <p>
            The staged patch changed. Indexed source and observed implementation
            are unchanged.
          </p>
          {detailed &&
            (["staged", "unstaged"] as const).map((side) => (
              <details key={side}>
                <summary className="cursor-pointer">
                  {side === "staged"
                    ? "Target staged patch"
                    : "Target unstaged patch"}
                </summary>
                {(data.git_patches?.[side] ?? []).map((patch) => (
                  <pre className="my-2 overflow-auto text-xs" key={patch.path}>
                    {patch.text}
                  </pre>
                ))}
              </details>
            ))}
        </section>
      )}
      {data?.state === "changes" && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-semibold">
              {detailed ? "Functional changes" : "Worth understanding today"}
            </h2>
            {detailed &&
              highlights.length > 0 &&
              model &&
              !model.cache_hit &&
              ["not_requested", "failed"].includes(model.status) && (
                <button
                  type="button"
                  className="action"
                  disabled={generate.isPending}
                  onClick={() =>
                    generate.mutate({ endpoint: url, cacheKey: key })
                  }
                >
                  {generate.isPending ? "Generating…" : "Explain changes"}
                </button>
              )}
          </div>
          {model?.status === "unavailable" && (
            <p className="text-sm text-muted">
              AI explanations are unavailable. Showing indexed changes.
            </p>
          )}
          {model?.cache_hit && (
            <p className="text-sm text-muted">
              Saved {model.status === "partial" ? "partial " : ""}explanations
            </p>
          )}
          {!model?.cache_hit && model?.status === "partial" && (
            <p role="status" className="text-sm text-muted">
              Partial explanation · see remaining evidence gaps.
            </p>
          )}
          {model?.status === "failed" && (
            <p role="status" className="text-sm text-warn">
              Explanation generation failed. Indexed changes are still
              available.
            </p>
          )}
          {generate.error && (
            <p className="text-warn" role="alert">
              {generate.error.message}
            </p>
          )}
          {model?.limitations.map((item) => (
            <p key={item} className="text-sm text-muted">
              {item}
            </p>
          ))}
          {groups.map((group) => {
            const annotation = model?.annotations[group.id];
            return (
              <section
                className="space-y-3 border-t border-line pt-4"
                key={group.id}
              >
                <p className="text-xs text-muted">{kinds[group.kind]}</p>
                <h3 className="text-lg font-semibold">{group.title}</h3>
                {annotation ? (
                  <p>{annotation.what_changed}</p>
                ) : (
                  <p className="text-sm text-muted">
                    {Object.entries(group.symbols)
                      .flatMap(([kind, symbols]) =>
                        symbols.map(([, name]) => `${name} (${kind})`),
                      )
                      .slice(0, 5)
                      .join(", ") ||
                      Object.entries(group.paths)
                        .map(([path, status]) => `${path} (${status})`)
                        .slice(0, 4)
                        .join(", ")}
                  </p>
                )}
                {detailed && (
                  <GroupDetail
                    group={group}
                    annotation={annotation}
                    onCitation={setCitation}
                    openCapability={(item) => {
                      const version =
                        item.side === "before"
                          ? data.baseline_id
                          : data.target_id;
                      if (version) openCapability(version, item.id);
                    }}
                  />
                )}
              </section>
            );
          })}
          {!detailed && (
            <button type="button" className="action" onClick={showChanges}>
              Read the change briefing
            </button>
          )}
        </>
      )}
      {data && data.stale_walkthroughs.length > 0 && (
        <p className="text-sm text-muted">
          Earlier walkthrough evidence changed for{" "}
          {data.stale_walkthroughs.map((item) => item.name).join(", ")}. Review
          the current implementation before relying on the earlier explanation.
        </p>
      )}
      {!detailed && data && recommendation && (
        <button
          type="button"
          className="action"
          onClick={() => openCapability(data.target_id, recommendation.id)}
        >
          Explore {recommendation.responsibility}
        </button>
      )}
      {concepts.length > 0 && (
        <div className="space-y-2">
          <h3 className="font-semibold">
            Engineering concepts in these changes
          </h3>
          <div className="flex flex-wrap gap-2">
            {concepts.map((item) => {
              const evidence = data?.groups
                .flatMap((group) => group.evidence)
                .find((entry) => entry.id === item.evidence_id);
              return (
                evidence && (
                  <button
                    key={item.id}
                    type="button"
                    className="action"
                    onClick={() =>
                      studyConcept(evidence.version_id, {
                        id: item.id,
                        path: evidence.path,
                        line: item.line ?? evidence.start_line,
                      })
                    }
                  >
                    Study {item.name}
                  </button>
                )
              );
            })}
          </div>
          {detailed ? (
            <div className="flex flex-wrap gap-2">
              {concepts.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className="action"
                  onClick={() => {
                    const evidence = data?.groups
                      .flatMap((group) => group.evidence)
                      .find((entry) => entry.id === item.evidence_id);
                    if (evidence) setCitation(evidence);
                  }}
                >
                  {item.name}
                </button>
              ))}
            </div>
          ) : (
            <p className="text-sm text-muted">
              {concepts.map((item) => item.name).join(", ")}
            </p>
          )}
          {data?.target_id === current.id && (
            <button type="button" className="action" onClick={openKnowledge}>
              Explore concepts
            </button>
          )}
        </div>
      )}
      {detailed && selectedCitation && (
        <SourcePreview
          root={root}
          citation={selectedCitation}
          close={() => setCitation(undefined)}
        />
      )}
    </section>
  );
}

function GroupDetail({
  group,
  annotation,
  onCitation,
  openCapability,
}: {
  group: Group;
  annotation?: Annotation;
  onCitation: (citation: Citation) => void;
  openCapability: (capability: Capability) => void;
}) {
  return (
    <>
      <div className="grid gap-3 sm:grid-cols-2">
        {(["before", "after"] as const).map((side) => {
          const selected = annotation?.[`${side}_ids`];
          const evidence = group.evidence.filter(
            (item) =>
              item.side === side && (!selected || selected.includes(item.id)),
          );
          return (
            <section
              key={side}
              className="space-y-2 rounded-md border border-line p-3"
            >
              <h4 className="font-semibold">
                {side === "before" ? "Before" : "After"}
              </h4>
              {annotation?.[side] && <p>{annotation[side]}</p>}
              {!evidence.length && (
                <p className="text-sm text-muted">
                  No source excerpt in this snapshot for this group.
                </p>
              )}
              {evidence.slice(0, selected ? 6 : 4).map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className="block break-all text-left text-sm text-accent"
                  onClick={() => onCitation(item)}
                >
                  {item.path}:{item.start_line}
                </button>
              ))}
            </section>
          );
        })}
      </div>
      {annotation && (
        <div className="space-y-2">
          <p>
            <strong>Implementation</strong> {annotation.implementation}
          </p>
          {annotation.significance && (
            <p>
              <strong>Why it may matter</strong> {annotation.significance}
            </p>
          )}
          {annotation.uncertainty && (
            <p className="text-muted">
              <strong>Unresolved</strong> {annotation.uncertainty}
            </p>
          )}
        </div>
      )}
      {Object.entries(group.routes).flatMap(([kind, routes]) =>
        routes.map(([path, method, route]) => (
          <p
            key={JSON.stringify([kind, path, method, route])}
            className="text-sm text-muted"
          >
            {method} {route} · {kind}
          </p>
        )),
      )}
      {group.dependency_changes > 0 && (
        <p className="text-sm text-muted">
          {group.dependency_changes} indexed dependency changes
        </p>
      )}
      {group.limitations.map((item) => (
        <p key={item} className="text-sm text-muted">
          {item}
        </p>
      ))}
      {group.capabilities.map((item) => (
        <button
          key={`${item.side}-${item.id}`}
          type="button"
          className="action mr-2"
          onClick={() => openCapability(item)}
        >
          {item.side === "before" ? "Earlier" : "Current"} ·{" "}
          {item.responsibility}
        </button>
      ))}
      {Object.keys(group.diffs).length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm text-accent">
            Inspect implementation diffs
          </summary>
          {Object.entries(group.diffs).map(([path, diff]) => (
            <div className="my-2" key={path}>
              <p className="text-sm">
                {path}
                {diff.truncated ? " · truncated" : ""}
              </p>
              <pre className="max-h-80 overflow-auto text-xs">{diff.text}</pre>
            </div>
          ))}
        </details>
      )}
    </>
  );
}

function SourcePreview({
  root,
  citation,
  close,
}: {
  root: string;
  citation: Citation;
  close: () => void;
}) {
  const base = `${root}/${citation.version_id}`;
  const query = useQuery({
    queryKey: [base, "change-source", citation.path, citation.start_line],
    queryFn: async () => {
      const file = await api<SourceFile>(
        `${base}/file-at?path=${encodeURIComponent(citation.path)}`,
      );
      return api<SourceSlice>(
        `${base}/files/${file.id}?start=${citation.start_line}`,
      );
    },
  });
  return (
    <dialog
      open
      className="fixed right-4 bottom-4 z-20 m-0 ml-auto w-[min(42rem,calc(100%-2rem))] rounded-lg border border-line bg-panel p-4 text-white shadow-xl"
    >
      <div className="mb-3 flex items-start justify-between gap-3">
        <h3 className="break-all text-sm font-semibold">
          {citation.side === "before" ? "Earlier source" : "Current source"} ·{" "}
          {citation.path}:{citation.start_line}
        </h3>
        <button type="button" className="action" onClick={close}>
          Close source
        </button>
      </div>
      {query.error && (
        <p role="alert" className="text-warn">
          {query.error.message}
        </p>
      )}
      <pre className="max-h-[45vh] overflow-auto text-xs">
        {query.data?.text ?? citation.content}
      </pre>
    </dialog>
  );
}

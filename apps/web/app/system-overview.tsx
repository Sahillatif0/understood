"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "./api";

type Subsystem = {
  id: string;
  label: string;
  layer: string;
  layer_label: string;
  file_count: number;
  symbol_count: number;
  languages: Record<string, number>;
  sample_files: string[];
};

type SubsystemEdge = {
  id: string;
  source: string;
  target: string;
  count: number;
  kinds: string[];
  samples: Array<{ path: string; line: number; kind: string }>;
};

type DataModel = {
  name: string;
  table: string | null;
  kind: string;
  path: string;
  line: number;
  fields: Array<{ name: string; type: string }>;
  relations: string[];
  description: string;
};

type SystemOverviewData = {
  snapshot_id: string;
  architecture: {
    subsystems: Subsystem[];
    edges: SubsystemEdge[];
    layers: Array<{ id: string; label: string }>;
    frameworks: string[];
    coverage: {
      total_files: number;
      languages: Record<string, number>;
      graph_nodes: number;
      dependency_edges: number;
      resolved_dependency_edges: number;
      subsystem_count: number;
      truncated_subsystems: number;
    };
  };
  data_models: {
    models: DataModel[];
    total_detected: number;
  };
  runtime: {
    scripts: Array<{
      name: string;
      command: string;
      source: string;
      line: number;
      runner: string;
    }>;
    services: Array<{ name: string; kind: string; path: string; line: number }>;
    env_vars: Array<{ name: string; path: string; line: number }>;
    test_suites: string[];
    ci_workflows: string[];
  };
};

type OverviewTab = "architecture" | "data" | "runtime";

export function useSystemOverview(base: string) {
  return useQuery({
    queryKey: [`${base}/intelligence/system-overview`],
    queryFn: () =>
      api<SystemOverviewData>(`${base}/intelligence/system-overview`),
    staleTime: 60_000,
  });
}
export function SystemOverview({
  base,
  open,
}: {
  base: string;
  open: (path: string, line: number) => void;
}) {
  const [section, setSection] = useState<OverviewTab>("architecture");
  const [selectedSub, setSelectedSub] = useState<string | null>(null);

  const query = useSystemOverview(base);
  if (query.isPending) {
    return (
      <section className="fg-system-overview rounded-lg border border-line bg-panel p-5">
        <p className="text-sm text-muted" role="status">
          Building whole-system architecture, data model, and runtime map…
        </p>
      </section>
    );
  }

  if (query.isError || !query.data) {
    return (
      <section className="fg-system-overview rounded-lg border border-line bg-panel p-5">
        <p className="text-sm text-muted">
          Whole-system overview is unavailable for this snapshot.
        </p>
        <button
          type="button"
          className="action mt-2"
          onClick={() => query.refetch()}
        >
          Retry system overview
        </button>
      </section>
    );
  }

  const { architecture, data_models, runtime } = query.data;
  const { coverage } = architecture;
  const activeSubsystem = architecture.subsystems.find(
    (s) => s.id === selectedSub,
  );
  const activeOutgoing = selectedSub
    ? architecture.edges.filter((e) => e.source === selectedSub)
    : [];
  const activeIncoming = selectedSub
    ? architecture.edges.filter((e) => e.target === selectedSub)
    : [];

  return (
    <section
      className="fg-system-overview space-y-4 rounded-xl border border-line bg-panel/60 p-5"
      aria-label="Whole-system architecture and runtime map"
    >
      <div className="system-header flex flex-wrap items-start justify-between gap-3 border-b border-line pb-3">
        <div>
          <p className="fg-kicker text-xs uppercase tracking-wider text-muted">
            Project overview
          </p>
          <h2 className="text-xl font-semibold">
            System Architecture, Data &amp; Runtime
          </h2>
          <p className="mt-1 text-xs text-muted">
            {coverage.total_files} indexed{" "}
            {coverage.total_files === 1 ? "file" : "files"} ·{" "}
            {coverage.subsystem_count}{" "}
            {coverage.subsystem_count === 1 ? "subsystem" : "subsystems"} ·{" "}
            {coverage.resolved_dependency_edges} of {coverage.dependency_edges}{" "}
            {coverage.dependency_edges === 1 ? "dependency" : "dependencies"}{" "}
            resolved
            {architecture.frameworks.length > 0 &&
              ` · ${architecture.frameworks.join(", ")}`}
          </p>
        </div>
        <div
          className="flex flex-wrap gap-2"
          role="tablist"
          aria-label="System overview sections"
          onKeyDown={(event) => {
            const tabs = ["architecture", "data", "runtime"] as const;
            const current = tabs.indexOf(section);
            let next = -1;
            if (event.key === "ArrowRight") next = (current + 1) % tabs.length;
            else if (event.key === "ArrowLeft")
              next = (current + tabs.length - 1) % tabs.length;
            else if (event.key === "Home") next = 0;
            else if (event.key === "End") next = tabs.length - 1;
            if (next < 0) return;
            event.preventDefault();
            const target = tabs[next];
            setSection(target);
            document.getElementById(`system-tab-${target}`)?.focus();
          }}
        >
          <button
            id="system-tab-architecture"
            type="button"
            role="tab"
            aria-controls="system-panel-architecture"
            aria-selected={section === "architecture"}
            tabIndex={section === "architecture" ? 0 : -1}
            className={`action ${section === "architecture" ? "fg-primary" : ""}`}
            onClick={() => setSection("architecture")}
          >
            Architecture ({architecture.subsystems.length})
          </button>
          <button
            id="system-tab-data"
            type="button"
            role="tab"
            aria-controls="system-panel-data"
            aria-selected={section === "data"}
            tabIndex={section === "data" ? 0 : -1}
            className={`action ${section === "data" ? "fg-primary" : ""}`}
            onClick={() => setSection("data")}
          >
            Data Models ({data_models.total_detected})
          </button>
          <button
            id="system-tab-runtime"
            type="button"
            role="tab"
            aria-controls="system-panel-runtime"
            aria-selected={section === "runtime"}
            tabIndex={section === "runtime" ? 0 : -1}
            className={`action ${section === "runtime" ? "fg-primary" : ""}`}
            onClick={() => setSection("runtime")}
          >
            How It Runs ({runtime.scripts.length + runtime.services.length})
          </button>
        </div>
      </div>

      {section === "architecture" && (
        <div className="space-y-4">
          <div className="system-layers grid gap-3">
            {architecture.layers.map((layer) => {
              const items = architecture.subsystems.filter(
                (s) => s.layer === layer.id,
              );
              return (
                <div
                  key={layer.id}
                  className="rounded-lg border border-line bg-bg/70 p-3 space-y-2"
                >
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">
                    {layer.label}
                  </h3>
                  <ul className="space-y-1.5">
                    {items.map((sub) => {
                      const isSelected = selectedSub === sub.id;
                      const outCount = architecture.edges.filter(
                        (e) => e.source === sub.id,
                      ).length;
                      const inCount = architecture.edges.filter(
                        (e) => e.target === sub.id,
                      ).length;
                      return (
                        <li key={sub.id}>
                          <button
                            type="button"
                            onClick={() =>
                              setSelectedSub(isSelected ? null : sub.id)
                            }
                            aria-pressed={isSelected}
                            className={`w-full rounded border px-2.5 py-2 text-left text-xs transition ${
                              isSelected
                                ? "border-accent bg-accent/10 font-semibold"
                                : "border-line/70 hover:border-accent/60"
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="truncate font-mono">
                                {sub.label}
                              </span>
                              <span className="shrink-0 text-[11px] text-muted">
                                {sub.file_count}{" "}
                                {sub.file_count === 1 ? "file" : "files"} ·{" "}
                                {sub.symbol_count}{" "}
                                {sub.symbol_count === 1 ? "symbol" : "symbols"}
                              </span>
                            </div>
                            {(inCount > 0 || outCount > 0) && (
                              <div className="mt-0.5 text-[11px] text-muted">
                                {inCount > 0 ? `← ${inCount} in` : ""}
                                {inCount > 0 && outCount > 0 ? " · " : ""}
                                {outCount > 0 ? `→ ${outCount} out` : ""}
                              </div>
                            )}
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              );
            })}
          </div>

          {activeSubsystem && (
            <div className="system-connections p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-xs text-muted">
                    {activeSubsystem.layer_label}
                  </p>
                  <h3 className="font-mono text-sm font-semibold">
                    {activeSubsystem.label}
                  </h3>
                </div>
                <button
                  type="button"
                  className="action text-xs"
                  onClick={() => setSelectedSub(null)}
                >
                  Close detail
                </button>
              </div>
              <div className="grid gap-4 md:grid-cols-3 text-xs">
                <div>
                  <p className="font-semibold mb-1">Key files</p>
                  <ul className="space-y-1">
                    {activeSubsystem.sample_files.map((filePath) => (
                      <li key={filePath}>
                        <button
                          type="button"
                          className="text-accent underline break-all text-left"
                          onClick={() => open(filePath, 1)}
                        >
                          {filePath}
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="font-semibold mb-1">
                    Depends on ({activeOutgoing.length})
                  </p>
                  {activeOutgoing.length === 0 ? (
                    <p className="text-muted">No resolved outgoing links.</p>
                  ) : (
                    <ul className="space-y-1">
                      {activeOutgoing.slice(0, 8).map((edge) => (
                        <li key={edge.id} className="space-y-0.5">
                          <button
                            type="button"
                            className="font-mono text-accent underline"
                            onClick={() => setSelectedSub(edge.target)}
                          >
                            → {edge.target}
                          </button>{" "}
                          <span className="text-muted">
                            ({edge.count} {edge.kinds.join("/")})
                          </span>
                          {edge.samples[0] && (
                            <button
                              type="button"
                              className="ml-1.5 text-[11px] underline text-muted"
                              onClick={() =>
                                open(edge.samples[0].path, edge.samples[0].line)
                              }
                            >
                              code
                            </button>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                <div>
                  <p className="font-semibold mb-1">
                    Used by ({activeIncoming.length})
                  </p>
                  {activeIncoming.length === 0 ? (
                    <p className="text-muted">No resolved incoming links.</p>
                  ) : (
                    <ul className="space-y-1">
                      {activeIncoming.slice(0, 8).map((edge) => (
                        <li key={edge.id}>
                          <button
                            type="button"
                            className="font-mono text-accent underline"
                            onClick={() => setSelectedSub(edge.source)}
                          >
                            ← {edge.source}
                          </button>{" "}
                          <span className="text-muted">
                            ({edge.count} {edge.kinds.join("/")})
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>
          )}

          {!activeSubsystem && architecture.edges.length > 0 && (
            <details className="text-xs">
              <summary className="cursor-pointer font-semibold text-muted">
                Top inter-subsystem connections ({architecture.edges.length})
              </summary>
              <ul className="mt-2 grid gap-1.5 md:grid-cols-2">
                {architecture.edges.slice(0, 12).map((edge) => (
                  <li
                    key={edge.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded border border-line/60 px-2.5 py-1.5"
                  >
                    <span className="font-mono">
                      {edge.source} → {edge.target}
                    </span>
                    <span className="text-muted">
                      {edge.count} ({edge.kinds.join(", ")})
                      {edge.samples[0] && (
                        <>
                          {" · "}
                          <button
                            type="button"
                            className="text-accent underline"
                            onClick={() =>
                              open(edge.samples[0].path, edge.samples[0].line)
                            }
                          >
                            source
                          </button>
                        </>
                      )}
                    </span>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}

      {section === "data" && (
        <div className="space-y-3">
          {data_models.models.length === 0 ? (
            <p className="text-sm text-muted">
              No explicit database tables, ORM models, or exported domain
              schemas were detected in the indexed source.
            </p>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {data_models.models.slice(0, 16).map((model) => (
                <div
                  key={`${model.path}:${model.line}:${model.name}`}
                  className="system-model p-4 space-y-2"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="rounded bg-accent/15 px-1.5 py-0.5 text-[10px] uppercase font-semibold">
                        {model.kind}
                      </span>{" "}
                      <strong className="font-mono text-sm">
                        {model.name}
                      </strong>
                      {model.table && model.table !== model.name && (
                        <span className="ml-1.5 text-muted">
                          (table: {model.table})
                        </span>
                      )}
                    </div>
                    <button
                      type="button"
                      className="text-accent underline shrink-0"
                      onClick={() => open(model.path, model.line)}
                    >
                      {model.path.split("/").at(-1)}:{model.line}
                    </button>
                  </div>
                  {model.description && (
                    <p className="text-muted">{model.description}</p>
                  )}
                  {model.relations.length > 0 && (
                    <p className="text-[11px]">
                      <strong>Links to:</strong> {model.relations.join(", ")}
                    </p>
                  )}
                  {model.fields.length > 0 && (
                    <ul className="grid grid-cols-2 gap-x-2 gap-y-0.5 border-t border-line/60 pt-1.5 font-mono text-[11px]">
                      {model.fields.slice(0, 10).map((f) => (
                        <li key={f.name}>
                          <span>{f.name}</span>
                          <span className="text-muted">: {f.type}</span>
                        </li>
                      ))}
                      {model.fields.length > 10 && (
                        <li className="col-span-2 text-muted">
                          +{model.fields.length - 10} more fields
                        </li>
                      )}
                    </ul>
                  )}
                </div>
              ))}
              {data_models.models.length > 16 && (
                <p className="text-xs text-muted col-span-full">
                  Showing 16 of {data_models.models.length} detected models.
                </p>
              )}
            </div>
          )}
        </div>
      )}

      {section === "runtime" && (
        <div className="system-runtime grid gap-4">
          <div className="rounded-lg border border-line bg-bg/70 p-3 space-y-2">
            <h3 className="font-semibold">Run, Build &amp; Test Commands</h3>
            {runtime.scripts.length === 0 ? (
              <p className="text-muted">No package/make scripts detected.</p>
            ) : (
              <>
                <ul className="space-y-1.5">
                  {runtime.scripts.slice(0, 14).map((s) => (
                    <li key={`${s.source}:${s.name}`} className="space-y-0.5">
                      <div className="flex items-center justify-between gap-2">
                        <strong className="font-mono">{s.name}</strong>
                        <button
                          type="button"
                          className="text-accent underline"
                          onClick={() => open(s.source, s.line)}
                        >
                          {s.source}
                        </button>
                      </div>
                      <code className="block text-muted">{s.command}</code>
                    </li>
                  ))}
                </ul>
                {runtime.scripts.length > 14 && (
                  <p className="text-xs text-muted">
                    Showing 14 of {runtime.scripts.length} scripts.
                  </p>
                )}
              </>
            )}
          </div>

          <div className="rounded-lg border border-line bg-bg/70 p-3 space-y-2">
            <h3 className="font-semibold">
              Environment Variables ({runtime.env_vars.length})
            </h3>
            {runtime.env_vars.length === 0 ? (
              <p className="text-muted">No env variables detected in source.</p>
            ) : (
              <>
                <ul className="space-y-1">
                  {runtime.env_vars.slice(0, 18).map((v) => (
                    <li
                      key={v.name}
                      className="flex items-center justify-between gap-2"
                    >
                      <code className="truncate">{v.name}</code>
                      <button
                        type="button"
                        className="text-accent underline shrink-0"
                        onClick={() => open(v.path, v.line)}
                      >
                        {v.path.split("/").at(-1)}:{v.line}
                      </button>
                    </li>
                  ))}
                </ul>
                {runtime.env_vars.length > 18 && (
                  <p className="text-xs text-muted">
                    Showing 18 of {runtime.env_vars.length} environment
                    variables.
                  </p>
                )}
              </>
            )}
          </div>

          <div className="rounded-lg border border-line bg-bg/70 p-3 space-y-3">
            <div>
              <h3 className="font-semibold mb-1">Services &amp; Containers</h3>
              {runtime.services.length === 0 ? (
                <p className="text-muted">No Docker/Compose services found.</p>
              ) : (
                <ul className="space-y-1">
                  {runtime.services.map((svc) => (
                    <li
                      key={`${svc.path}:${svc.name}`}
                      className="flex items-center justify-between gap-2"
                    >
                      <span className="font-mono">{svc.name}</span>
                      <button
                        type="button"
                        className="text-accent underline"
                        onClick={() => open(svc.path, svc.line)}
                      >
                        {svc.path}:{svc.line}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <h3 className="font-semibold mb-1">Test Directories &amp; CI</h3>
              {runtime.test_suites.length === 0 &&
              runtime.ci_workflows.length === 0 ? (
                <p className="text-muted">No test directories indexed.</p>
              ) : (
                <ul className="space-y-1 font-mono text-[11px]">
                  {runtime.test_suites.map((dir) => (
                    <li key={dir}>tests: {dir}</li>
                  ))}
                  {runtime.ci_workflows.map((wf) => (
                    <li key={wf}>
                      <button
                        type="button"
                        className="text-accent underline"
                        onClick={() => open(wf, 1)}
                      >
                        CI: {wf}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

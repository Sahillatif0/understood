"use client";

import {
  QueryClient,
  QueryClientProvider,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { type FormEvent, useState } from "react";
import {
  api,
  type Graph,
  type GraphNode,
  type Handle,
  type Repository,
  type SourceFile,
  type SourceSlice,
} from "./api";
import { LearningPanel } from "./learning-panel";
import { SearchPanel } from "./search-panel";

const GraphCanvas = dynamic(
  () => import("./graph-canvas").then((module) => module.GraphCanvas),
  {
    loading: () => (
      <p className="p-6 text-sm text-muted">Loading graph canvas…</p>
    ),
  },
);

export function Workspace() {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: { queries: { staleTime: 5_000, retry: false } },
      }),
  );
  return (
    <QueryClientProvider client={client}>
      <Explorer />
    </QueryClientProvider>
  );
}

function Explorer() {
  const client = useQueryClient();
  const [selectedId, selectRepository] = useState<string>();
  const [url, setUrl] = useState("");
  const [branch, setBranch] = useState("");
  const repositories = useQuery({
    queryKey: ["repositories"],
    queryFn: () => api<Repository[]>("/repositories?limit=200"),
    refetchInterval: (query) =>
      query.state.data?.some(
        (item) =>
          item.latest_job?.status === "queued" ||
          item.latest_job?.status === "running",
      )
        ? 1800
        : false,
  });
  const enqueue = useMutation({
    mutationFn: () =>
      api<Handle>("/repositories", {
        method: "POST",
        body: JSON.stringify({
          url: url.trim(),
          branch: branch.trim() || null,
        }),
      }),
    onSuccess: (result) => {
      selectRepository(result.repository_id);
      setUrl("");
      setBranch("");
      return client.invalidateQueries({ queryKey: ["repositories"] });
    },
  });
  const refresh = useMutation({
    mutationFn: (id: string) =>
      api<Handle>(`/repositories/${id}/reindex`, { method: "POST" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["repositories"] }),
  });
  const remove = useMutation({
    mutationFn: (id: string) =>
      api<void>(`/repositories/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      selectRepository(undefined);
      return client.invalidateQueries({ queryKey: ["repositories"] });
    },
  });
  const repository =
    repositories.data?.find((item) => item.id === selectedId) ??
    repositories.data?.[0];
  const version = repository?.latest_version;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    enqueue.mutate();
  }

  return (
    <div className="mx-auto min-h-dvh max-w-[1680px]">
      <header className="flex min-h-15 items-center justify-between border-b border-line px-5 md:px-8">
        <div className="flex items-center gap-3 font-semibold tracking-tight">
          <span
            aria-hidden="true"
            className="grid size-7 place-items-center rounded-md bg-accent font-mono text-sm text-ink"
          >
            u.
          </span>
          Understood
        </div>
        <span className="text-xs text-muted">Local workspace</span>
      </header>
      <main className="grid min-w-0 md:grid-cols-[260px_minmax(0,1fr)]">
        <aside className="space-y-7 border-b border-line p-5 md:min-h-[calc(100dvh-60px)] md:border-r md:border-b-0">
          <form onSubmit={submit} className="grid gap-3">
            <h2 className="text-sm font-semibold">Import repository</h2>
            <label className="field">
              GitHub URL
              <input
                type="url"
                placeholder="https://github.com/org/repo"
                value={url}
                required
                onChange={(event) => setUrl(event.target.value)}
              />
            </label>
            <label className="field">
              Branch <span className="font-normal text-muted">(optional)</span>
              <input
                placeholder="Default branch"
                value={branch}
                onChange={(event) => setBranch(event.target.value)}
              />
            </label>
            <button
              type="submit"
              className="action primary"
              disabled={enqueue.isPending}
            >
              {enqueue.isPending ? "Queuing…" : "Import repository"}
            </button>
            <Issue error={enqueue.error} />
          </form>
          <section aria-labelledby="repositories-title">
            <h2
              id="repositories-title"
              className="mb-3 text-xs font-semibold text-muted"
            >
              Repositories
            </h2>
            {repositories.isPending && (
              <p className="text-sm text-muted">Loading repositories…</p>
            )}
            <Issue error={repositories.error} />
            {repositories.isError && (
              <button
                type="button"
                className="action"
                onClick={() => repositories.refetch()}
              >
                Retry
              </button>
            )}
            <div className="grid gap-1">
              {repositories.data?.map((item) => (
                <button
                  type="button"
                  aria-pressed={item.id === repository?.id}
                  className="repo-row"
                  onClick={() => selectRepository(item.id)}
                  key={item.id}
                >
                  <span className="truncate">
                    {item.source_key.replace("github:", "")}
                  </span>
                  <span className="text-xs text-muted">
                    {item.latest_job?.status}
                  </span>
                </button>
              ))}
            </div>
          </section>
        </aside>
        <div className="min-w-0">
          {repository ? (
            <>
              <div className="flex flex-wrap items-start justify-between gap-4 border-b border-line px-5 py-6 md:px-8">
                <div>
                  <h1 className="text-2xl font-semibold tracking-tight">
                    {repository.name}
                  </h1>
                  {version && (
                    <p className="mt-2 font-mono text-xs text-muted">
                      {version.branch ?? "Detached"} /{" "}
                      {version.commit_sha.slice(0, 12)}
                    </p>
                  )}
                  {repository.latest_job && (
                    <p
                      className="mt-2 text-sm capitalize text-muted"
                      role="status"
                    >
                      {repository.latest_job.stage.replaceAll("_", " ")}
                    </p>
                  )}
                  {repository.latest_job?.error_message && (
                    <p className="mt-2 text-sm text-warn" role="alert">
                      {repository.latest_job.error_message}
                    </p>
                  )}
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    className="action"
                    disabled={refresh.isPending}
                    onClick={() => refresh.mutate(repository.id)}
                  >
                    Re-index
                  </button>
                  <button
                    type="button"
                    className="action"
                    disabled={remove.isPending}
                    onClick={() => {
                      if (
                        window.confirm(
                          `Delete ${repository.name} and its indexed versions?`,
                        )
                      )
                        remove.mutate(repository.id);
                    }}
                  >
                    Delete
                  </button>
                </div>
                <Issue error={refresh.error ?? remove.error} />
              </div>
              {version ? (
                <VersionExplorer
                  key={version.id}
                  versionId={version.id}
                  base={`/repositories/${repository.id}/versions/${version.id}`}
                />
              ) : (
                <p className="px-5 py-10 text-sm text-muted md:px-8">
                  The first snapshot will appear when ingestion completes.
                </p>
              )}
            </>
          ) : (
            <section className="max-w-xl px-6 py-16 md:px-12">
              <h1 className="text-3xl font-semibold tracking-tight">
                Explore a repository
              </h1>
              <p className="mt-4 max-w-md text-sm leading-relaxed text-muted">
                Import a public GitHub repository to inspect its files, symbols,
                and dependencies at a pinned commit.
              </p>
            </section>
          )}
        </div>
      </main>
    </div>
  );
}

function Issue({ error }: { error: Error | null }) {
  return error ? (
    <p className="text-sm text-warn" role="alert">
      {error.message}
    </p>
  ) : null;
}

function VersionExplorer({
  base,
  versionId,
}: {
  base: string;
  versionId: string;
}) {
  const [view, setView] = useState<"graph" | "source" | "search" | "learn">(
    "graph",
  );
  const [file, setFile] = useState<SourceFile>();
  const [start, setStart] = useState(1);
  const [node, setNode] = useState<GraphNode>();
  const [focus, setFocus] = useState<string>();
  const [kind, setKind] = useState("");
  const [directory, setDirectory] = useState("");
  const [cursor, setCursor] = useState("");
  const inventory = useQuery({
    queryKey: [base, "files", directory, cursor],
    queryFn: () =>
      api<SourceFile[]>(
        `${base}/files?${new URLSearchParams({ prefix: directory, ...(cursor ? { after: cursor } : {}) })}`,
      ),
  });
  const graph = useQuery({
    queryKey: [base, "graph", focus],
    queryFn: () =>
      api<Graph>(
        `${base}/graph${focus ? `?focus=${encodeURIComponent(focus)}` : ""}`,
      ),
  });
  const source = useQuery({
    queryKey: [base, file?.id, start],
    queryFn: () => api<SourceSlice>(`${base}/files/${file?.id}?start=${start}`),
    enabled: !!file,
  });
  const resolve = useMutation({
    mutationFn: async ({ path, line }: { path: string; line: number }) => ({
      match: await api<SourceFile>(
        `${base}/file-at?path=${encodeURIComponent(path)}`,
      ),
      line,
    }),
    onSuccess: ({ match, line }) => open(match, line),
  });

  function open(selected: SourceFile, line = 1) {
    setFile(selected);
    setStart(line);
    setView("source");
  }

  const nodes =
    graph.data?.nodes.filter((item) => !kind || item.kind === kind) ?? [];
  const visibleIds = new Set(nodes.map((item) => item.id));
  const visibleGraph = graph.data && {
    ...graph.data,
    nodes,
    edges: graph.data.edges.filter(
      (edge) => visibleIds.has(edge.source) && visibleIds.has(edge.target),
    ),
  };

  return (
    <div className="grid min-w-0 xl:grid-cols-[225px_minmax(0,1fr)]">
      <aside className="border-b border-line p-4 xl:border-r xl:border-b-0">
        <h2 className="mb-3 text-sm font-semibold">Files</h2>
        <label className="field">
          Folder prefix
          <input
            value={directory}
            placeholder="src"
            onChange={(event) => {
              setDirectory(event.target.value);
              setCursor("");
            }}
          />
        </label>
        <div className="mt-3 grid max-h-60 gap-0.5 overflow-auto xl:max-h-[65dvh]">
          {inventory.data?.map((item) => (
            <button
              key={item.id}
              type="button"
              className="file-row"
              aria-pressed={file?.id === item.id}
              onClick={() => open(item)}
              title={item.path}
            >
              {item.path}
            </button>
          ))}
          {inventory.isPending && (
            <p className="text-sm text-muted">Loading files…</p>
          )}
          {inventory.data?.length === 0 && (
            <p className="text-sm text-muted">No indexed files match.</p>
          )}
        </div>
        <Issue error={inventory.error} />
        <div className="mt-3 flex gap-2">
          {cursor && (
            <button
              type="button"
              className="action"
              onClick={() => setCursor("")}
            >
              First page
            </button>
          )}
          {inventory.data?.length === 100 && (
            <button
              type="button"
              className="action"
              onClick={() => setCursor(inventory.data?.at(-1)?.path ?? "")}
            >
              Next
            </button>
          )}
        </div>
      </aside>
      <section className="min-w-0">
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3">
          <button
            type="button"
            className="action"
            aria-pressed={view === "graph"}
            onClick={() => setView("graph")}
          >
            Architecture
          </button>
          <button
            type="button"
            className="action"
            aria-pressed={view === "source"}
            onClick={() => setView("source")}
          >
            Source
          </button>
          <button
            type="button"
            className="action"
            aria-pressed={view === "search"}
            onClick={() => setView("search")}
          >
            Search
          </button>
          <button
            type="button"
            className="action"
            aria-pressed={view === "learn"}
            onClick={() => setView("learn")}
          >
            Learn
          </button>
          {view === "graph" && (
            <label className="flex items-center gap-2 text-xs text-muted">
              Show
              <select
                className="action"
                value={kind}
                onChange={(event) => setKind(event.target.value)}
              >
                <option value="">All node types</option>
                {[...new Set(graph.data?.nodes.map((item) => item.kind))].map(
                  (value) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ),
                )}
              </select>
            </label>
          )}
          {focus && view === "graph" && (
            <button
              type="button"
              className="action"
              onClick={() => {
                setFocus(undefined);
                setNode(undefined);
              }}
            >
              Reset graph
            </button>
          )}
        </div>
        <Issue error={resolve.error} />
        {view === "search" ? (
          <SearchPanel
            base={base}
            open={(path, line) => resolve.mutate({ path, line })}
          />
        ) : view === "learn" ? (
          <LearningPanel
            base={base}
            versionId={versionId}
            open={(path, line) => resolve.mutate({ path, line })}
          />
        ) : view === "source" ? (
          <div>
            {file ? (
              <div className="border-b border-line px-4 py-3">
                <h2 className="break-all font-mono text-sm">{file.path}</h2>
                {source.data && (
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted">
                    Lines {source.data.start_line}–{source.data.end_line} of{" "}
                    {source.data.total_lines}
                    <button
                      type="button"
                      className="action"
                      disabled={start <= 1}
                      onClick={() => setStart(Math.max(1, start - 200))}
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      className="action"
                      disabled={source.data.end_line >= source.data.total_lines}
                      onClick={() => setStart(source.data.end_line + 1)}
                    >
                      Next
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <p className="p-5 text-sm text-muted">
                Select an indexed file to read its source.
              </p>
            )}
            <Issue error={source.error} />
            {file && source.isPending && (
              <p className="p-5 text-sm text-muted">Loading source…</p>
            )}
            {source.data && (
              <pre className="max-h-[70dvh] overflow-auto p-4 text-xs leading-6">
                <code>
                  {source.data.text
                    .split("\n")
                    .map((line, index) => ({
                      line,
                      number: source.data.start_line + index,
                    }))
                    .map(({ line, number }) => (
                      <span className="block" key={number}>
                        <span
                          aria-hidden="true"
                          className="mr-4 inline-block w-10 select-none text-right text-muted"
                        >
                          {number}
                        </span>
                        {line}
                        {"\n"}
                      </span>
                    ))}
                </code>
              </pre>
            )}
          </div>
        ) : (
          <>
            {graph.isPending && (
              <p className="p-5 text-sm text-muted">Loading architecture…</p>
            )}
            <Issue error={graph.error} />
            {visibleGraph &&
              (nodes.length ? (
                <div className="h-[min(52dvh,520px)] min-h-72 border-b border-line bg-canvas">
                  <GraphCanvas
                    key={focus ?? "root"}
                    graph={visibleGraph}
                    selected={node?.id}
                    onNode={setNode}
                  />
                </div>
              ) : (
                <p className="p-5 text-sm text-muted">No graph nodes match.</p>
              ))}
            {graph.data?.truncated && (
              <p className="px-4 py-2 text-xs text-muted">
                This view is bounded. Focus a node to inspect its neighborhood.
              </p>
            )}
            <div className="grid gap-4 p-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
              <details className="min-w-0">
                <summary className="cursor-pointer text-sm font-semibold">
                  Graph nodes ({nodes.length})
                </summary>
                <div className="mt-2 grid max-h-56 overflow-auto">
                  {nodes.map((item) => (
                    <button
                      type="button"
                      className="file-row"
                      key={item.id}
                      onClick={() => setNode(item)}
                    >
                      {item.kind} / {item.label}
                    </button>
                  ))}
                </div>
              </details>
              {node && (
                <section className="min-w-0">
                  <h2 className="break-words text-sm font-semibold">
                    {node.label}
                  </h2>
                  <p className="mt-1 break-all font-mono text-xs text-muted">
                    {node.path ?? node.kind}{" "}
                    {node.start_line ? `· ${node.start_line}` : ""} ·{" "}
                    {node.provenance}
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <button
                      type="button"
                      className="action"
                      onClick={() => {
                        setKind("");
                        setFocus(node.id);
                      }}
                    >
                      Focus neighborhood
                    </button>
                    {node.path && (
                      <button
                        type="button"
                        className="action"
                        onClick={() =>
                          resolve.mutate({
                            path: node.path ?? "",
                            line: node.start_line ?? 1,
                          })
                        }
                      >
                        View source
                      </button>
                    )}
                  </div>
                  {graph.data?.edges
                    .filter(
                      (edge) =>
                        edge.source === node.id || edge.target === node.id,
                    )
                    .map((edge) => (
                      <button
                        key={edge.id}
                        type="button"
                        className="file-row mt-1 w-full"
                        onClick={() =>
                          resolve.mutate({
                            path: edge.path,
                            line: edge.start_line,
                          })
                        }
                      >
                        {edge.kind} · {edge.provenance} · {edge.path}:
                        {edge.start_line}
                      </button>
                    ))}
                </section>
              )}
            </div>
          </>
        )}
      </section>
    </div>
  );
}

"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useEffect, useRef, useState } from "react";
import {
  api,
  type Graph,
  type GraphNode,
  type SourceFile,
  type SourceSlice,
} from "./api";

import { Issue } from "./issue";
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

export function SourceExplorer({
  base,
  versionId,
  enabled,
}: {
  base: string;
  versionId: string;
  enabled: boolean;
}) {
  const [view, setView] = useState<"graph" | "source" | "search" | "learn">(
    "graph",
  );
  const [file, setFile] = useState<SourceFile>();
  const [start, setStart] = useState(1);
  const codeRef = useRef<HTMLElement>(null);
  const searchRef = useRef<HTMLDivElement>(null);
  const [focusSearch, setFocusSearch] = useState(false);
  const [sourceJump, setSourceJump] = useState<{
    fileId: string;
    line: number;
  }>();
  const [node, setNode] = useState<GraphNode>();
  const [focus, setFocus] = useState<string>();
  const [kind, setKind] = useState("");
  const [directory, setDirectory] = useState("");
  const [cursor, setCursor] = useState("");
  const inventory = useQuery({
    enabled,
    queryKey: [base, "files", directory, cursor],
    queryFn: () =>
      api<SourceFile[]>(
        `${base}/files?${new URLSearchParams({ prefix: directory, ...(cursor ? { after: cursor } : {}) })}`,
      ),
  });
  const graph = useQuery({
    enabled: enabled && view === "graph",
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
    onSuccess: ({ match, line }) => {
      open(match, line);
      setSourceJump({ fileId: match.id, line });
    },
  });

  const resolveRef = useRef(resolve);
  resolveRef.current = resolve;

  useEffect(() => {
    function navigate(event: Event) {
      const detail = (
        event as CustomEvent<
          | { path: string; line: number }
          | "practice"
          | "search"
          | "graph"
          | "source"
        >
      ).detail;
      if (detail === "source" || detail === "graph") {
        setView(detail);
        return;
      }
      if (detail === "practice") {
        setView("learn");
        return;
      }
      if (detail === "search") {
        setView("search");
        setFocusSearch(true);
        return;
      }
      const { path, line } = detail;
      resolveRef.current.mutate({ path, line });
    }
    window.addEventListener("understood:source", navigate);
    return () => window.removeEventListener("understood:source", navigate);
  }, []);

  useEffect(() => {
    if (!focusSearch || !enabled || view !== "search") return;
    const input = searchRef.current?.querySelector<HTMLInputElement>(
      "form input[required]",
    );
    input?.focus({ preventScroll: true });
    input?.scrollIntoView({ block: "center", behavior: "instant" });
    setFocusSearch(false);
  }, [enabled, focusSearch, view]);

  useEffect(() => {
    if (
      !sourceJump ||
      view !== "source" ||
      !source.data ||
      sourceJump.fileId !== file?.id ||
      sourceJump.line !== start
    )
      return;
    const code = codeRef.current;
    if (!code) return;
    code.focus({ preventScroll: true });
    code.scrollIntoView({ block: "start", behavior: "instant" });
    setSourceJump(undefined);
  }, [file?.id, source.data, sourceJump, start, view]);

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
    <div className="source-browser grid min-w-0 xl:grid-cols-[245px_minmax(0,1fr)]">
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
              <svg
                aria-hidden="true"
                width="16"
                height="16"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="1.6"
                fill="none"
              >
                <path d="M5 2h9l5 5v15H5zM14 2v6h5M9 13h6m-6 4h4" />
              </svg>
              <span className="truncate">{item.path}</span>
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
        <div className="grid grid-cols-2 items-center gap-2 border-b border-line p-3 sm:flex sm:flex-wrap">
          <button
            type="button"
            className="action"
            aria-pressed={view === "graph"}
            onClick={() => setView("graph")}
          >
            Dependencies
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
          <div ref={searchRef}>
            <SearchPanel
              base={base}
              open={(path, line) => resolve.mutate({ path, line })}
            />
          </div>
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
              <section
                ref={codeRef}
                tabIndex={-1}
                aria-label={`Source code, starting at line ${source.data.start_line}`}
                className="scroll-mt-4"
              >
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
              </section>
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

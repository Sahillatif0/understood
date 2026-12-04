"use client";

import {
  QueryClient,
  QueryClientProvider,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { type FormEvent, useEffect, useState } from "react";
import {
  api,
  type Graph,
  type GraphNode,
  type Handle,
  type Repository,
  type SourceFile,
  type SourceSlice,
  type Version,
} from "./api";
import { ChangeFeed, useChanges } from "./changes";
import { Knowledge, Reflection, useConcepts, useReviews } from "./knowledge";
import { LearningPanel } from "./learning-panel";
import { SearchPanel } from "./search-panel";
import { FeatureList, useProject } from "./understand";
import { V3Understanding } from "./v3-understand";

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
  const [selectedSnapshot, selectSnapshot] = useState<{
    repositoryId: string;
    versionId: string;
  }>();
  const [importOpen, setImportOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const settings = useQuery({
    queryKey: ["experience-settings"],
    queryFn: () =>
      api<{
        source_sharing: boolean;
        chat_model: string | null;
        embedding_model: string | null;
      }>("/experience/settings"),
    enabled: settingsOpen,
  });
  const [url, setUrl] = useState("");
  const [branch, setBranch] = useState("");
  const [localRoot, setLocalRoot] = useState("");
  const [localAuthorized, setLocalAuthorized] = useState(false);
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
      setImportOpen(false);
      setUrl("");
      setBranch("");
      return client.invalidateQueries({ queryKey: ["repositories"] });
    },
  });
  const localAccess = useQuery({
    queryKey: ["local-repository-access"],
    queryFn: () =>
      api<{ supported: boolean; approved_roots: string[] }>(
        "/local-repository-access",
      ),
    enabled:
      importOpen || (repositories.isSuccess && !repositories.data?.length),
  });
  const enqueueLocal = useMutation({
    mutationFn: () =>
      api<Handle>("/repositories/local", {
        method: "POST",
        body: JSON.stringify({ path: localRoot, authorized: localAuthorized }),
      }),
    onSuccess: (result) => {
      selectRepository(result.repository_id);
      setImportOpen(false);
      setLocalAuthorized(false);
      return client.invalidateQueries({ queryKey: ["repositories"] });
    },
  });
  const sharing = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      api(`/repositories/${id}/source-sharing`, {
        method: "PUT",
        body: JSON.stringify({ enabled, authorized: enabled }),
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["repositories"] }),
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
  const latestVersion = repository?.latest_version;
  const snapshots = useQuery({
    queryKey: ["worktree-snapshots", repository?.id, latestVersion?.id],
    queryFn: () =>
      api<Version[]>(`/repositories/${repository?.id}/versions?limit=200`),
    enabled: repository?.source_kind === "local" && !!latestVersion,
    placeholderData: (previous, query) =>
      query?.queryKey[1] === repository?.id ? previous : undefined,
  });
  const version =
    (selectedSnapshot?.repositoryId === repository?.id
      ? snapshots.data?.find((item) => item.id === selectedSnapshot?.versionId)
      : undefined) ?? latestVersion;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    enqueue.mutate();
  }

  return (
    <div className="mx-auto min-h-dvh max-w-[1440px]">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-line px-5 py-4 sm:px-9">
        <div className="flex items-center gap-3 font-semibold">
          <span
            aria-hidden="true"
            className="grid size-7 place-items-center rounded bg-accent font-mono text-ink"
          >
            u.
          </span>
          Understood
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {repository && (
            <select
              aria-label="Project"
              className="action"
              value={repository.id}
              onChange={(event) => {
                selectRepository(event.target.value);
                setImportOpen(false);
              }}
            >
              {repositories.data?.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.source_kind === "local"
                    ? item.name
                    : item.source_key.replace("github:", "")}
                </option>
              ))}
            </select>
          )}
          {repository && (
            <button
              type="button"
              className="action"
              onClick={() => setImportOpen(!importOpen)}
            >
              {importOpen ? "Close import" : "Import project"}
            </button>
          )}
          {repository && (
            <details
              className="relative"
              onToggle={(event) => setSettingsOpen(event.currentTarget.open)}
            >
              <summary className="action cursor-pointer">Settings</summary>
              <div className="absolute right-0 z-10 mt-2 w-60 space-y-3 rounded-lg border border-line bg-panel p-4 text-sm">
                <p className="text-muted">
                  Configure the provider in the project’s .env file and restart
                  the API.
                </p>
                <Issue error={settings.error} />
                {settings.data && (
                  <div className="space-y-1 break-all text-xs">
                    <p>
                      Source sharing ·{" "}
                      {settings.data.source_sharing ? "Enabled" : "Off"}
                    </p>
                    <p>Chat · {settings.data.chat_model ?? "Unconfigured"}</p>
                    <p>
                      Embeddings ·{" "}
                      {settings.data.embedding_model ?? "Unconfigured"}
                    </p>
                  </div>
                )}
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
                          "Delete this project and its indexed revisions?",
                        )
                      )
                        remove.mutate(repository.id);
                    }}
                  >
                    Delete project
                  </button>
                </div>
                {repository.source_kind === "local" && (
                  <div className="space-y-2">
                    <p>
                      External source sharing ·{" "}
                      {repository.allow_remote_source ? "Enabled" : "Off"}
                    </p>
                    <button
                      type="button"
                      className="action"
                      disabled={sharing.isPending}
                      onClick={() => {
                        const enabled = !repository.allow_remote_source;
                        if (
                          !enabled ||
                          window.confirm(
                            "Allow this repository's source to be sent to configured external model and embedding providers?",
                          )
                        )
                          sharing.mutate({ id: repository.id, enabled });
                      }}
                    >
                      {repository.allow_remote_source
                        ? "Disable source sharing"
                        : "Allow source sharing"}
                    </button>
                    <Issue error={sharing.error} />
                  </div>
                )}
                <Issue error={refresh.error ?? remove.error} />
              </div>
            </details>
          )}
        </div>
      </header>
      <main>
        {repositories.isPending && (
          <p className="px-6 py-10 text-muted" role="status">
            Loading projects…
          </p>
        )}
        {repositories.isError && (
          <div className="p-6">
            <Issue error={repositories.error} />
            <button
              type="button"
              className="action mt-3"
              onClick={() => repositories.refetch()}
            >
              Retry
            </button>
          </div>
        )}
        {(importOpen || (repositories.isSuccess && !repository)) && (
          <section className="mx-auto max-w-3xl px-6 py-12">
            <h1 className="text-3xl font-semibold tracking-tight">
              You built it. Now understand it.
            </h1>
            <p className="mt-3 max-w-xl leading-7 text-muted">
              Import a public GitHub project to get a plain-language briefing
              and guided walkthroughs linked to its source.
            </p>
            <form onSubmit={submit} className="mt-7 grid max-w-lg gap-4">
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
                Branch (optional)
                <input
                  placeholder="Default branch"
                  value={branch}
                  onChange={(event) => setBranch(event.target.value)}
                />
              </label>
              <button
                type="submit"
                className="action primary justify-self-start"
                disabled={enqueue.isPending}
              >
                {enqueue.isPending ? "Importing…" : "Import repository"}
              </button>
              <Issue error={enqueue.error} />
            </form>
            <section className="mt-10 max-w-lg space-y-3 border-t border-line pt-6">
              <h2 className="text-xl font-semibold">Local repository</h2>
              {localAccess.data?.supported === false ? (
                <p className="text-muted">
                  Safe local repository access is unavailable on this platform.
                </p>
              ) : localAccess.data?.approved_roots.length ? (
                <form
                  className="grid gap-3"
                  onSubmit={(event) => {
                    event.preventDefault();
                    enqueueLocal.mutate();
                  }}
                >
                  <label className="field">
                    Approved repository
                    <select
                      required
                      value={localRoot}
                      onChange={(event) => setLocalRoot(event.target.value)}
                    >
                      <option value="">Select a repository</option>
                      {localAccess.data.approved_roots.map((root) => (
                        <option key={root} value={root}>
                          {root}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="flex gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={localAuthorized}
                      onChange={(event) =>
                        setLocalAuthorized(event.target.checked)
                      }
                    />
                    I authorize Understood to read this repository. External
                    source sharing is a separate setting.
                  </label>
                  <button
                    type="submit"
                    className="action primary justify-self-start"
                    disabled={
                      !localRoot || !localAuthorized || enqueueLocal.isPending
                    }
                  >
                    {enqueueLocal.isPending
                      ? "Registering…"
                      : "Register local repository"}
                  </button>
                  <Issue error={enqueueLocal.error} />
                </form>
              ) : (
                <p className="text-muted">
                  Configure approved local repository roots before registering
                  one.
                </p>
              )}
              <Issue error={localAccess.error} />
            </section>
          </section>
        )}
        {repository && !importOpen && (
          <div>
            {repository.source_kind === "local" && (
              <div className="border-b border-line px-6 py-3 text-sm text-muted space-y-2">
                <p>Local repository · {repository.local_path}</p>
                <p>
                  Branch · {latestVersion?.branch ?? "detached"} · HEAD ·{" "}
                  {latestVersion?.commit_sha.slice(0, 10) ?? "not indexed"}
                </p>
                <p>
                  Indexed worktree ·{" "}
                  {latestVersion?.snapshot_hash?.slice(0, 12) ?? "not indexed"}{" "}
                  · {latestVersion?.worktree_changes?.length ?? 0} recorded
                  changes
                </p>
                {snapshots.data && snapshots.data.length > 1 && (
                  <label className="flex flex-wrap items-center gap-2">
                    View snapshot
                    <select
                      className="action"
                      value={
                        version?.id === latestVersion?.id ? "" : version?.id
                      }
                      onChange={(event) =>
                        selectSnapshot(
                          event.target.value
                            ? {
                                repositoryId: repository.id,
                                versionId: event.target.value,
                              }
                            : undefined,
                        )
                      }
                    >
                      <option value="">Latest indexed snapshot</option>
                      {snapshots.data
                        .filter((item) => item.id !== latestVersion?.id)
                        .sort((a, b) =>
                          b.published_at.localeCompare(a.published_at),
                        )
                        .map((item) => (
                          <option key={item.id} value={item.id}>
                            {item.branch ?? "detached"} ·{" "}
                            {(item.snapshot_hash ?? item.commit_sha).slice(
                              0,
                              12,
                            )}
                          </option>
                        ))}
                    </select>
                  </label>
                )}
                <Issue error={snapshots.error} />
                {repository.latest_job?.indexing_metrics && (
                  <p>
                    {repository.latest_job.indexing_metrics.files} files ·{" "}
                    {repository.latest_job.indexing_metrics.parsed} parsed ·{" "}
                    {repository.latest_job.indexing_metrics.reused} reused
                  </p>
                )}
                {latestVersion?.change_inventory && (
                  <p>
                    Since the prior snapshot ·{" "}
                    {latestVersion.change_inventory.files.added.length} added ·{" "}
                    {latestVersion.change_inventory.files.modified.length}{" "}
                    modified ·{" "}
                    {latestVersion.change_inventory.files.removed.length}{" "}
                    removed
                  </p>
                )}
                {latestVersion?.change_inventory?.previous_version_id &&
                  latestVersion.change_inventory.files.added.length +
                    latestVersion.change_inventory.files.modified.length +
                    latestVersion.change_inventory.files.removed.length >
                    0 && (
                    <p role="status">
                      Source changed since the previous snapshot. Earlier
                      explanations require matching evidence before reuse;
                      otherwise generate them again.
                    </p>
                  )}
                <p>
                  Source changes after the last refresh are not reflected until
                  indexing completes.
                </p>
                <p>
                  Generated explanations are scoped to their indexed snapshot;
                  generate updated explanations when needed.
                </p>
                <button
                  type="button"
                  className="action"
                  disabled={refresh.isPending}
                  onClick={() => refresh.mutate(repository.id)}
                >
                  Refresh worktree
                </button>
                <Issue error={refresh.error} />
              </div>
            )}
            {repository.latest_job &&
              repository.latest_job.status !== "succeeded" && (
                <div
                  className="border-b border-line px-6 py-2 text-sm text-muted"
                  role="status"
                >
                  {repository.latest_job.error_message ??
                    "Indexing project · " +
                      repository.latest_job.stage.replaceAll("_", " ")}
                </div>
              )}
            {version ? (
              <ProjectExperience
                key={version.id}
                repository={repository}
                version={version}
              />
            ) : (
              <p className="mx-auto max-w-3xl p-8 text-muted">
                Your briefing will appear after the first revision is indexed.
              </p>
            )}
          </div>
        )}
      </main>
    </div>
  );
}

const navigation = ["Today", "Understand", "Changes", "Knowledge"] as const;

function ProjectExperience({
  repository,
  version,
}: {
  repository: Repository;
  version: Version;
}) {
  const [tab, setTab] = useState<(typeof navigation)[number]>("Today");
  const [feature, setFeature] = useState<string>();
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const base = `/repositories/${repository.id}/versions/${version.id}`;
  const project = useProject(base, tab === "Today" || tab === "Changes");
  const recent = useChanges(
    base,
    "",
    "",
    tab === "Today" && !!project.data && repository.source_kind !== "local",
  );
  const concepts = useConcepts(base);
  const reviews = useReviews();
  const due = reviews.data?.items.filter(
    (item) =>
      item.due &&
      concepts.data?.concepts.some((concept) => concept.id === item.concept_id),
  );
  const changed = recent.data?.groups.flatMap((group) => group.features) ?? [];
  function showAdvanced(detail: { path: string; line: number } | "practice") {
    const panel = document.getElementById("advanced");
    panel?.setAttribute("open", "");
    window.dispatchEvent(new CustomEvent("understood:source", { detail }));
    panel?.scrollIntoView({ block: "start" });
  }
  const open = (id?: string) => {
    setFeature(id);
    setTab("Understand");
  };
  return (
    <>
      <nav
        aria-label="Project navigation"
        className="flex flex-wrap gap-2 border-b border-line px-5 sm:px-9"
      >
        {navigation.map((item) => (
          <button
            key={item}
            type="button"
            aria-current={tab === item ? "page" : undefined}
            onClick={() => setTab(item)}
            className={
              tab === item
                ? "border-b-2 border-accent px-3 py-3 text-sm text-accent"
                : "px-3 py-3 text-sm text-muted hover:text-white"
            }
          >
            {item}
          </button>
        ))}
      </nav>
      <article className="mx-auto max-w-4xl px-6 py-10 sm:px-10 sm:py-14">
        <p className="mb-2 font-mono text-xs text-muted">
          {repository.name} ·{" "}
          {(version.snapshot_hash ?? version.commit_sha).slice(0, 12)}
        </p>
        <h1 className="mb-8 text-4xl font-semibold tracking-tight">{tab}</h1>
        {tab === "Knowledge" && (
          <Knowledge
            base={base}
            open={(path, line) => showAdvanced({ path, line })}
            practice={() => showAdvanced("practice")}
          />
        )}
        {tab === "Changes" && (
          <ChangeFeed
            base={base}
            project={project.data}
            select={open}
            reflect={(evidence, title) => (
              <Reflection
                title={title}
                hint={`Read the indexed excerpt at ${evidence.path}:${evidence.start}.`}
                explanation={`Compare your description with lines ${evidence.start}–${evidence.end} and the GitHub diff. The excerpt shows the updated implementation.`}
              />
            )}
          />
        )}
        {tab === "Understand" && (
          <V3Understanding
            base={base}
            feature={feature}
            select={open}
            open={(path, line) => showAdvanced({ path, line })}
            legacy={project.data}
          />
        )}
        {tab === "Today" && (
          <>
            {project.isPending && (
              <p className="text-muted" role="status">
                Preparing your project briefing…
              </p>
            )}
            <Issue error={project.error} />
            {project.error && (
              <button
                type="button"
                className="action mt-3"
                onClick={() => project.refetch()}
              >
                Retry briefing
              </button>
            )}
            {project.data && (
              <div className="space-y-8">
                <p className="max-w-prose text-lg leading-8">
                  {project.data.overview}
                </p>
                <p className="text-xs text-muted">
                  {project.data.mode === "generated"
                    ? "AI-generated explanation"
                    : "Source-based fallback"}
                  {project.data.generation_error &&
                    ` · ${project.data.generation_error}`}
                </p>
                {recent.data && (
                  <section className="border-t border-line pt-5">
                    <h2 className="mb-2 text-xl font-semibold">
                      Recent development
                    </h2>
                    <p className="max-w-prose leading-7 text-muted">
                      {recent.data.summary}
                    </p>
                    <p className="mt-2 text-xs text-muted">
                      {recent.data.mode === "generated"
                        ? "AI-generated briefing"
                        : "Source-based fallback"}
                      {recent.data.generation_error &&
                        ` · ${recent.data.generation_error}`}
                    </p>
                    <button
                      type="button"
                      className="action mt-3"
                      onClick={() => setTab("Changes")}
                    >
                      Read the change briefing
                    </button>
                  </section>
                )}
                <section>
                  <h2 className="mb-3 text-xl font-semibold">
                    Worth understanding
                  </h2>
                  <FeatureList
                    project={{
                      ...project.data,
                      features: [...project.data.features]
                        .sort((left, right) => {
                          return (
                            Number(changed.includes(right.id)) -
                            Number(changed.includes(left.id))
                          );
                        })
                        .slice(0, 3),
                    }}
                    select={open}
                  />
                </section>
                {!!concepts.data?.concepts.length && (
                  <section className="border-t border-line pt-5">
                    <h2 className="font-semibold">Concepts in this project</h2>
                    <p className="mt-2 text-sm text-muted">
                      {concepts.data.concepts
                        .slice(0, 5)
                        .map((item) => item.name)
                        .join(" · ")}
                    </p>
                    {!!due?.length && (
                      <p className="mt-2 text-sm">
                        Review suggested ·{" "}
                        {due.map((item) => item.concept_name).join(", ")}
                      </p>
                    )}
                    <button
                      type="button"
                      className="action mt-3"
                      onClick={() => setTab("Knowledge")}
                    >
                      Explore concepts
                    </button>
                  </section>
                )}
                <button type="button" className="action" onClick={() => open()}>
                  Explore the project
                </button>
              </div>
            )}
          </>
        )}
      </article>
      <details
        id="advanced"
        className="border-y border-line"
        onToggle={(event) => setAdvancedOpen(event.currentTarget.open)}
      >
        <summary className="cursor-pointer px-6 py-4 text-sm text-muted">
          Advanced · files, dependency graph and search
        </summary>
        <AdvancedExplorer
          base={base}
          versionId={version.id}
          enabled={advancedOpen}
        />
      </details>
    </>
  );
}
function Issue({ error }: { error: Error | null }) {
  return error ? (
    <p className="text-sm text-warn" role="alert">
      {error.message}
    </p>
  ) : null;
}

function AdvancedExplorer({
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
    onSuccess: ({ match, line }) => open(match, line),
  });

  useEffect(() => {
    function navigate(event: Event) {
      const detail = (
        event as CustomEvent<{ path: string; line: number } | "practice">
      ).detail;
      if (detail === "practice") {
        setView("learn");
        return;
      }
      const { path, line } = detail;
      resolve.mutate({ path, line });
    }
    window.addEventListener("understood:source", navigate);
    return () => window.removeEventListener("understood:source", navigate);
  }, [resolve]);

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

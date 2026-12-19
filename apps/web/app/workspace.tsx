"use client";

import {
  QueryClient,
  QueryClientProvider,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import dynamic from "next/dynamic";
import {
  type FormEvent,
  type ReactNode,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  allPages,
  api,
  type Graph,
  type GraphNode,
  type Handle,
  type Repository,
  revisionLabel,
  type SourceFile,
  type SourceSlice,
  type Version,
} from "./api";
import { ruleKey } from "./behavior-rules";
import { BehaviorWatch, type WatchSeed } from "./behavior-watch";
import { CodeDrawer } from "./code-drawer";
import { CodebaseQA, storageKey } from "./codebase-qa";
import { type LessonFocus, useLearningActivity } from "./contextual-lesson";
import { DepthProvider, useDepth } from "./depth-context";
import { DevelopmentBrief, useDevelopment } from "./development";
import { GuideCommands, GuideIcon } from "./field-guide";
import { Knowledge } from "./knowledge";
import { LearningPanel } from "./learning-panel";
import { CapabilityMap } from "./navigation-observations";
import { PersonalTeacher } from "./personal-teacher";
import { SearchPanel } from "./search-panel";
import { SourcePreview } from "./source-preview";
import { SystemOverview } from "./system-overview";
import {
  type Depth,
  DepthSelect,
  type FilterLesson,
  FilterStory,
  filterSummary,
  lessonFinished,
  readTeaching,
  saveTeaching,
  type TeachingCitation,
} from "./teaching";
import { V3Understanding } from "./v3-understand";
import { FeaturedCodeLesson } from "./visual-decision";

const GraphCanvas = dynamic(
  () => import("./graph-canvas").then((module) => module.GraphCanvas),
  {
    loading: () => (
      <p className="p-6 text-sm text-muted">Loading graph canvas…</p>
    ),
  },
);

function projectDisplayName(repository: Repository) {
  return repository.source_key ===
    "github:gothinkster/react-redux-realworld-example-app"
    ? "Conduit"
    : repository.name;
}

export function Workspace() {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: { queries: { staleTime: 5_000, retry: false } },
      }),
  );
  return (
    <QueryClientProvider client={client}>
      <DepthProvider>
        <Explorer />
      </DepthProvider>
    </QueryClientProvider>
  );
}

function Explorer() {
  const client = useQueryClient();
  const [tab, setTab] = useState<(typeof navigation)[number]>("Today");
  const [selectedId, selectRepository] = useState<string>();
  const [selectedSnapshot, selectSnapshot] = useState<{
    repositoryId: string;
    versionId: string;
    capability?: string;
    lesson?: LessonFocus;
  }>();
  const [menuOpen, setMenuOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [watchSeed, setWatchSeed] = useState<WatchSeed>();
  const { depth: defaultDepth, setDepth: setDefaultDepth } = useDepth();
  const [atlasView, setAtlasView] = useState<AtlasView>("ask");
  const [routeReady, setRouteReady] = useState(false);
  const [destination, setDestination] = useState<
    "heading" | "search" | "ask"
  >();
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const repoParam = params.get("repo");
    const tabParam = params.get("tab") as (typeof navigation)[number] | null;
    if (repoParam) selectRepository(repoParam);
    if (tabParam && navigation.includes(tabParam)) setTab(tabParam);
    const view = params.get("atlas");
    // A legacy ?tab=Today link (without atlas) opens Features & Flows.
    if (!tabParam || tabParam === "Today") {
      if (
        view === "features" ||
        view === "briefing" ||
        view === "ask" ||
        view === "system"
      )
        setAtlasView(view);
      else if (tabParam === "Today" && !view) setAtlasView("features");
    }
    setRouteReady(true);
  }, []);
  const settings = useQuery({
    queryKey: ["experience-settings"],
    queryFn: () =>
      api<{
        source_sharing: boolean;
        chat_model: string | null;
        embedding_model: string | null;
        api_version?: string;
      }>("/experience/settings"),
    staleTime: 60_000,
  });
  const [url, setUrl] = useState("");
  const [branch, setBranch] = useState("");
  const [localRoot, setLocalRoot] = useState("");
  const [localAuthorized, setLocalAuthorized] = useState(false);
  const repositories = useQuery({
    queryKey: ["repositories"],
    queryFn: ({ signal }) => allPages<Repository>("/repositories", signal),
    refetchInterval: (query) =>
      query.state.data?.some(
        (item) =>
          item.latest_job?.status === "queued" ||
          item.latest_job?.status === "running",
      )
        ? 1800
        : false,
  });
  function openRepository(
    id: string,
    page: (typeof navigation)[number] = "Today",
  ) {
    setMenuOpen(false);
    selectRepository(id);
    selectSnapshot(undefined);
    setImportOpen(false);
    setAtlasView("ask");
    setWatchSeed(undefined);
    setTab(page);
  }

  const enqueue = useMutation({
    mutationFn: () =>
      api<Handle>("/repositories", {
        method: "POST",
        body: JSON.stringify({
          url: url.trim(),
          branch: branch.trim() || null,
        }),
      }),
    onSuccess: async (result) => {
      await client.invalidateQueries({ queryKey: ["repositories"] });
      openRepository(result.repository_id);
      setUrl("");
      setBranch("");
    },
  });
  const demo = useMutation({
    mutationFn: () => api<Handle>("/repositories/demo", { method: "POST" }),
    onSuccess: async (result) => {
      await client.invalidateQueries({ queryKey: ["repositories"] });
      openRepository(result.repository_id, "Watch");
      setDestination("heading");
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
    onSuccess: async (result) => {
      await client.invalidateQueries({ queryKey: ["repositories"] });
      openRepository(result.repository_id);
      setLocalAuthorized(false);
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
  const [requestedRefresh, setRequestedRefresh] = useState<{
    jobId: string;
    previousVersionId?: string;
  }>();
  const refresh = useMutation({
    mutationFn: (id: string) =>
      api<Handle>(`/repositories/${id}/reindex`, { method: "POST" }),
    onMutate: (id) =>
      client
        .getQueryData<Repository[]>(["repositories"])
        ?.find((item) => item.id === id)?.latest_version?.id,
    onSuccess: (result, _id, previousVersionId) => {
      setRequestedRefresh({ jobId: result.job_id, previousVersionId });
      return client.invalidateQueries({ queryKey: ["repositories"] });
    },
  });
  const [cleanupError, setCleanupError] = useState("");
  const remove = useMutation({
    mutationFn: (id: string) =>
      api<void>(`/repositories/${id}`, { method: "DELETE" }),
    onSuccess: (_, id) => {
      setCleanupError("");
      for (const key of [ruleKey(id), storageKey(id)]) {
        try {
          window.localStorage.removeItem(key);
        } catch {
          setCleanupError(
            "Project deleted. Browser storage was blocked. Clear site data to remove saved lessons and rule excerpts.",
          );
        }
      }
      client.removeQueries({
        predicate: ({ queryKey }) =>
          queryKey.some(
            (part) =>
              typeof part === "string" &&
              (part === id || part.startsWith(`/repositories/${id}/`)),
          ),
      });
      selectRepository(undefined);
      return client.invalidateQueries({ queryKey: ["repositories"] });
    },
  });
  const repository = selectedId
    ? repositories.data?.find((item) => item.id === selectedId)
    : repositories.data?.[0];
  // Wait for both URL restoration (including DepthProvider) and a real project.
  // selectedId is optional, so serialize the repository actually being shown.
  const repositoryId = repository?.id;
  useEffect(() => {
    if (!routeReady || !repositoryId) return;
    const next = new URL(window.location.href);
    next.searchParams.set("repo", repositoryId);
    next.searchParams.set("tab", tab);
    next.searchParams.set("depth", defaultDepth);
    if (tab === "Today" && atlasView !== "features")
      next.searchParams.set("atlas", atlasView);
    else next.searchParams.delete("atlas");
    if (next.href !== window.location.href)
      window.history.replaceState(null, "", next);
  }, [routeReady, repositoryId, tab, defaultDepth, atlasView]);
  const latestVersion = repository?.latest_version;
  const snapshots = useQuery({
    queryKey: ["worktree-snapshots", repository?.id, latestVersion?.id],
    queryFn: ({ signal }) =>
      allPages<Version>(`/repositories/${repository?.id}/versions`, signal),
    enabled: !!latestVersion,
    placeholderData: (previous, query) =>
      query?.queryKey[1] === repository?.id ? previous : undefined,
  });
  const version =
    (selectedSnapshot?.repositoryId === repository?.id
      ? snapshots.data?.find((item) => item.id === selectedSnapshot?.versionId)
      : undefined) ?? latestVersion;
  const job = repository?.latest_job;
  const unchanged =
    job?.status === "succeeded" &&
    job.id === requestedRefresh?.jobId &&
    job.version_id === requestedRefresh.previousVersionId;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    enqueue.mutate();
  }
  const activePage = tab === "Today" && atlasView === "ask" ? "Ask" : tab;
  function openPage(item: (typeof pageLinks)[number]) {
    setMenuOpen(false);
    setImportOpen(false);
    if (item === "Today" || item === "Ask")
      setAtlasView(item === "Ask" ? "ask" : "features");
    setTab(item === "Ask" ? "Today" : item);
    setDestination(item === "Ask" ? "ask" : "heading");
  }

  useEffect(() => {
    if (tab) window.scrollTo({ top: 0, behavior: "instant" });
  }, [tab]);
  useEffect(() => {
    if (!destination) return;
    // Commands can also close Import, so wait until the workspace has mounted.
    if (destination === "search") {
      document.getElementById("advanced")?.setAttribute("open", "");
      window.dispatchEvent(
        new CustomEvent("understood:source", { detail: "search" }),
      );
    } else if (destination === "ask") {
      const prompt =
        document.querySelector<HTMLElement>(
          "#atlas-panel-ask form :is(input, textarea)",
        ) ?? document.getElementById("atlas-tab-ask");
      // A repeated shortcut can start inside Saved Lessons. Activate its
      // sibling through the tab's own handler, preserving the existing draft.
      const hiddenPanel = prompt?.closest('[role="tabpanel"][hidden]');
      const owner = hiddenPanel?.getAttribute("aria-labelledby");
      if (owner) document.getElementById(owner)?.click();
      requestAnimationFrame(() => {
        prompt?.focus({ preventScroll: true });
        prompt?.scrollIntoView({ block: "center", behavior: "instant" });
      });
    } else {
      const main = document.getElementById("guide-main");
      const heading = main?.querySelector<HTMLElement>("h1[tabindex]");
      (heading ?? main)?.focus({ preventScroll: true });
      window.scrollTo({ top: 0, behavior: "instant" });
    }
    setDestination(undefined);
  }, [destination]);

  return (
    <div
      className="field-guide fg-workspace"
      data-tab={tab.toLowerCase()}
      data-theme="light"
    >
      <a className="fg-skip" href="#guide-main">
        Skip to content
      </a>
      <header className="fg-header">
        <div className="fg-brand">
          <svg viewBox="0 0 32 32" aria-hidden="true">
            <path
              fill="currentColor"
              d="M2 4h7v13a7 7 0 0 0 14 0V4h7v13a14 14 0 0 1-28 0Z"
            />
            <path fill="currentColor" opacity=".48" d="M12 5h8v7h-8z" />
          </svg>
          Understood<span aria-hidden="true">.</span>
        </div>
        <p className="fg-header-tagline">Read the code. Review what changed.</p>
        {version && !importOpen && (
          <>
            <button
              type="button"
              className="guide-menu action"
              aria-expanded={menuOpen}
              aria-controls="guide-nav"
              onClick={() => setMenuOpen(!menuOpen)}
            >
              Menu
            </button>
            <nav
              id="guide-nav"
              aria-label="Project navigation"
              className="fg-navigation"
              data-expanded={menuOpen}
            >
              {repository && (
                <span className="fg-project-rail-title">
                  {projectDisplayName(repository)}
                </span>
              )}
              {pageLinks.map((item) => (
                <button
                  key={item}
                  type="button"
                  aria-current={activePage === item ? "page" : undefined}
                  onClick={() => openPage(item)}
                  className="fg-nav-item"
                >
                  {item === "Ask" ? (
                    <svg
                      aria-hidden="true"
                      fill="none"
                      stroke="currentColor"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth="1.55"
                      viewBox="0 0 24 24"
                    >
                      <path d="M20 15a3 3 0 0 1-3 3H9l-5 4V6a3 3 0 0 1 3-3h10a3 3 0 0 1 3 3ZM8 8h8m-8 5h5" />
                    </svg>
                  ) : item === "Watch" ? (
                    <svg
                      aria-hidden="true"
                      fill="none"
                      stroke="currentColor"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth="1.55"
                      viewBox="0 0 24 24"
                    >
                      <path d="M4 5h16v14H4zM8 10h4m-4 5h3m3-2 2 2 3-4" />
                    </svg>
                  ) : (
                    <GuideIcon name={item} />
                  )}
                  {pageLabels[item]}
                </button>
              ))}
            </nav>
          </>
        )}
        <div className="fg-header-tools">
          {repository && (
            <label className="fg-project-picker">
              <GuideIcon name="Understand" />
              <select
                aria-label="Project"
                className="action"
                value={repository.id}
                onChange={(event) => openRepository(event.target.value)}
              >
                {repositories.data?.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.source_kind !== "github"
                      ? item.name
                      : item.source_key.replace("github:", "")}
                  </option>
                ))}
              </select>
              <span>Current project</span>
            </label>
          )}
          <GuideCommands
            commands={[
              ...(version
                ? pageLinks.map((item) => ({
                    label: pageLabels[item],
                    action: () => openPage(item),
                  }))
                : []),
              ...(version
                ? [
                    {
                      label: "Search indexed source",
                      action: () => {
                        setImportOpen(false);
                        setMenuOpen(false);
                        setDestination("search");
                      },
                    },
                  ]
                : []),
              { label: "Import project", action: () => setImportOpen(true) },
            ]}
          />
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
            <details className="fg-workspace-settings relative">
              <summary className="action cursor-pointer">Settings</summary>
              <div className="absolute right-0 z-10 mt-2 w-60 space-y-3 rounded-lg border border-line bg-panel p-4 text-sm">
                <p className="text-muted">
                  Configure the provider in the project’s .env file and restart
                  the API.
                </p>
                <Issue error={settings.error} />
                <DepthSelect
                  value={defaultDepth}
                  label="Default explanation depth"
                  change={(value) => {
                    setDefaultDepth(value);
                    saveTeaching("understood:default-depth", value);
                  }}
                />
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
                  {repository.source_kind !== "demo" && (
                    <button
                      type="button"
                      className="action"
                      disabled={refresh.isPending}
                      onClick={() => refresh.mutate(repository.id)}
                    >
                      Re-index
                    </button>
                  )}
                  <button
                    type="button"
                    className="action"
                    disabled={remove.isPending}
                    onClick={() => {
                      if (
                        window.confirm(
                          "Delete this project, all indexed revisions, and its saved lessons and rules in this browser?",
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
      <main id="guide-main" tabIndex={-1}>
        {cleanupError && <p role="alert">{cleanupError}</p>}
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
        {selectedId && repositories.isSuccess && !repository && !importOpen && (
          <section className="p-6 space-y-3">
            <h1 tabIndex={-1}>Project unavailable</h1>
            <p role="alert">
              This project may have been deleted or the link belongs to another
              workspace.
            </p>
            <button
              type="button"
              className="action"
              onClick={() => {
                const url = new URL(window.location.href);
                url.searchParams.delete("repo");
                window.history.replaceState(null, "", url);
                selectRepository(undefined);
              }}
            >
              Return to workspace
            </button>
          </section>
        )}
        {(importOpen ||
          (repositories.isSuccess && !repository && !selectedId)) && (
          <section
            className="fg-import-panel welcome-workbench"
            aria-label="Add a project"
          >
            <header className="welcome-intro">
              <p className="workbench-eyebrow">Developer workspace</p>
              <h1 tabIndex={-1}>Understand a new project.</h1>
              <p>
                Find the code behind a behavior. Save what matters, then review
                what changes.
              </p>
            </header>
            <div className="welcome-grid">
              <section
                className="welcome-demo"
                aria-labelledby="welcome-demo-heading"
              >
                <p className="workbench-eyebrow">Built-in demo</p>
                <h2 id="welcome-demo-heading">Two rules. One real change.</h2>
                <p>
                  Follow a booking update from the old code to the new rule.
                </p>
                <div className="welcome-example">
                  <div className="welcome-example-row">
                    <span>Booking cutoff</span>
                    <strong>60 → 30 min</strong>
                  </div>
                  <div className="welcome-example-row">
                    <span>Party-size limit</span>
                    <strong>Still 6</strong>
                  </div>
                </div>
                <button
                  type="button"
                  className="action welcome-demo-action"
                  disabled={demo.isPending}
                  onClick={() => demo.mutate()}
                >
                  {demo.isPending ? "Opening demo…" : "Open booking rules demo"}
                </button>
                <p className="welcome-demo-note">
                  No login, repository access, or model key.
                </p>
                <Issue error={demo.error} />
              </section>
              <section
                className="welcome-import"
                aria-labelledby="welcome-import-heading"
              >
                <p className="workbench-eyebrow">Your code</p>
                <h2 id="welcome-import-heading">Import a repository</h2>
                <p className="text-sm text-muted">
                  Start with a public GitHub repository or an approved local
                  working tree.
                </p>
                <form onSubmit={submit} className="welcome-import-fields">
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
                    className="action welcome-import-action"
                    disabled={enqueue.isPending}
                  >
                    {enqueue.isPending ? "Importing…" : "Import repository"}
                  </button>
                  <Issue error={enqueue.error} />
                </form>
                <details
                  className="welcome-local"
                  open={
                    localAccess.data?.approved_roots.length ? true : undefined
                  }
                >
                  <summary>Use a local repository</summary>
                  <div className="space-y-3 pt-3">
                    {localAccess.data?.supported === false ? (
                      <p className="text-muted">
                        Safe local repository access is unavailable on this
                        platform.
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
                            onChange={(event) =>
                              setLocalRoot(event.target.value)
                            }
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
                          I authorize Understood to read this repository.
                          External source sharing is a separate setting.
                        </label>
                        <button
                          type="submit"
                          className="action primary justify-self-start"
                          disabled={
                            !localRoot ||
                            !localAuthorized ||
                            enqueueLocal.isPending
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
                        Configure approved local repository roots before
                        registering one.
                      </p>
                    )}
                    <Issue error={localAccess.error} />
                  </div>
                </details>
              </section>
            </div>
          </section>
        )}
        {repository && !importOpen && (
          <div>
            {(repository.source_kind === "local" ||
              (snapshots.data?.length ?? 0) > 1) && (
              <details className="fg-worktree text-sm text-muted space-y-2">
                <summary>
                  Latest index ·{" "}
                  {latestVersion
                    ? revisionLabel(latestVersion, true)
                    : "Not indexed"}
                </summary>
                {repository.source_kind === "local" && (
                  <>
                    <p>Local repository · {repository.local_path}</p>
                    <p>
                      Branch · {latestVersion?.branch ?? "detached"} · HEAD ·{" "}
                      {latestVersion?.commit_sha.slice(0, 10) ?? "not indexed"}
                    </p>
                    <p>
                      Indexed worktree ·{" "}
                      {latestVersion?.snapshot_hash?.slice(0, 12) ??
                        "not indexed"}{" "}
                      · {latestVersion?.worktree_changes?.length ?? 0} recorded
                      changes
                    </p>
                  </>
                )}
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
                      <option value="">
                        Latest ·{" "}
                        {latestVersion && revisionLabel(latestVersion, true)}
                      </option>
                      {snapshots.data
                        .filter((item) => item.id !== latestVersion?.id)
                        .sort((a, b) =>
                          b.published_at.localeCompare(a.published_at),
                        )
                        .map((item) => (
                          <option key={item.id} value={item.id}>
                            {revisionLabel(item, true)}
                          </option>
                        ))}
                    </select>
                  </label>
                )}
                <Issue error={snapshots.error} />
                {repository.source_kind === "local" && (
                  <>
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
                        {latestVersion.change_inventory.files.added.length}{" "}
                        added ·{" "}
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
                      Source changes after the last refresh are not reflected
                      until indexing completes.
                    </p>
                    <p>
                      Generated explanations are scoped to their indexed
                      snapshot; generate updated explanations when needed.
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
                  </>
                )}
              </details>
            )}
            {job && (tab !== "Watch" || job.status !== "succeeded") && (
              <div className="fg-index-status text-sm text-muted" role="status">
                {job.status === "queued"
                  ? "Index queued. Waiting for a worker."
                  : job.status === "running"
                    ? `Indexing · ${job.stage.replaceAll("_", " ")}.`
                    : job.status === "failed"
                      ? `Indexing failed. ${job.error_message ?? "Retry the refresh."}`
                      : unchanged
                        ? "No changes to index."
                        : "Indexing complete."}
                {job.status === "failed" && repository && (
                  <>
                    {" "}
                    <button
                      type="button"
                      className="action"
                      disabled={refresh.isPending}
                      onClick={() => refresh.mutate(repository.id)}
                    >
                      {refresh.isPending ? "Retrying…" : "Retry indexing"}
                    </button>
                  </>
                )}
                {version && (
                  <>
                    {" "}
                    Showing <code>{revisionLabel(version, true)}</code>.
                  </>
                )}
              </div>
            )}
            {version ? (
              <ProjectExperience
                key={version.id}
                repository={repository}
                version={version}
                snapshots={snapshots.data ?? []}
                defaultDepth={defaultDepth}
                atlasView={atlasView}
                setAtlasView={setAtlasView}
                showAtlas={() => openPage("Today")}
                watchSeed={watchSeed}
                onWatch={(seed) => {
                  setWatchSeed(seed);
                  openPage("Watch");
                }}
                clearWatchSeed={() => setWatchSeed(undefined)}
                demoStep={
                  repository.source_kind === "demo" && latestVersion ? (
                    <section
                      className="watch-demo-step"
                      aria-label="Booking demo steps"
                    >
                      <div>
                        <p className="workbench-eyebrow">Built-in demo</p>
                        <p>
                          {latestVersion.branch === "demo-after"
                            ? "Sample update indexed. Both sample revisions are now available."
                            : "Load the two sample rules, then index the sample update."}
                        </p>
                        <Issue error={refresh.error} />
                      </div>
                      {latestVersion.branch !== "demo-after" &&
                        job?.status !== "failed" && (
                          <button
                            type="button"
                            className="action"
                            onClick={() => refresh.mutate(repository.id)}
                            disabled={
                              refresh.isPending ||
                              job?.status === "queued" ||
                              job?.status === "running"
                            }
                          >
                            {job?.status === "queued" ||
                            job?.status === "running"
                              ? "Indexing update…"
                              : "Index sample update"}
                          </button>
                        )}
                    </section>
                  ) : undefined
                }
                showBriefing={() => {
                  saveTeaching("understood:entry-intent", "skip");
                  setAtlasView("briefing");
                  setDestination("heading");
                }}
                tab={tab}
                setTab={setTab}
                initialCapability={
                  selectedSnapshot?.versionId === version.id
                    ? selectedSnapshot.capability
                    : undefined
                }
                initialLesson={
                  selectedSnapshot?.versionId === version.id
                    ? selectedSnapshot.lesson
                    : undefined
                }
                openSnapshotLesson={(versionId, lesson) => {
                  setTab("Knowledge");
                  selectSnapshot({
                    repositoryId: repository.id,
                    versionId,
                    lesson,
                  });
                }}
                openSnapshotCapability={(versionId, capability) => {
                  setTab("Understand");
                  selectSnapshot({
                    repositoryId: repository.id,
                    versionId,
                    capability,
                  });
                }}
              />
            ) : (
              <p className="mx-auto max-w-3xl p-8 text-muted">
                Once indexing finishes, ask a question or browse the Feature
                Atlas.
              </p>
            )}
          </div>
        )}
      </main>
    </div>
  );
}

const navigation = [
  "Today",
  "Understand",
  "Watch",
  "Changes",
  "Knowledge",
] as const;
const pageLinks = [
  "Ask",
  "Watch",
  "Today",
  "Understand",
  "Changes",
  "Knowledge",
] as const;
const pageLabels = {
  Today: "Feature Atlas",
  Understand: "Code Guide",
  Changes: "Changes",
  Knowledge: "Knowledge",
  Ask: "Ask codebase",
  Watch: "Watched Behaviors",
};
const atlasTabs = [
  { id: "features", label: "Features & Flows" },
  { id: "system", label: "Architecture, Data & Runtime" },
  { id: "ask", label: "Ask & Saved Lessons" },
] as const;
type AtlasTab = (typeof atlasTabs)[number]["id"];
type AtlasView = AtlasTab | "briefing";

function AtlasPanel({
  id,
  active,
  children,
}: {
  id: AtlasTab;
  active: AtlasView;
  children: ReactNode;
}) {
  return (
    <div
      id={`atlas-panel-${id}`}
      role="tabpanel"
      aria-labelledby={`atlas-tab-${id}`}
      // biome-ignore lint/a11y/noNoninteractiveTabindex: Tab should reach the panel before its first control.
      tabIndex={0}
      hidden={active !== id}
    >
      {active === id && children}
    </div>
  );
}

const guideSections = {
  Today: { label: "Project briefing" },
  Understand: { label: "Learn from your code" },
  Changes: { label: "Project history" },
  Watch: { label: "Watched Behaviors" },
  Knowledge: { label: "Your learning library" },
};

function ProjectExperience({
  repository,
  version,
  snapshots,
  defaultDepth,
  atlasView,
  setAtlasView,
  showAtlas,
  watchSeed,
  onWatch,
  clearWatchSeed,
  demoStep,
  showBriefing,
  tab,
  setTab,
  initialCapability,
  initialLesson,
  openSnapshotLesson,
  openSnapshotCapability,
}: {
  repository: Repository;
  version: Version;
  snapshots: Version[];
  defaultDepth: Depth;
  atlasView: AtlasView;
  setAtlasView: (view: AtlasTab) => void;
  showAtlas: () => void;
  watchSeed?: WatchSeed;
  onWatch: (seed: WatchSeed) => void;
  clearWatchSeed: () => void;
  demoStep?: ReactNode;
  showBriefing: () => void;
  tab: (typeof navigation)[number];
  setTab: (tab: (typeof navigation)[number]) => void;
  initialCapability?: string;
  initialLesson?: LessonFocus;
  openSnapshotLesson: (version: string, focus: LessonFocus) => void;
  openSnapshotCapability: (version: string, capability?: string) => void;
}) {
  const showIntent = atlasView !== "briefing";
  const [feature, setFeature] = useState(initialCapability);
  const [guided, setGuided] = useState<FilterLesson>();
  const [lessonOrigin, setLessonOrigin] =
    useState<(typeof navigation)[number]>("Today");
  const [knowledgeDepth, setKnowledgeDepth] = useState<Depth>();
  const [overrides, setOverrides] = useState<Record<string, Depth>>({});
  const [lesson, setLesson] = useState(initialLesson);
  const [target, setTarget] = useState(version.id);
  const [baseline, setBaseline] = useState("");
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [teachingStep, setTeachingStep] = useState(0);
  const suggestionKey = `understood:practice-suggestions:${repository.id}`;
  const [suggestionsPaused, pauseSuggestions] = useState(
    () => readTeaching(suggestionKey) === "paused",
  );
  const [teacherCitation, setTeacherCitation] = useState<TeachingCitation>();
  const previousTab = useRef(tab);
  useEffect(() => {
    if (previousTab.current !== tab)
      document.getElementById("advanced")?.removeAttribute("open");
    previousTab.current = tab;
  }, [tab]);
  const base = `/repositories/${repository.id}/versions/${version.id}`;
  const comparison = useDevelopment(
    repository.id,
    target,
    baseline,
    tab !== "Understand" && tab !== "Watch",
  );
  const lessonGroup = comparison.data?.groups.find((group) => group.teaching);
  const suggestedLesson = lessonGroup?.teaching;
  const lessonConcept = lessonGroup?.concepts.find(
    (item) =>
      item.evidence_id === suggestedLesson?.experience.after.evidence_id &&
      item.line === suggestedLesson?.experience.after.line,
  );
  const teacherLesson = tab === "Understand" ? guided : suggestedLesson;
  const teacherSource = teacherLesson?.evidence.find(
    (item) => item.side === "after",
  );
  const teacherRevision =
    tab === "Changes" || tab === "Today" ? target : version.id;
  const teacherBase = `/repositories/${repository.id}/versions/${teacherRevision}`;
  const teacherFocus =
    tab === "Knowledge" && lesson?.path
      ? { path: lesson.path, line: lesson.line ?? 1 }
      : teacherSource?.version_id === teacherRevision
        ? { path: teacherSource.path, line: teacherSource.start_line }
        : undefined;
  const reviews = useLearningActivity(
    `/repositories/${repository.id}/versions/${target}`,
    tab === "Today",
  );
  const overview = useQuery({
    queryKey: [
      `/repositories/${repository.id}/versions/${target}/intelligence/project`,
    ],
    queryFn: () =>
      api<{
        data?: {
          project?: {
            purpose?: { text?: string };
            documented_journey?: { steps: string[] } | null;
          };
        };
      }>(
        `/repositories/${repository.id}/versions/${target}/intelligence/project`,
      ),
    enabled: tab === "Today" && !showIntent,
    staleTime: Infinity,
  });
  const recentAttempt = reviews.data?.attempts.find(
    (item) => item.version_id === target,
  );
  const dueReview = suggestionsPaused ? undefined : reviews.data?.reviews[0];
  const practiceFocus =
    !suggestionsPaused &&
    recentAttempt?.details.evaluation?.data?.outcome === "incorrect"
      ? { id: recentAttempt.concept_id, ...recentAttempt.details.focus }
      : undefined;
  const [drawerSource, setDrawerSource] = useState<{
    path: string;
    line: number;
  } | null>(null);
  function showAdvanced(detail: { path: string; line: number } | "practice") {
    if (detail !== "practice") {
      setDrawerSource(detail);
      return;
    }
    const panel = document.getElementById("advanced");
    panel?.setAttribute("open", "");
    window.dispatchEvent(new CustomEvent("understood:source", { detail }));
    panel?.scrollIntoView({ block: "start" });
  }
  function openInWorkspace(path: string, line: number) {
    const panel = document.getElementById("advanced");
    panel?.setAttribute("open", "");
    window.dispatchEvent(
      new CustomEvent("understood:source", { detail: { path, line } }),
    );
    panel?.scrollIntoView({ block: "start" });
  }
  const sourceSearch = useRef<HTMLDetailsElement>(null);
  const open = (id?: string) => {
    setGuided(undefined);
    setFeature(id);
    setTab("Understand");
  };
  const teach = (artifact: FilterLesson) => {
    setTeachingStep(0);
    setLessonOrigin(tab);
    setGuided(artifact);
    setTab("Understand");
  };
  const study = (versionId: string, focus: LessonFocus) => {
    if (versionId !== version.id) openSnapshotLesson(versionId, focus);
    else {
      setLesson(focus);
      setTab("Knowledge");
    }
  };
  return (
    <>
      <article
        className={`fg-page fg-${tab.toLowerCase()}`}
        data-workflow-focus={tab === "Understand" && Boolean(feature)}
        data-lesson-focus={Boolean(guided)}
        key={tab}
      >
        {tab !== "Watch" &&
          tab !== "Changes" &&
          !(tab === "Today" && showIntent) && (
            <div className="fg-page-heading">
              {tab === "Today" && (
                <button
                  type="button"
                  className="fg-source-link"
                  onClick={showAtlas}
                >
                  Back to Feature Atlas
                </button>
              )}
              <p className="fg-kicker">{guideSections[tab].label}</p>
              <h1 tabIndex={-1}>
                {tab === "Today"
                  ? "Your engineering briefing"
                  : tab === "Understand"
                    ? "Code Guide"
                    : tab}
              </h1>
              <p>
                {tab === "Today"
                  ? "See what changed and find one useful thing to learn."
                  : tab === "Understand"
                    ? "See how your project works, then follow the code when you are ready."
                    : "Study engineering concepts in your project’s code."}
              </p>
            </div>
          )}
        {tab === "Watch" && (
          <section className="watch-page" aria-labelledby="watch-page-title">
            <header className="watch-page-heading">
              <div>
                <p className="workbench-eyebrow">
                  {projectDisplayName(repository)}
                </p>
                <h1 id="watch-page-title" tabIndex={-1}>
                  Watched Behaviors
                </h1>
                <p>
                  Pin the rules your team relies on and review the evidence when
                  the code changes.
                </p>
              </div>
              <p
                className="watch-revision"
                title={revisionLabel(version, true)}
              >
                <span>Viewing snapshot</span>
                <code>
                  {(version.snapshot_hash || version.commit_sha).slice(0, 10)}
                </code>
              </p>
            </header>
            {demoStep}
            <BehaviorWatch
              repoId={repository.id}
              version={version}
              snapshots={snapshots}
              latestId={repository.latest_version?.id}
              seed={watchSeed}
              clearSeed={clearWatchSeed}
              isDemo={repository.source_kind === "demo"}
            />
          </section>
        )}
        {tab === "Today" && showIntent && (
          <section className="fg-lesson-entry" aria-label="Learn this project">
            <div className="workbench-masthead">
              <div>
                <p className="fg-lesson-entry__label">
                  {atlasView === "ask"
                    ? "Source-grounded Q&A"
                    : `${projectDisplayName(repository)} / Feature Atlas`}
                </p>
                <h1
                  tabIndex={-1}
                  className={
                    projectDisplayName(repository).length > 24
                      ? "fg-lesson-entry__title--long"
                      : undefined
                  }
                >
                  {atlasView === "ask"
                    ? `Ask about ${projectDisplayName(repository)}`
                    : `What can you do in ${projectDisplayName(repository)}?`}
                </h1>
              </div>
              <p className="workbench-revision">
                <span>Indexed revision</span>
                <code>
                  {(version.snapshot_hash || version.commit_sha).slice(0, 10)}
                </code>
              </p>
            </div>
            <div
              className="workbench-atlas-tabs"
              role="tablist"
              aria-label="Repository atlas views"
            >
              {atlasTabs.map(({ id, label }, index) => (
                <button
                  key={id}
                  type="button"
                  id={`atlas-tab-${id}`}
                  role="tab"
                  aria-controls={`atlas-panel-${id}`}
                  aria-selected={atlasView === id}
                  tabIndex={atlasView === id ? 0 : -1}
                  className={`action ${atlasView === id ? "fg-primary" : ""}`}
                  onClick={() => setAtlasView(id)}
                  onKeyDown={(event) => {
                    if (event.altKey || event.ctrlKey || event.metaKey) return;
                    const count = atlasTabs.length;
                    let next: number;
                    switch (event.key) {
                      case "ArrowRight":
                        next = (index + 1) % count;
                        break;
                      case "ArrowLeft":
                        next = (index + count - 1) % count;
                        break;
                      case "Home":
                        next = 0;
                        break;
                      case "End":
                        next = count - 1;
                        break;
                      default:
                        return;
                    }
                    event.preventDefault();
                    const target = atlasTabs[next].id;
                    setAtlasView(target);
                    document.getElementById(`atlas-tab-${target}`)?.focus();
                  }}
                >
                  {label}
                </button>
              ))}
            </div>
            <AtlasPanel id="features" active={atlasView}>
              <CapabilityMap
                key={`navigation:${base}`}
                base={base}
                open={(path, line) => showAdvanced({ path, line })}
                findSource={() => {
                  const panel = sourceSearch.current;
                  if (!panel) return;
                  panel.open = true;
                  panel.querySelector("input")?.focus();
                }}
              />
              <details className="fg-project-notes" ref={sourceSearch}>
                <summary>Search this project’s code</summary>
                <p>
                  Search this snapshot and open the matching code. This does not
                  generate an AI answer.
                </p>
                <SearchPanel
                  key={base}
                  base={base}
                  sourceOnly
                  open={(path, line) => showAdvanced({ path, line })}
                />
              </details>
              <details className="atlas-extra-examples">
                <summary>Explore another source-backed example</summary>
                <FeaturedCodeLesson
                  key={`featured:${base}`}
                  base={base}
                  open={(path, line) => showAdvanced({ path, line })}
                />
              </details>
            </AtlasPanel>
            <AtlasPanel id="system" active={atlasView}>
              <SystemOverview
                key={`system-overview:${base}`}
                base={base}
                open={(path, line) => showAdvanced({ path, line })}
              />
            </AtlasPanel>
            <AtlasPanel id="ask" active={atlasView}>
              <CodebaseQA
                key={`qa:${repository.id}:${base}`}
                repoId={repository.id}
                base={base}
                version={version}
                snapshots={snapshots}
                latestPublishedId={repository.latest_version?.id}
                onWatch={onWatch}
                openInWorkspace={openInWorkspace}
              />
            </AtlasPanel>
            <div className="fg-lesson-entry__tools">
              <button type="button" className="action" onClick={() => open()}>
                Open Code Guide
              </button>
              <button
                type="button"
                className="fg-source-link"
                onClick={showBriefing}
              >
                Show briefing &amp; notes
              </button>
            </div>
          </section>
        )}
        {tab === "Today" &&
          !showIntent &&
          (!suggestedLesson || lessonFinished(suggestedLesson)) && (
            <section className="fg-editorial-entry">
              <p className="fg-section-marker">Recommended next step</p>
              <h2>Start with one useful idea</h2>
              <p>
                {dueReview
                  ? `Revisit ${dueReview.name}. ${dueReview.reason === "source_changed" ? "Its indexed implementation changed." : "It is due after your previous practice."}`
                  : practiceFocus
                    ? `Try a different explanation of ${recentAttempt?.concept_name ?? "your last concept"}. This suggestion comes from your saved attempt.`
                    : (overview.data?.data?.project?.purpose?.text ??
                      "See what this project exposes and choose a source-backed feature to explore.")}
              </p>
              <button
                type="button"
                className="action fg-primary"
                onClick={() => {
                  if (dueReview)
                    study(target, {
                      id: dueReview.concept_id,
                      ...dueReview.focus,
                    });
                  else if (practiceFocus) study(target, practiceFocus);
                  else if (target !== version.id)
                    openSnapshotCapability(target);
                  else open();
                }}
              >
                {dueReview || practiceFocus
                  ? "Explore the concept"
                  : "Learn this project"}
              </button>
            </section>
          )}
        {tab === "Knowledge" && !lesson && suggestedLesson && (
          <section className="fg-editorial-entry">
            <p className="fg-kicker">Learn from your code</p>
            <h2>How a filter decides what to keep</h2>
            <DepthSelect
              label="Learning path depth"
              value={knowledgeDepth ?? defaultDepth}
              change={setKnowledgeDepth}
            />
            <p>
              {filterSummary(suggestedLesson, knowledgeDepth ?? defaultDepth)}
            </p>
            <div className="fg-teaching-options">
              <button
                type="button"
                className="action"
                onClick={() => teach(suggestedLesson)}
              >
                Study the filter rule
              </button>
              {lessonConcept && (
                <button
                  type="button"
                  className="action"
                  onClick={() => {
                    const source = suggestedLesson.evidence.find(
                      (item) => item.id === lessonConcept.evidence_id,
                    );
                    if (source)
                      study(source.version_id, {
                        id: lessonConcept.id,
                        path: source.path,
                        line: lessonConcept.line,
                      });
                  }}
                >
                  Explore {lessonConcept.name}
                </button>
              )}
            </div>
          </section>
        )}
        {tab === "Knowledge" && (
          <Knowledge
            base={base}
            versionId={version.id}
            focus={lesson}
            choose={setLesson}
            open={(path, line) => showAdvanced({ path, line })}
            practice={() => showAdvanced("practice")}
            openCapability={open}
            openChanges={() => setTab("Changes")}
            openHistoricalLesson={study}
          />
        )}
        {((tab === "Today" && !showIntent) || tab === "Changes") && (
          <DevelopmentBrief
            repositoryId={repository.id}
            current={version}
            latestPublishedId={repository.latest_version?.id}
            snapshots={snapshots}
            detailed={tab === "Changes"}
            target={target}
            baseline={baseline}
            chooseTarget={setTarget}
            chooseBaseline={setBaseline}
            showChanges={() => setTab("Changes")}
            openCapability={(versionId, capability) => {
              if (versionId === version.id) open(capability);
              else openSnapshotCapability(versionId, capability);
            }}
            openKnowledge={() => setTab("Knowledge")}
            studyConcept={study}
            teach={teach}
            depth={defaultDepth}
          />
        )}
        {tab === "Today" && !showIntent && (
          <details className="fg-project-notes">
            <summary>Project and review notes</summary>
            <button
              type="button"
              className="fg-source-link"
              onClick={() => {
                const next = !suggestionsPaused;
                pauseSuggestions(next);
                saveTeaching(suggestionKey, next ? "paused" : "on");
              }}
            >
              {suggestionsPaused
                ? "Resume practice suggestions"
                : "Pause practice suggestions"}
            </button>
            {overview.data?.data?.project?.purpose?.text && (
              <p className="max-w-prose leading-7">
                {overview.data.data.project.purpose.text}
              </p>
            )}
            <Issue error={overview.error} />
            {comparison.isSuccess && !suggestedLesson && (
              <p>
                The indexed comparison does not support a guided filter lesson.
                Explore the project’s source and capabilities below.
              </p>
            )}
            <button type="button" className="action" onClick={() => open()}>
              Explore the project
            </button>
            {!suggestionsPaused && !!reviews.data?.reviews.length && (
              <section className="space-y-2">
                <h2 className="font-semibold">Review suggestions</h2>
                {reviews.data.reviews.slice(0, 3).map((item) => (
                  <button
                    type="button"
                    className="action mr-2"
                    key={item.concept_id}
                    onClick={() =>
                      study(target, { id: item.concept_id, ...item.focus })
                    }
                  >
                    Review {item.name}
                  </button>
                ))}
              </section>
            )}
          </details>
        )}
        {tab === "Understand" && guided && (
          <FilterStory
            key={guided.evidence_digest}
            lesson={guided}
            onStep={setTeachingStep}
            versions={[version, ...snapshots]}
            latest={repository.latest_version?.id}
            depth={overrides[guided.evidence_digest] ?? defaultDepth}
            setDepth={(depth) =>
              setOverrides((values) => ({
                ...values,
                [guided.evidence_digest]: depth,
              }))
            }
            close={() => setTab(lessonOrigin)}
            backLabel={
              lessonOrigin === "Today"
                ? "Back to briefing"
                : `Back to ${lessonOrigin}`
            }
            technical={() => {
              const id = guided.capability_id;
              const revision = guided.experience.after.revision_id;
              if (id && revision !== version.id)
                openSnapshotCapability(revision, id);
              else open(id ?? undefined);
            }}
          />
        )}
        {tab === "Understand" && !guided && (
          <V3Understanding
            base={base}
            version={version}
            feature={feature}
            select={open}
            open={(path, line) => showAdvanced({ path, line })}
            studyConcept={(focus) => study(version.id, focus)}
            defaultDepth={defaultDepth}
          />
        )}
        {tab !== "Watch" &&
          !(tab === "Today" && showIntent) &&
          !(tab === "Understand" && feature && !guided) && (
            <PersonalTeacher
              key={`${teacherBase}:${teacherLesson?.evidence_digest ?? lesson?.id ?? tab}`}
              base={teacherBase}
              initialDepth={
                teacherLesson
                  ? (overrides[teacherLesson.evidence_digest] ?? defaultDepth)
                  : defaultDepth
              }
              subject={
                tab === "Knowledge" && lesson
                  ? lesson.id
                  : (teacherLesson?.title ?? "Project implementation")
              }
              source={teacherFocus}
              explanation={
                teacherLesson
                  ? filterSummary(teacherLesson, defaultDepth)
                  : undefined
              }
              open={(path, line) =>
                setTeacherCitation({
                  id: `${teacherRevision}:${path}:${line}`,
                  version_id: teacherRevision,
                  side: "after",
                  path,
                  start_line: line,
                  end_line: line,
                  content: "",
                })
              }
              contextLabel={
                tab === "Understand" && guided
                  ? `Guided lesson, step ${teachingStep + 1}`
                  : teacherFocus
                    ? undefined
                    : "Choose a feature or lesson to narrow the source"
              }
            />
          )}
        {teacherCitation && (
          <SourcePreview
            root={`/repositories/${repository.id}/versions`}
            citation={teacherCitation}
            latestPublishedId={repository.latest_version?.id}
            version={[version, ...snapshots].find(
              (item) => item.id === teacherCitation.version_id,
            )}
            close={() => setTeacherCitation(undefined)}
          />
        )}
      </article>
      <CodeDrawer
        base={base}
        target={drawerSource}
        onClose={() => setDrawerSource(null)}
        onOpenFullWorkspace={openInWorkspace}
      />
      <details
        id="advanced"
        className="fg-advanced border-y border-line"
        onToggle={(event) => setAdvancedOpen(event.currentTarget.open)}
      >
        <summary className="fg-engineering-entry">
          <span>
            <strong>Engineering workspace</strong>
            <small>Files, dependencies, search and code</small>
          </span>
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

  useEffect(() => {
    function navigate(event: Event) {
      const detail = (
        event as CustomEvent<
          { path: string; line: number } | "practice" | "search"
        >
      ).detail;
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
      resolve.mutate({ path, line });
    }
    window.addEventListener("understood:source", navigate);
    return () => window.removeEventListener("understood:source", navigate);
  }, [resolve]);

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

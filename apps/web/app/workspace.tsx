"use client";

import {
  QueryClient,
  QueryClientProvider,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import {
  type FormEvent,
  type ReactNode,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  api,
  type Handle,
  type Repository,
  revisionLabel,
  type Version,
} from "./api";
import { useAppearance } from "./appearance";
import { BehaviorWatch, type WatchSeed } from "./behavior-watch";
import { CodeDrawer } from "./code-drawer";
import { CodeGuide } from "./code-guide";
import {
  CodebaseQA,
  type LessonQuestion,
  type LessonReturn,
} from "./codebase-qa";
import { type LessonFocus, useLearningActivity } from "./contextual-lesson";
import { Dashboard } from "./dashboard";
import { DepthProvider, useDepth } from "./depth-context";
import { DevelopmentBrief, useDevelopment } from "./development";
import { GuideCommands, GuideIcon } from "./field-guide";
import { Issue } from "./issue";
import { Knowledge } from "./knowledge";
import { LearningChanges } from "./learning-changes";
import { AutoRefresh, LocalFolder } from "./local-folder";
import { CapabilityMap } from "./navigation-observations";
import { PersonalTeacher } from "./personal-teacher";
import { ProjectIntro } from "./project-intro";
import {
  type ConnectionCheck,
  checkLabel,
  ProviderSettingsDialog,
} from "./provider-settings";
import { SearchPanel } from "./search-panel";
import { SourceExplorer } from "./source-explorer";
import { SourcePreview } from "./source-preview";
import { StudioIcon } from "./studio-icon";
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
import { useProjects, useSnapshots } from "./use-projects";
import { FeaturedCodeLesson } from "./visual-decision";
import {
  AtlasPanel,
  type AtlasTab,
  type AtlasView,
  atlasTabs,
  navigation,
  pageLabels,
  pageLinks,
} from "./workspace-navigation";

export type SourceLocation = {
  path: string;
  line: number;
};

export function normalizeSourceLocation(
  path: string,
  line: number,
): SourceLocation | undefined {
  if (!path?.trim()) return undefined;
  const safeLine = Number.isFinite(line) && line >= 1 ? Math.floor(line) : 1;
  return { path, line: safeLine };
}

export function resolveLessonSource(
  question: string,
  focus?: LessonFocus,
): SourceLocation | undefined {
  const match = question.match(
    /\bin\s+(.+):(\d+)\s+at\s+(?:simple|detailed|technical)\s+depth\./i,
  );
  const parsed = match
    ? normalizeSourceLocation(match[1], Number(match[2]))
    : undefined;
  if (focus?.path) {
    const line =
      focus.line ?? (parsed && parsed.path === focus.path ? parsed.line : 1);
    return normalizeSourceLocation(focus.path, line);
  }
  return parsed;
}

export function resolveSnapshotSourceNavigation({
  path,
  line,
  versionId,
  currentVersionId,
  snapshots,
  latestVersionId,
}: {
  path: string;
  line: number;
  versionId?: string;
  currentVersionId: string;
  snapshots: ReadonlyArray<Pick<Version, "id">>;
  latestVersionId?: string;
}):
  | { kind: "current"; source: SourceLocation }
  | { kind: "snapshot"; versionId: string; source: SourceLocation }
  | undefined {
  const source = normalizeSourceLocation(path, line);
  if (!source) return undefined;
  const requested = versionId?.trim();
  if (!requested || requested === currentVersionId) {
    return { kind: "current", source };
  }
  const indexed =
    requested === latestVersionId ||
    snapshots.some((item) => item.id === requested);
  if (!indexed) return undefined;
  return { kind: "snapshot", versionId: requested, source };
}

function projectDisplayName(repository: Repository) {
  return repository.name;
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
  const { mode, toggle } = useAppearance();
  const client = useQueryClient();
  const [tab, setTab] = useState<(typeof navigation)[number]>("Today");
  const [savedView, setSavedView] = useState(false);
  const [selectedId, selectRepository] = useState<string>();
  const [selectedSnapshot, selectSnapshot] = useState<{
    repositoryId: string;
    versionId: string;
    capability?: string;
    lesson?: LessonFocus;
    source?: SourceLocation;
    question?: LessonQuestion;
  }>();
  const [menuOpen, setMenuOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [providersOpen, setProvidersOpen] = useState(false);
  const [watchSeed, setWatchSeed] = useState<WatchSeed>();
  const { depth: defaultDepth, setDepth: setDefaultDepth } = useDepth();
  const settingsRef = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    function closeOutside(event: MouseEvent) {
      const panel = settingsRef.current;
      if (
        panel?.open &&
        event.target instanceof Node &&
        !panel.contains(event.target)
      ) {
        panel.open = false;
      }
    }
    document.addEventListener("mousedown", closeOutside);
    return () => document.removeEventListener("mousedown", closeOutside);
  }, []);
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
    else if (
      !tabParam &&
      !params.has("atlas") &&
      !params.has("repo") &&
      !params.has("depth")
    )
      setTab("Dashboard");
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
        embedding_provider_name?: string | null;
        embedding_sharing?: boolean;
        chat_check?: ConnectionCheck | null;
        embedding_check?: ConnectionCheck | null;
        active_provider?: string | null;
        active_provider_name?: string | null;
        source?: "saved" | "env" | "none";
        chatgpt_signed_in?: boolean;
        api_version?: string;
      }>("/experience/settings"),
    staleTime: 60_000,
  });
  const [url, setUrl] = useState("");
  const [branch, setBranch] = useState("");
  const {
    repositories,
    sharing,
    requestedRefresh,
    refresh,
    cleanupError,
    remove,
  } = useProjects((id) => {
    if (selectedId && selectedId !== id) return;
    const url = new URL(window.location.href);
    url.searchParams.delete("repo");
    window.history.replaceState(null, "", url);
    selectRepository(undefined);
    selectSnapshot(undefined);
    setWatchSeed(undefined);
  });
  function openRepository(
    id: string,
    page: (typeof navigation)[number] = "Today",
  ) {
    setMenuOpen(false);
    setSavedView(false);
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
      openRepository(result.repository_id);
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
  const snapshots = useSnapshots(repository);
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
  const activePage =
    tab === "Watch"
      ? "Changes"
      : tab === "Understand"
        ? "Today"
        : tab === "Today" && atlasView === "ask"
          ? "Ask"
          : tab;
  function openPage(item: (typeof navigation)[number] | "Ask") {
    setMenuOpen(false);
    setImportOpen(false);
    setSavedView(false);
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
      className="field-guide fg-workspace studio"
      data-tab={tab.toLowerCase()}
      data-theme={mode}
    >
      <a className="fg-skip" href="#guide-main">
        Skip to content
      </a>
      <header className="studio-bar">
        <div className="studio-brand">
          <svg viewBox="0 0 32 32" aria-hidden="true">
            <path
              fill="currentColor"
              d="M2 4h7v13a7 7 0 0 0 14 0V4h7v13a14 14 0 0 1-28 0Z"
            />
            <path fill="currentColor" opacity=".48" d="M12 5h8v7h-8z" />
          </svg>
          Understood
        </div>
        {version && !importOpen && (
          <>
            <button
              type="button"
              className="studio-menu action"
              aria-expanded={menuOpen}
              aria-controls="studio-navigation"
              onClick={() => setMenuOpen(!menuOpen)}
            >
              Menu
            </button>
            <nav
              id="studio-navigation"
              aria-label="Project navigation"
              className="studio-nav"
              data-expanded={menuOpen}
            >
              {pageLinks.map((item) => (
                <button
                  key={item}
                  type="button"
                  aria-current={activePage === item ? "page" : undefined}
                  onClick={() => openPage(item)}
                  className="studio-link"
                >
                  {pageLabels[item]}
                </button>
              ))}
            </nav>
          </>
        )}
        <div className="studio-tools">
          <button
            type="button"
            onClick={toggle}
            aria-label={mode === "dark" ? "Use light mode" : "Use dark mode"}
            title={mode === "dark" ? "Use light mode" : "Use dark mode"}
          >
            {mode === "dark" ? (
              <StudioIcon name="sun" />
            ) : (
              <GuideIcon name="Moon" />
            )}
          </button>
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
                        if (tab === "Dashboard") {
                          setTab("Today");
                          setAtlasView("features");
                        }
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
              aria-label={importOpen ? "Close import" : "Import project"}
              title={importOpen ? "Close import" : "Import project"}
              onClick={() => setImportOpen(!importOpen)}
            >
              <StudioIcon name={importOpen ? "close" : "plus"} />
            </button>
          )}
          <details
            ref={settingsRef}
            className="studio-settings relative"
            onKeyDown={(event) => {
              if (event.key === "Escape") {
                event.currentTarget.open = false;
                event.currentTarget.querySelector("summary")?.focus();
              }
            }}
          >
            <summary title="Settings" aria-label="Settings">
              <StudioIcon name="settings" />
              <span className="studio-settings-label">Settings</span>
            </summary>
            <div className="absolute right-0 z-10 mt-2 max-h-[75dvh] w-64 space-y-3 overflow-y-auto rounded-lg border border-line bg-panel p-4 text-sm">
              <DepthSelect
                value={defaultDepth}
                label="Default explanation depth"
                change={setDefaultDepth}
              />
              {settings.isPending && (
                <p className="text-xs text-muted" role="status">
                  Checking provider status…
                </p>
              )}
              {settings.error && (
                <div className="space-y-1">
                  <Issue error={settings.error} />
                  <button
                    type="button"
                    className="action"
                    onClick={() => settings.refetch()}
                  >
                    Retry
                  </button>
                </div>
              )}
              {settings.data && (
                <div className="space-y-1.5 text-sm [overflow-wrap:anywhere]">
                  <p>
                    <strong>Chat</strong> ·{" "}
                    {settings.data.active_provider_name ??
                      (settings.data.source === "env"
                        ? ".env"
                        : "Unconfigured")}
                  </p>
                  {settings.data.chat_model && (
                    <>
                      <p>{settings.data.chat_model}</p>
                      <p>
                        {checkLabel(settings.data.chat_check)} · Sharing{" "}
                        {settings.data.source_sharing ? "on" : "off"}
                      </p>
                    </>
                  )}
                  <p>
                    <strong>Embeddings</strong> ·{" "}
                    {settings.data.embedding_provider_name ??
                      (settings.data.embedding_model ? ".env" : "Unconfigured")}
                  </p>
                  {settings.data.embedding_model && (
                    <>
                      <p>{settings.data.embedding_model}</p>
                      <p>
                        {checkLabel(settings.data.embedding_check)} · Sharing{" "}
                        {settings.data.embedding_sharing ? "on" : "off"}
                      </p>
                    </>
                  )}
                </div>
              )}
              <button
                type="button"
                aria-haspopup="dialog"
                className="action fg-primary w-full justify-center"
                onClick={() => {
                  if (settingsRef.current) settingsRef.current.open = false;
                  setProvidersOpen(true);
                }}
              >
                Connect AI provider
              </button>
              {repository && (
                <div className="flex flex-wrap gap-2 border-t border-line pt-3">
                  <h2 className="w-full font-semibold [overflow-wrap:anywhere]">
                    {projectDisplayName(repository)}
                  </h2>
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
                    className="action studio-delete"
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
              )}
              {repository?.source_kind === "local" && (
                <div className="space-y-2">
                  <p>
                    Local project permission ·{" "}
                    {repository.allow_remote_source ? "Allowed" : "Off"}
                  </p>
                  <p className="text-xs text-muted">
                    Sharing this project requires both global sharing and
                    project permission.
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
              {repository && version && repository.source_kind !== "demo" && (
                <EmbeddingStatus
                  key={version.id}
                  path={`/repositories/${repository.id}/versions/${version.id}/embeddings`}
                />
              )}
              {repository && <Issue error={refresh.error ?? remove.error} />}
            </div>
          </details>
          {providersOpen && (
            <ProviderSettingsDialog
              onClose={() => {
                setProvidersOpen(false);
                settingsRef.current?.querySelector("summary")?.focus();
              }}
            />
          )}
        </div>
      </header>
      <main id="guide-main" tabIndex={-1}>
        {repository && !importOpen && (
          <div className="studio-context">
            {tab === "Dashboard" && <h1 tabIndex={-1}>Dashboard</h1>}
            {repository && (
              <label className="studio-project">
                <GuideIcon name="Understand" />
                <select
                  aria-label="Project"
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
              </label>
            )}
          </div>
        )}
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
              <h1 tabIndex={-1}>Understand a new project.</h1>
              <p>
                Ask how the project works, trace an answer to its source, and
                follow changes across revisions.
              </p>
            </header>
            <div className="welcome-grid">
              <section
                className="welcome-demo"
                aria-labelledby="welcome-demo-heading"
              >
                <p className="workbench-eyebrow">Built-in demo</p>
                <h2 id="welcome-demo-heading">Explore a booking app.</h2>
                <p>
                  Find out how late you can book a table, see the code behind
                  the answer, then check what happens when the cutoff changes.
                </p>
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
                  Enter a public GitHub URL or choose a local folder below.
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
                <section className="welcome-local" aria-label="Local folder">
                  {localAccess.data?.supported === false ? (
                    <p>Local folder access is unavailable on this platform.</p>
                  ) : localAccess.data ? (
                    <LocalFolder
                      roots={localAccess.data.approved_roots}
                      onImport={async (id) => {
                        await client.invalidateQueries({
                          queryKey: ["repositories"],
                        });
                        openRepository(id);
                        setDestination("heading");
                      }}
                    />
                  ) : (
                    <Issue error={localAccess.error} />
                  )}
                </section>
              </section>
            </div>
          </section>
        )}
        {repository && !importOpen && (
          <div>
            {(repository.source_kind === "local" ||
              (snapshots.data?.length ?? 0) > 1) && (
              <details className="fg-worktree text-sm text-muted space-y-2">
                <summary
                  title={version ? revisionLabel(version, true) : undefined}
                >
                  {version && version.id !== latestVersion?.id
                    ? "Earlier revision"
                    : "Latest revision"}{" "}
                  ·{" "}
                  {tab === "Today" && atlasView !== "briefing" && version
                    ? snapshots.data && snapshots.data.length > 1
                      ? `${snapshots.data.length} snapshots`
                      : "Index details"
                    : version
                      ? revisionLabel(version)
                      : "Not indexed"}
                </summary>
                {repository.source_kind === "local" && (
                  <>
                    <p className="[overflow-wrap:anywhere]">
                      Local folder · {repository.local_path}
                    </p>
                    {latestVersion &&
                      latestVersion.commit_sha !== "0".repeat(40) && (
                        <p>
                          Branch · {latestVersion.branch ?? "detached"} · HEAD ·{" "}
                          {latestVersion.commit_sha.slice(0, 10)} ·{" "}
                          {latestVersion.worktree_changes?.length ?? 0} recorded
                          changes
                        </p>
                      )}
                    <p>
                      Indexed snapshot ·{" "}
                      {latestVersion?.snapshot_hash?.slice(0, 12) ??
                        "not indexed"}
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
                    {repository.local_path && latestVersion?.snapshot_hash && (
                      <AutoRefresh
                        key={repository.id}
                        id={repository.id}
                        path={repository.local_path}
                        hash={latestVersion.snapshot_hash}
                        paused={
                          refresh.isPending ||
                          refresh.isError ||
                          job?.status !== "succeeded"
                        }
                        refresh={refresh.mutate}
                      />
                    )}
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
                      {latestVersion?.commit_sha === "0".repeat(40)
                        ? "Refresh folder"
                        : "Refresh worktree"}
                    </button>
                    <Issue error={refresh.error} />
                  </>
                )}
              </details>
            )}
            {job && (job.status !== "succeeded" || unchanged) && (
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
            {version && tab === "Dashboard" ? (
              <Dashboard
                key={version.id}
                version={version}
                repository={repository}
                versions={snapshots.data ?? [version]}
                open={(page, index) => {
                  if (page === "saved") {
                    setSavedView(true);
                    setTab("Today");
                    setAtlasView("ask");
                    setDestination("heading");
                    return;
                  }
                  openPage(page);
                  if (index !== undefined) {
                    setDestination(undefined);
                    requestAnimationFrame(() => {
                      const heading = document.querySelectorAll<HTMLElement>(
                        "#atlas-panel-ask .ask-sheet h3",
                      )[index];
                      if (heading) {
                        heading.tabIndex = -1;
                        heading.focus();
                        heading.scrollIntoView({ block: "center" });
                      }
                    });
                  }
                }}
              />
            ) : version ? (
              <ProjectExperience
                initialSaved={savedView}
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
                initialSource={
                  selectedSnapshot?.repositoryId === repository.id &&
                  selectedSnapshot.versionId === version.id
                    ? selectedSnapshot.source
                    : undefined
                }
                initialQuestion={
                  selectedSnapshot?.repositoryId === repository.id &&
                  selectedSnapshot.versionId === version.id
                    ? selectedSnapshot.question
                    : undefined
                }
                clearInitialQuestion={() => {
                  selectSnapshot((current) =>
                    current?.repositoryId === repository.id &&
                    current.versionId === version.id &&
                    current.question
                      ? { ...current, question: undefined }
                      : current,
                  );
                }}
                clearInitialSource={() => {
                  selectSnapshot((current) =>
                    current?.repositoryId === repository.id &&
                    current.versionId === version.id &&
                    current.source
                      ? {
                          repositoryId: current.repositoryId,
                          versionId: current.versionId,
                          capability: current.capability,
                          lesson: current.lesson,
                        }
                      : current,
                  );
                }}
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
                openSnapshotSource={(versionId, source) => {
                  const indexed =
                    versionId === latestVersion?.id ||
                    snapshots.data?.some((item) => item.id === versionId);
                  if (!indexed) return;
                  setTab("Knowledge");
                  selectSnapshot({
                    repositoryId: repository.id,
                    versionId,
                    source,
                  });
                }}
                openSnapshotQuestion={(versionId, question) => {
                  const indexed =
                    versionId === latestVersion?.id ||
                    snapshots.data?.some((item) => item.id === versionId);
                  if (!indexed) return;
                  setAtlasView("ask");
                  setTab("Today");
                  selectSnapshot({
                    repositoryId: repository.id,
                    versionId,
                    question,
                  });
                }}
              />
            ) : (
              <p className="mx-auto max-w-3xl p-8 text-muted">
                Once indexing finishes, ask a question or explore the code.
              </p>
            )}
          </div>
        )}
      </main>
    </div>
  );
}

function ProjectExperience({
  initialSaved,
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
  initialSource,
  initialQuestion,
  clearInitialSource,
  clearInitialQuestion,
  openSnapshotLesson,
  openSnapshotCapability,
  openSnapshotSource,
  openSnapshotQuestion,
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
  initialSaved: boolean;
  demoStep?: ReactNode;
  showBriefing: () => void;
  tab: (typeof navigation)[number];
  setTab: (tab: (typeof navigation)[number]) => void;
  initialCapability?: string;
  initialLesson?: LessonFocus;
  initialSource?: SourceLocation;
  initialQuestion?: LessonQuestion;
  clearInitialSource: () => void;
  clearInitialQuestion: () => void;
  openSnapshotLesson: (version: string, focus: LessonFocus) => void;
  openSnapshotCapability: (version: string, capability?: string) => void;
  openSnapshotSource: (version: string, source: SourceLocation) => void;
  openSnapshotQuestion: (version: string, question: LessonQuestion) => void;
}) {
  const showIntent = atlasView !== "briefing";
  const [feature, setFeature] = useState(initialCapability);
  const [guided, setGuided] = useState<FilterLesson>();
  const [lessonOrigin, setLessonOrigin] =
    useState<(typeof navigation)[number]>("Today");
  const [knowledgeDepth, setKnowledgeDepth] = useState<Depth>();
  const [overrides, setOverrides] = useState<Record<string, Depth>>({});
  const [lesson, setLesson] = useState(initialLesson);
  const [lessonQuestion, setLessonQuestion] = useState<
    LessonQuestion | undefined
  >(initialQuestion);
  const [lessonReturn, setLessonReturn] = useState<LessonReturn>();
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
  const [drawerSource, setDrawerSource] = useState<SourceLocation | null>(null);
  useEffect(() => {
    if (!initialSource) return;
    setDrawerSource(initialSource);
    clearInitialSource();
  }, [initialSource, clearInitialSource]);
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
  function openChangeView(view: "Changes" | "Watch") {
    setTab(view);
    requestAnimationFrame(() =>
      document.querySelector<HTMLElement>("#guide-main h1")?.focus(),
    );
  }

  return (
    <>
      <article
        className={`fg-page fg-${tab.toLowerCase()}`}
        data-workflow-focus={tab === "Understand" && Boolean(feature)}
        data-lesson-focus={Boolean(guided)}
        key={tab}
      >
        {(tab === "Changes" || tab === "Watch") && (
          <nav aria-label="Change views" className="flex flex-wrap gap-2 mb-4">
            {(["Changes", "Watch"] as const).map((view) => (
              <button
                key={view}
                type="button"
                className={tab === view ? "action fg-primary" : "action"}
                aria-current={tab === view ? "page" : undefined}
                onClick={() => openChangeView(view)}
              >
                {view === "Changes" ? "Revision history" : "Tracked Rules"}
              </button>
            ))}
          </nav>
        )}
        {tab !== "Watch" &&
          tab !== "Changes" &&
          !(tab === "Today" && showIntent) && (
            <div className="fg-page-heading">
              {(tab === "Today" || tab === "Understand") && (
                <button
                  type="button"
                  className="fg-source-link"
                  onClick={showAtlas}
                >
                  Back to Explore
                </button>
              )}
              <h1 tabIndex={-1}>
                {tab === "Today"
                  ? "Your engineering briefing"
                  : tab === "Understand"
                    ? "Code Guide"
                    : pageLabels[tab]}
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
                <h1 id="watch-page-title" tabIndex={-1}>
                  Tracked Rules
                </h1>
                <p>Save rules and check whether the code still follows them.</p>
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
            {atlasView !== "ask" && (
              <nav
                aria-label="Explore code"
                className="grid grid-cols-2 gap-2 mb-4 sm:flex sm:flex-wrap"
              >
                <button type="button" className="action" onClick={() => open()}>
                  Code Guide
                </button>
                {(["source", "graph", "search"] as const).map((view) => (
                  <button
                    type="button"
                    className="action"
                    key={view}
                    aria-controls="advanced"
                    onClick={() => {
                      const panel = document.getElementById("advanced");
                      panel?.setAttribute("open", "");
                      window.dispatchEvent(
                        new CustomEvent("understood:source", { detail: view }),
                      );
                      panel?.querySelector("summary")?.focus();
                      panel?.scrollIntoView({ block: "start" });
                    }}
                  >
                    {
                      {
                        source: "Files",
                        graph: "Dependencies",
                        search: "Search",
                      }[view]
                    }
                  </button>
                ))}
              </nav>
            )}
            <div
              className="workbench-atlas-tabs"
              role="tablist"
              aria-label="Repository atlas views"
            >
              {atlasTabs.map(({ id, label, detail }, index) => (
                <button
                  key={id}
                  type="button"
                  id={`atlas-tab-${id}`}
                  aria-label={label + detail}
                  role="tab"
                  aria-controls={`atlas-panel-${id}`}
                  aria-selected={atlasView === id}
                  tabIndex={atlasView === id ? 0 : -1}
                  className={`action ${atlasView === id ? "fg-primary" : ""}`}
                  onClick={() => {
                    setAtlasView(id);
                    // Move focus before a subsequent click can collapse the tab row
                    // and shift the answer controls underneath the pointer.
                    if (id === "ask") {
                      requestAnimationFrame(() =>
                        document
                          .querySelector<HTMLElement>(
                            "#atlas-panel-ask textarea",
                          )
                          ?.focus(),
                      );
                    }
                  }}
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
                  <span>
                    {label}
                    <span className="atlas-detail">{detail}</span>
                  </span>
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
              {repository.source_kind === "demo" && (
                <div className="watch-demo-step">
                  <p>Ask about booking deadlines or party size.</p>
                  <button
                    type="button"
                    className="action"
                    onClick={() => openChangeView("Watch")}
                  >
                    Review sample rules
                  </button>
                </div>
              )}
              <CodebaseQA
                isDemo={repository.source_kind === "demo"}
                lessonQuestion={lessonQuestion}
                clearLessonQuestion={() => {
                  setLessonQuestion(undefined);
                  clearInitialQuestion();
                }}
                lessonReturn={lessonReturn}
                onBackToLesson={() => {
                  if (!lessonReturn) return;
                  setLesson({
                    id: lessonReturn.id,
                    ...(lessonReturn.path ? { path: lessonReturn.path } : {}),
                    ...(lessonReturn.line ? { line: lessonReturn.line } : {}),
                    depth: lessonReturn.depth,
                  });
                  setLessonReturn(undefined);
                  setTab("Knowledge");
                }}
                initialView={initialSaved ? "saved" : "ask"}
                key={`qa:${repository.id}:${base}`}
                repoId={repository.id}
                base={base}
                version={version}
                snapshots={snapshots}
                latestPublishedId={repository.latest_version?.id}
                onWatch={onWatch}
                openInWorkspace={openInWorkspace}
              />
              {repository.source_kind !== "demo" && (
                <ProjectIntro
                  base={base}
                  open={(path, line) => showAdvanced({ path, line })}
                  explore={showAtlas}
                />
              )}
            </AtlasPanel>
            <div className="fg-lesson-entry__tools">
              {atlasView === "ask" && (
                <button type="button" className="action" onClick={() => open()}>
                  Open Code Guide
                </button>
              )}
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
          <details className="fg-editorial-entry">
            <summary>Explore a suggested code change</summary>
            <p className="fg-kicker">Learn from your code</p>
            <h2>How this rule decides what to keep</h2>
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
                Study this rule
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
          </details>
        )}
        {tab === "Knowledge" && (
          <Knowledge
            askProject={(question, depth, source) => {
              setLessonReturn(undefined);
              setLessonQuestion({
                question,
                depth,
                ...(source ? { source } : {}),
              });
              setAtlasView("ask");
              setTab("Today");
            }}
            askLesson={(question, depth) => {
              const source = resolveLessonSource(question, lesson);
              setLessonQuestion({
                question,
                depth,
                ...(source ? { source } : {}),
              });
              if (lesson) {
                setLessonReturn({
                  id: lesson.id,
                  ...(lesson.path ? { path: lesson.path } : {}),
                  ...(lesson.line ? { line: lesson.line } : {}),
                  depth,
                });
              }
              setAtlasView("ask");
              setTab("Today");
            }}
            base={base}
            versionId={version.id}
            focus={lesson}
            choose={setLesson}
            open={(path, line) => showAdvanced({ path, line })}
            practice={() => showAdvanced("practice")}
            openCapability={open}
            openChanges={() => setTab("Changes")}
            openHistoricalLesson={study}
            changesContent={(back) => (
              <LearningChanges
                repositoryId={repository.id}
                current={version}
                snapshots={snapshots}
                latestPublishedId={repository.latest_version?.id}
                target={target}
                baseline={baseline}
                onTargetChange={setTarget}
                onBaselineChange={setBaseline}
                depth={defaultDepth}
                openSource={(path, line, versionId) => {
                  const targetNavigation = resolveSnapshotSourceNavigation({
                    path,
                    line,
                    versionId,
                    currentVersionId: version.id,
                    snapshots,
                    latestVersionId: repository.latest_version?.id,
                  });
                  if (!targetNavigation) return;
                  if (targetNavigation.kind === "current") {
                    showAdvanced(targetNavigation.source);
                  } else {
                    openSnapshotSource(
                      targetNavigation.versionId,
                      targetNavigation.source,
                    );
                  }
                }}
                openCapability={(revision, id) => {
                  if (revision === version.id) open(id);
                  else openSnapshotCapability(revision, id);
                }}
                studyConcept={study}
                askSource={(question, depth, source, sourceVersion) => {
                  if (sourceVersion !== version.id) {
                    openSnapshotQuestion(sourceVersion, {
                      question,
                      depth,
                      source,
                    });
                    return;
                  }
                  setLessonReturn(undefined);
                  setLessonQuestion({ question, depth, source });
                  setAtlasView("ask");
                  setTab("Today");
                }}
                teach={teach}
                openChanges={() => setTab("Changes")}
                openLearningPath={back}
              />
            )}
          />
        )}
        {((tab === "Today" && !showIntent) || tab === "Changes") && (
          <DevelopmentBrief
            openDemoRules={
              repository.source_kind === "demo"
                ? () => openChangeView("Watch")
                : undefined
            }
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
            openSource={(path, line, versionId) => {
              const targetNavigation = resolveSnapshotSourceNavigation({
                path,
                line,
                versionId,
                currentVersionId: version.id,
                snapshots,
                latestVersionId: repository.latest_version?.id,
              });
              if (!targetNavigation) return;
              if (targetNavigation.kind === "current") {
                showAdvanced(targetNavigation.source);
              } else {
                openSnapshotSource(
                  targetNavigation.versionId,
                  targetNavigation.source,
                );
              }
            }}
            askSource={(question, depth, source, sourceVersion) => {
              if (sourceVersion !== version.id) {
                openSnapshotQuestion(sourceVersion, {
                  question,
                  depth,
                  source,
                });
                return;
              }
              setLessonReturn(undefined);
              setLessonQuestion({ question, depth, source });
              setAtlasView("ask");
              setTab("Today");
            }}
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
                The indexed comparison does not support a guided change lesson.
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
          <CodeGuide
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
                  ? lesson.id.replaceAll("-", " ")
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
        data-secondary={!(tab === "Today" && atlasView !== "ask")}
        onToggle={(event) => setAdvancedOpen(event.currentTarget.open)}
      >
        <summary className="fg-engineering-entry">
          <span>
            <strong>Files and dependencies</strong>
            <small>Browse source code, search or practice</small>
          </span>
        </summary>
        <SourceExplorer
          base={base}
          versionId={version.id}
          enabled={advancedOpen}
        />
      </details>
    </>
  );
}

function EmbeddingStatus({ path }: { path: string }) {
  const coverage = useQuery({
    queryKey: [path],
    queryFn: () =>
      api<{
        total: number;
        ready: number | null;
        reason: "limit" | "provider" | null;
        provider_key: string | null;
        batch: number;
      }>(path),
    enabled: false,
    retry: false,
  });
  const resume = useMutation({
    mutationFn: (key: string) =>
      api(path, {
        method: "POST",
        body: JSON.stringify({ provider_key: key, confirm: true }),
      }),
    onSettled: () => coverage.refetch(),
  });
  const data = coverage.data;
  const busy = coverage.isFetching || resume.isPending;
  return (
    <div className="space-y-2 border-t border-line pt-3 text-xs">
      <button
        type="button"
        className="action"
        disabled={busy}
        onClick={() => coverage.refetch()}
      >
        Check semantic search
      </button>
      <div role="status">
        {busy
          ? "Checking this revision…"
          : data &&
            !coverage.error &&
            (data.ready === null ? (
              `Indexed ${data.total} sections. Check embedding settings and sharing permissions to see coverage.`
            ) : (
              <>
                {data.ready} of {data.total} sections embedded.
                {data.reason === "limit" && " Batch limit reached."}
                {data.reason === "provider" &&
                  " The provider could not complete the batch. Check settings or quota."}
              </>
            ))}
      </div>
      {data &&
        !coverage.error &&
        data.ready !== null &&
        data.ready < data.total &&
        data.provider_key && (
          <button
            type="button"
            className="action"
            disabled={busy}
            onClick={() => {
              if (
                data.provider_key &&
                window.confirm(
                  `Send up to ${data.batch} missing source sections to your configured embedding provider? This may use quota or incur charges.`,
                )
              )
                resume.mutate(data.provider_key);
            }}
          >
            Resume embeddings
          </button>
        )}
      <Issue error={coverage.error ?? resume.error} />
    </div>
  );
}

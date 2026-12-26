export type Job = {
  id: string;
  repository_id: string;
  version_id: string | null;
  status: "queued" | "running" | "succeeded" | "failed";
  stage: string;
  error_message: string | null;
  indexing_metrics: {
    files: number;
    parsed: number;
    reused: number;
    prepare_ms: number;
  } | null;
};
export type Handle = { repository_id: string; job_id: string };
export type Version = {
  id: string;
  commit_sha: string;
  branch: string | null;
  published_at: string;
  snapshot_hash: string | null;
  worktree_changes: unknown[] | null;
  change_inventory: {
    previous_version_id: string | null;
    files: { added: string[]; modified: string[]; removed: string[] };
    limitations: string[];
  } | null;
  indexing_metrics: {
    files: number;
    parsed: number;
    reused: number;
    prepare_ms: number;
  } | null;
};
export type Repository = {
  id: string;
  name: string;
  source_key: string;
  source_kind: string;
  local_path: string | null;
  allow_remote_source: boolean;
  latest_version: Version | null;
  latest_job: Job | null;
};
export function revisionLabel(
  version: Pick<Version, "commit_sha" | "snapshot_hash"> & {
    branch?: string | null;
  },
  includeBranch = false,
) {
  if (version.snapshot_hash && version.commit_sha === "0".repeat(40))
    return `Folder ${version.snapshot_hash.slice(0, 10)}`;
  const identity = version.snapshot_hash
    ? `Worktree ${version.snapshot_hash.slice(0, 10)}`
    : `Commit ${version.commit_sha.slice(0, 10)}`;
  return includeBranch
    ? `${identity} · ${version.branch ?? "Detached HEAD"}`
    : identity;
}
export type SourceFile = { id: string; path: string; language: string };
export type SourceSlice = SourceFile & {
  text: string;
  start_line: number;
  end_line: number;
  total_lines: number;
};
export type GraphNode = {
  id: string;
  kind: string;
  label: string;
  path: string | null;
  start_line: number | null;
  end_line: number | null;
  provenance: string;
};
export type GraphEdge = {
  id: string;
  source: string;
  target: string;
  kind: string;
  provenance: string;
  path: string;
  start_line: number;
  end_line: number;
};
export type Graph = {
  nodes: GraphNode[];
  edges: GraphEdge[];
  truncated: boolean;
};

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...options?.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : undefined;
    throw new ApiError(
      body?.message ??
        detail ??
        (response.status >= 500
          ? "The local API returned an error. Check that it is running."
          : `Request failed (${response.status}).`),
      response.status,
    );
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

/** These endpoints return UUID-ordered pages with an exclusive cursor. */
export async function allPages<T extends { id: string }>(
  path: string,
  signal: AbortSignal,
): Promise<T[]> {
  const rows: T[] = [];
  const params = new URLSearchParams({ limit: "200" });
  while (true) {
    const page = await api<T[]>(path + "?" + params, { signal });
    rows.push(...page);
    if (page.length < 200) return rows;
    const cursor = page[page.length - 1].id;
    if (cursor === params.get("after"))
      throw new Error("The project list could not advance.");
    params.set("after", cursor);
  }
}

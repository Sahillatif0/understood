export type Job = {
  id: string;
  repository_id: string;
  version_id: string | null;
  status: "queued" | "running" | "succeeded" | "failed";
  stage: string;
  error_message: string | null;
};
export type Handle = { repository_id: string; job_id: string };
export type Version = {
  id: string;
  commit_sha: string;
  branch: string | null;
  snapshot_hash: string | null;
  worktree_changes: unknown[] | null;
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

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...options?.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(
      body?.message ??
        "The local API is unavailable. Check that it is running.",
    );
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

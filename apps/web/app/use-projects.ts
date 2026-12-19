import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  allPages,
  api,
  type Handle,
  type Repository,
  type Version,
} from "./api";
import { ruleKey } from "./behavior-rules";
import { storageKey } from "./codebase-qa";

export function useProjects(onDeleted: (id: string) => void) {
  const client = useQueryClient();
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
      client.setQueryData<Repository[]>(["repositories"], (old) =>
        old?.filter((item) => item.id !== id),
      );
      onDeleted(id);
      return client.invalidateQueries({ queryKey: ["repositories"] });
    },
  });
  return {
    repositories,
    sharing,
    requestedRefresh,
    refresh,
    cleanupError,
    remove,
  };
}
export function useSnapshots(repository?: Repository) {
  const latestVersion = repository?.latest_version;
  const snapshots = useQuery({
    queryKey: ["worktree-snapshots", repository?.id, latestVersion?.id],
    queryFn: ({ signal }) =>
      allPages<Version>(`/repositories/${repository?.id}/versions`, signal),
    enabled: !!latestVersion,
    placeholderData: (previous, query) =>
      query?.queryKey[1] === repository?.id ? previous : undefined,
  });
  return snapshots;
}

import { useMutation } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, type Handle } from "./api";
import { Issue } from "./issue";

type Preview = {
  path: string;
  selection: string | null;
  git: boolean;
  files: string[];
  excluded: string[];
};

function FileList({ label, paths }: { label: string; paths: string[] }) {
  return (
    <details>
      <summary className="cursor-pointer">
        {label} ({paths.length})
      </summary>
      <ul className="max-h-40 overflow-auto font-mono text-xs">
        {paths.map((path) => (
          <li key={path}>{path}</li>
        ))}
      </ul>
    </details>
  );
}

export function LocalFolder({
  roots,
  onImport,
}: {
  roots: string[];
  onImport: (id: string) => Promise<void>;
}) {
  const [approved, setApproved] = useState(false);
  const submit = useMutation({
    mutationFn: ({ path, selection }: Preview) =>
      api<Handle>("/repositories/local", {
        method: "POST",
        body: JSON.stringify({ path, selection, authorized: approved }),
      }),
    onSuccess: (result) => onImport(result.repository_id),
  });
  const preview = useMutation({
    mutationFn: (path?: string) =>
      api<Preview | null>("/local-repository-access/preview", {
        method: "POST",
        body: JSON.stringify({ path }),
      }),
    onMutate: () => {
      setApproved(false);
      submit.reset();
    },
  });
  const folder = preview.data;
  const busy = preview.isPending || submit.isPending;
  return (
    <div className="grid min-w-0 gap-3 [overflow-wrap:anywhere]">
      <p>
        Choose a trusted project on this computer. Git is optional. Understood
        reads files locally to prepare the preview.
      </p>
      <button
        type="button"
        className="action justify-self-start"
        disabled={busy}
        onClick={() => preview.mutate(undefined)}
      >
        {preview.isPending ? "Waiting for folder preview…" : "Browse folders"}
      </button>
      {roots.length > 0 && (
        <label className="field">
          Approved folders
          <select
            value=""
            disabled={busy}
            onChange={(event) => preview.mutate(event.target.value)}
          >
            <option value="" disabled>
              Choose a folder
            </option>
            {roots.map((root) => (
              <option key={root} value={root}>
                {root}
              </option>
            ))}
          </select>
        </label>
      )}
      <Issue error={preview.error} />
      {folder && (
        <>
          <p role="status">
            <strong>{folder.git ? "Git repository" : "Project folder"}</strong>
            <br />
            {folder.path}
          </p>
          <FileList label="Ready to index" paths={folder.files} />
          <FileList label="Excluded" paths={folder.excluded} />
          <p className="text-muted">
            Unsupported files, generated folders and detected secrets are
            skipped. Git may omit ignored files from both lists. Check for
            sensitive code before importing.
          </p>
          {folder.files.length === 0 ? (
            <p>No supported source files found. Choose another folder.</p>
          ) : (
            <>
              <label className="flex items-start gap-2">
                <input
                  type="checkbox"
                  checked={approved}
                  onChange={(event) => setApproved(event.target.checked)}
                />
                Allow Understood to read this folder for indexing and future
                refreshes. External sharing is separate.
              </label>
              <button
                type="button"
                className="action primary justify-self-start"
                disabled={busy || !approved}
                onClick={() => submit.mutate(folder)}
              >
                {submit.isPending ? "Importing…" : "Import project"}
              </button>
              <Issue error={submit.error} />
            </>
          )}
        </>
      )}
    </div>
  );
}

export function AutoRefresh({
  id,
  path,
  hash,
  paused,
  refresh,
}: {
  id: string;
  path: string;
  hash: string;
  paused: boolean;
  refresh: (id: string) => void;
}) {
  const [enabled, setEnabled] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  useEffect(() => {
    if (!enabled || paused) return;
    const controller = new AbortController();
    let checking = false;
    const timer = window.setInterval(async () => {
      if (document.hidden || checking) return;
      checking = true;
      try {
        const current = await api<{ hash: string }>(
          "/local-repository-access/preview",
          {
            method: "POST",
            body: JSON.stringify({ path, fingerprint_only: true }),
            signal: controller.signal,
          },
        );
        if (!controller.signal.aborted && current.hash !== hash) refresh(id);
      } catch (reason) {
        if (!controller.signal.aborted) {
          setEnabled(false);
          setError(
            reason instanceof Error
              ? reason
              : new Error("Folder check failed."),
          );
        }
      } finally {
        checking = false;
      }
    }, 30000);
    return () => {
      window.clearInterval(timer);
      controller.abort();
    };
  }, [enabled, paused, path, hash, refresh, id]);
  return (
    <>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={enabled}
          onChange={(event) => {
            setError(null);
            setEnabled(event.target.checked);
          }}
        />
        Auto-refresh every 30 seconds while this project is open and visible
      </label>
      {enabled && paused && <p>Auto-refresh paused until indexing succeeds.</p>}
      <Issue error={error} />
    </>
  );
}

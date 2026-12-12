"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, type SourceFile, type SourceSlice } from "./api";
import { FunctionWalkthrough } from "./search-panel";

const WALKTHROUGH_EXTENSIONS = [
  ".py",
  ".js",
  ".jsx",
  ".ts",
  ".tsx",
  ".mjs",
  ".cjs",
];

export function CodeDrawer({
  base,
  target,
  onClose,
  onOpenFullWorkspace,
}: {
  base: string;
  target: { path: string; line: number } | null;
  onClose: () => void;
  onOpenFullWorkspace?: (path: string, line: number) => void;
}) {
  const [start, setStart] = useState(1);

  useEffect(() => {
    if (target) {
      // Show 10 lines of leading context so function signatures and imports are visible.
      setStart(Math.max(1, target.line - 10));
    }
  }, [target]);

  useEffect(() => {
    if (!target) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [target, onClose]);

  const fileQuery = useQuery({
    queryKey: [base, "file-at", target?.path],
    queryFn: () =>
      api<SourceFile>(
        `${base}/file-at?${new URLSearchParams({ path: target!.path })}`,
      ),
    enabled: Boolean(target?.path),
  });

  const sliceQuery = useQuery({
    queryKey: [base, "drawer-slice", fileQuery.data?.id, start],
    queryFn: () =>
      api<SourceSlice>(
        `${base}/files/${fileQuery.data!.id}?start=${start}&end=${start + 150}`,
      ),
    enabled: Boolean(fileQuery.data?.id),
  });

  if (!target) return null;

  const canWalk = WALKTHROUGH_EXTENSIONS.some((ext) =>
    target.path.toLowerCase().endsWith(ext),
  );

  return (
    <aside
      className="fixed inset-y-0 right-0 z-50 flex w-full max-w-2xl flex-col border-l border-line bg-bg shadow-2xl"
      aria-label={`Source code inspector for ${target.path}`}
      role="dialog"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-panel px-4 py-3">
        <div className="min-w-0">
          <p className="text-[11px] uppercase tracking-wide text-muted">
            Source Inspector · Line {target.line}
          </p>
          <h2
            className="truncate font-mono text-sm font-semibold"
            title={target.path}
          >
            {target.path}
          </h2>
        </div>
        <div className="flex items-center gap-2">
          {onOpenFullWorkspace && (
            <button
              type="button"
              className="action text-xs"
              onClick={() => {
                onOpenFullWorkspace(target.path, target.line);
                onClose();
              }}
            >
              Open in workspace
            </button>
          )}
          <button
            type="button"
            className="action text-xs"
            onClick={onClose}
            aria-label="Close source inspector"
          >
            Close
          </button>
        </div>
      </div>

      {canWalk && (
        <div className="border-b border-line bg-panel/40">
          <FunctionWalkthrough
            key={`${target.path}:${target.line}`}
            base={base}
            item={{ path: target.path, start_line: target.line }}
          />
        </div>
      )}

      {sliceQuery.data && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2 text-xs text-muted">
          <span>
            Lines {sliceQuery.data.start_line}–{sliceQuery.data.end_line} of{" "}
            {sliceQuery.data.total_lines}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              className="action"
              disabled={start <= 1}
              onClick={() => setStart(Math.max(1, start - 120))}
            >
              Previous
            </button>
            <button
              type="button"
              className="action"
              onClick={() => setStart(Math.max(1, target.line - 10))}
            >
              Line {target.line}
            </button>
            <button
              type="button"
              className="action"
              disabled={sliceQuery.data.end_line >= sliceQuery.data.total_lines}
              onClick={() => setStart(sliceQuery.data.end_line + 1)}
            >
              Next
            </button>
          </div>
        </div>
      )}

      <div className="flex-1 overflow-auto p-3">
        {(fileQuery.isPending || sliceQuery.isPending) && (
          <p className="p-3 text-sm text-muted" role="status">
            Loading indexed source…
          </p>
        )}
        {(fileQuery.isError || sliceQuery.isError) && (
          <p className="p-3 text-sm text-warn" role="alert">
            Could not load {target.path} from this snapshot.
          </p>
        )}
        {sliceQuery.data && (
          <pre className="font-mono text-xs leading-6">
            <code>
              {sliceQuery.data.text.split("\n").map((lineText, idx) => {
                const lineNum = sliceQuery.data.start_line + idx;
                const isTarget = lineNum === target.line;
                return (
                  <span
                    key={lineNum}
                    className={`block px-2 ${
                      isTarget
                        ? "rounded bg-accent/20 font-semibold border-l-2 border-accent"
                        : ""
                    }`}
                  >
                    <span className="mr-4 inline-block w-10 select-none text-right text-muted">
                      {lineNum}
                    </span>
                    {lineText}
                  </span>
                );
              })}
            </code>
          </pre>
        )}
      </div>
    </aside>
  );
}

"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import {
  api,
  revisionLabel,
  type SourceFile,
  type SourceSlice,
  type Version,
} from "./api";
import type { TeachingCitation } from "./teaching";

export function SourcePreview({
  root,
  citation,
  version,
  latestPublishedId,
  close,
}: {
  root: string;
  citation: TeachingCitation;
  version?: Version;
  latestPublishedId?: string;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    const trigger = document.activeElement;
    element?.showModal();
    return () => {
      element?.close();
      if (trigger instanceof HTMLElement && trigger.isConnected)
        trigger.focus();
    };
  }, []);
  const base = `${root}/${citation.version_id}`;
  const sourceTitle =
    citation.side === "before"
      ? "Earlier source"
      : citation.version_id === latestPublishedId
        ? "Current source"
        : "Historical target source";
  const query = useQuery({
    queryKey: [base, "change-source", citation.path, citation.start_line],
    queryFn: async () => {
      const file = await api<SourceFile>(
        `${base}/file-at?path=${encodeURIComponent(citation.path)}`,
      );
      return api<SourceSlice>(
        `${base}/files/${file.id}?start=${citation.start_line}`,
      );
    },
  });
  return (
    <dialog
      ref={dialog}
      onKeyDown={(event) => event.stopPropagation()}
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
      aria-label={sourceTitle}
      className="fg-source-dialog fixed right-4 bottom-4 z-20 m-0 ml-auto w-[min(42rem,calc(100%-2rem))] rounded-lg border border-line bg-panel p-4 text-white shadow-xl"
    >
      <div className="mb-3 flex items-start justify-between gap-3">
        <h3 className="break-all text-sm font-semibold">
          {sourceTitle} · {citation.path}:{citation.start_line}
          <span className="block text-muted">
            {version ? revisionLabel(version, true) : citation.version_id}
          </span>
        </h3>
        <button type="button" className="action" onClick={close}>
          Close source
        </button>
      </div>
      {query.isPending && (
        <p role="status" className="mb-2 text-xs text-muted">
          Loading full file context…
        </p>
      )}
      {query.error && (
        <div role="alert" className="mb-2 flex items-center gap-2 text-warn">
          <span>{query.error.message}</span>
          <button
            type="button"
            className="action"
            onClick={() => query.refetch()}
          >
            Retry
          </button>
        </div>
      )}
      <pre className="max-h-[45vh] overflow-auto text-xs">
        {query.data?.text ?? citation.content}
      </pre>
    </dialog>
  );
}

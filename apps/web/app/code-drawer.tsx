"use client";

import { useQuery } from "@tanstack/react-query";
import { type KeyboardEvent, useLayoutEffect, useRef, useState } from "react";
import { ApiError, api, type SourceFile, type SourceSlice } from "./api";
import styles from "./code-drawer.module.css";
import { FunctionWalkthrough } from "./search-panel";

const PAGE_LINES = 150;
const WALKTHROUGH_EXTENSIONS = [
  ".py",
  ".js",
  ".jsx",
  ".ts",
  ".tsx",
  ".mjs",
  ".cjs",
];

type Target = { path: string; line: number; endLine?: number };
type DrawerProps = {
  base: string;
  onClose: () => void;
  besideAnswer?: boolean;
  revision?: string;
  opener?: HTMLButtonElement;
  onOpenFullWorkspace?: (path: string, line: number) => void;
};

export function CodeDrawer({
  target,
  ...props
}: DrawerProps & { target: Target | null }) {
  if (!target) return null;
  return (
    <SourceInspector
      key={`${props.base}:${target.path}:${target.line}`}
      target={target}
      {...props}
    />
  );
}

function keepFocus(event: KeyboardEvent<HTMLDialogElement>) {
  // Don't open workspace shortcuts behind the modal.
  event.stopPropagation();
  if (event.key !== "Tab") return;
  const stops = [
    ...event.currentTarget.querySelectorAll<HTMLElement>(
      'button, summary, a[href], input, select, textarea, [tabindex="0"]',
    ),
  ].filter(
    (el) =>
      el.tabIndex >= 0 &&
      !el.matches(":disabled") &&
      el.getClientRects().length,
  );
  const first = stops.at(0);
  const last = stops.at(-1);
  if (event.shiftKey ? event.target === first : event.target === last) {
    event.preventDefault();
    (event.shiftKey ? last : first)?.focus();
  }
}

function SourceInspector({
  base,
  target,
  onClose,
  onOpenFullWorkspace,
  besideAnswer = false,
  revision,
  opener,
}: DrawerProps & { target: Target }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const panel = useRef<HTMLElement>(null);
  const [docked, setDocked] = useState(
    () =>
      besideAnswer &&
      typeof window !== "undefined" &&
      window.matchMedia("(min-width: 64rem)").matches,
  );
  useLayoutEffect(() => {
    if (!besideAnswer) return;
    const media = window.matchMedia("(min-width: 64rem)");
    const update = () => setDocked(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, [besideAnswer]);
  const closeButton = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => {
    const element = dialog.current;
    const side = docked ? panel.current : null;
    const trigger = opener ?? document.activeElement;
    const root = document.documentElement;
    const overflow = root.style.overflow;
    if (element) {
      root.style.overflow = "hidden";
      element.showModal();
    }
    closeButton.current?.focus({ preventScroll: true });
    side?.scrollIntoView({ block: "nearest" });
    return () => {
      const restore = element || side?.contains(document.activeElement);
      if (element) {
        element.close();
        root.style.overflow = overflow;
      }
      if (restore && trigger instanceof HTMLElement && trigger.isConnected) {
        trigger.focus({ preventScroll: true });
      }
    };
  }, [docked, opener]);

  // Anchor every page to the original citation, not to line 1. A partial
  // page at the beginning must lead back to the same ten lines of context.
  const [page, setPage] = useState(0);
  const anchor = Math.max(1, target.line - 10);
  const rawStart = anchor + page * PAGE_LINES;
  const start = Math.max(1, rawStart);
  const lines = PAGE_LINES - (start - rawStart);
  const citedLine = useRef<HTMLSpanElement>(null);

  const fileQuery = useQuery({
    queryKey: [base, "file-at", target.path],
    queryFn: ({ signal }) =>
      api<SourceFile>(
        `${base}/file-at?${new URLSearchParams({ path: target.path })}`,
        { signal },
      ),
    retry: false,
  });

  const fileId = fileQuery.data?.id;
  const sliceQuery = useQuery({
    queryKey: [base, "drawer-slice", fileId, start, lines],
    queryFn: ({ signal }) =>
      api<SourceSlice>(
        `${base}/files/${fileId}?start=${start}&lines=${lines}`,
        { signal },
      ),
    enabled: Boolean(fileId) && !fileQuery.isError,
    retry: false,
  });

  const error = fileQuery.error ?? sliceQuery.error;
  const status = error instanceof ApiError ? error.status : undefined;
  const source = error ? undefined : sliceQuery.data;
  const atCitation = page === 0 && Boolean(source);
  useLayoutEffect(() => {
    if (atCitation) citedLine.current?.scrollIntoView({ block: "nearest" });
  }, [atCitation]);

  const canWalk = WALKTHROUGH_EXTENSIONS.some((ext) =>
    target.path.toLowerCase().endsWith(ext),
  );

  const label = `Source code inspector for ${target.path}`;
  const contents = (
    <>
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-line bg-panel px-4 py-3">
        <div className="min-w-0 max-w-full">
          <p className="text-[11px] uppercase tracking-wide text-muted">
            Source Inspector · Line {target.line}
            {revision && <span className="block normal-case">{revision}</span>}
          </p>
          <h2
            className="truncate font-mono text-sm font-semibold"
            title={target.path}
          >
            {target.path}
          </h2>
        </div>
        <div className="flex flex-wrap items-center gap-2">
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
            ref={closeButton}
            onClick={onClose}
            aria-label="Close source inspector"
          >
            Close
          </button>
        </div>
      </div>

      <section
        className={styles.content}
        aria-label="Source and walkthrough"
        // biome-ignore lint/a11y/noNoninteractiveTabindex: keyboard users need to scroll the source itself.
        tabIndex={0}
      >
        {canWalk && fileId && !error && (
          <div className="border-b border-line bg-panel/40">
            <FunctionWalkthrough
              base={base}
              item={{ path: target.path, start_line: target.line }}
            />
          </div>
        )}

        {fileId && !error && source?.total_lines !== 0 && (
          <nav
            aria-label="Source pages"
            className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2 text-xs text-muted"
          >
            <span aria-live="polite">
              {source &&
                `Lines ${source.start_line}–${source.end_line} of ${source.total_lines}`}
            </span>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="action"
                disabled={start <= 1}
                aria-disabled={!source || start <= 1}
                onClick={() => source && setPage(page - 1)}
              >
                Previous
              </button>
              <button
                type="button"
                className="action"
                onClick={() => {
                  if (page !== 0) setPage(0);
                  else citedLine.current?.scrollIntoView({ block: "center" });
                }}
              >
                Line {target.line}
              </button>
              <button
                type="button"
                className="action"
                disabled={source && source.end_line >= source.total_lines}
                aria-disabled={!source || source.end_line >= source.total_lines}
                onClick={() => source && setPage(page + 1)}
              >
                Next
              </button>
            </div>
          </nav>
        )}

        <div className="p-3">
          {error ? (
            <div className="space-y-2 p-3 text-sm" role="alert">
              {status === 404 ? (
                <p>This file was not found in this snapshot.</p>
              ) : status === 422 ? (
                <p>This source location is not available in this snapshot.</p>
              ) : (
                <>
                  <p>Could not load the indexed source.</p>
                  <button
                    className="action"
                    type="button"
                    onClick={() => {
                      if (fileQuery.isError) void fileQuery.refetch();
                      else void sliceQuery.refetch();
                    }}
                  >
                    Retry
                  </button>
                </>
              )}
            </div>
          ) : !source ? (
            <p className="p-3 text-sm text-muted" role="status">
              Loading indexed source…
            </p>
          ) : source.total_lines === 0 ? (
            <p className="p-3 text-sm text-muted" role="status">
              This file is empty.
            </p>
          ) : (
            <pre className={`${styles.listing} font-mono text-xs leading-6`}>
              <code>
                {source.text.split("\n").map((lineText, idx) => {
                  const lineNum = source.start_line + idx;
                  const isTarget = lineNum === target.line;
                  return (
                    <span
                      key={lineNum}
                      ref={isTarget ? citedLine : null}
                      aria-current={isTarget ? "location" : undefined}
                      data-cited={
                        lineNum > target.line &&
                        lineNum <= (target.endLine ?? target.line)
                          ? ""
                          : undefined
                      }
                    >
                      <span className="min-w-8 select-none text-right text-muted">
                        {lineNum}
                      </span>
                      <span>{lineText}</span>
                    </span>
                  );
                })}
              </code>
            </pre>
          )}
        </div>
      </section>
    </>
  );

  if (docked) {
    return (
      <aside
        ref={panel}
        className={`source-inspector ${styles.drawer} ${styles.inline}`}
        aria-label={label}
        onKeyDown={(event) => {
          if (event.key === "Escape") {
            event.stopPropagation();
            onClose();
          }
        }}
      >
        {contents}
      </aside>
    );
  }

  return (
    <dialog
      ref={dialog}
      className={`source-inspector ${styles.drawer}`}
      aria-modal="true"
      onKeyDown={keepFocus}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      aria-label={label}
    >
      {contents}
    </dialog>
  );
}

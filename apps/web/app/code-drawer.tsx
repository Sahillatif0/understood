"use client";

import { useQuery } from "@tanstack/react-query";
import {
  type KeyboardEvent,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { api, type SourceFile, type SourceSlice } from "./api";
import styles from "./code-drawer.module.css";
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

type Target = { path: string; line: number };
type DrawerProps = {
  base: string;
  onClose: () => void;
  onOpenFullWorkspace?: (path: string, line: number) => void;
};

export function CodeDrawer({
  target,
  ...props
}: DrawerProps & { target: Target | null }) {
  if (!target) return null;
  return (
    <SourceDialog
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

function SourceDialog({
  base,
  target,
  onClose,
  onOpenFullWorkspace,
}: DrawerProps & { target: Target }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => {
    const element = dialog.current;
    if (!element) return;
    const trigger = document.activeElement;
    const root = document.documentElement;
    const overflow = root.style.overflow;
    root.style.overflow = "hidden";
    element.showModal();
    closeButton.current?.focus({ preventScroll: true });
    return () => {
      element.close();
      root.style.overflow = overflow;
      if (trigger instanceof HTMLElement && trigger.isConnected) {
        trigger.focus({ preventScroll: true });
      }
    };
  }, []);

  const [start, setStart] = useState(1);

  useEffect(() => {
    // Show ten lines of context before the cited line.
    setStart(Math.max(1, target.line - 10));
  }, [target]);

  const fileQuery = useQuery({
    queryKey: [base, "file-at", target.path],
    queryFn: () =>
      api<SourceFile>(
        `${base}/file-at?${new URLSearchParams({ path: target.path })}`,
      ),
    enabled: Boolean(target.path),
  });

  const sliceQuery = useQuery({
    queryKey: [base, "drawer-slice", fileQuery.data?.id, start],
    queryFn: () =>
      api<SourceSlice>(
        `${base}/files/${fileQuery.data?.id}?start=${start}&end=${start + 150}`,
      ),
    enabled: Boolean(fileQuery.data?.id),
  });

  const canWalk = WALKTHROUGH_EXTENSIONS.some((ext) =>
    target.path.toLowerCase().endsWith(ext),
  );

  return (
    <dialog
      ref={dialog}
      className={styles.drawer}
      aria-modal="true"
      onKeyDown={keepFocus}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      aria-label={`Source code inspector for ${target.path}`}
    >
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-line bg-panel px-4 py-3">
        <div className="min-w-0 max-w-full">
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
            <div className="flex flex-wrap gap-2">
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
                disabled={
                  sliceQuery.data.end_line >= sliceQuery.data.total_lines
                }
                onClick={() => setStart(sliceQuery.data.end_line + 1)}
              >
                Next
              </button>
            </div>
          </div>
        )}

        <div className="p-3">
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
            <pre className={`${styles.listing} font-mono text-xs leading-6`}>
              <code>
                {sliceQuery.data.text.split("\n").map((lineText, idx) => {
                  const lineNum = sliceQuery.data.start_line + idx;
                  const isTarget = lineNum === target.line;
                  return (
                    <span
                      key={lineNum}
                      aria-current={isTarget ? "location" : undefined}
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
    </dialog>
  );
}

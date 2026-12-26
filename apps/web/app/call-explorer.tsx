"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "./api";

type Step = {
  hop: number;
  caller: string;
  path: string;
  line: number;
  callee: string;
  target_path: string;
  target_line: number;
  inferred: boolean;
};

export function CallExplorer({
  base,
  origin,
  open,
}: {
  base: string;
  origin: { path: string; start_line: number; end_line: number };
  open: (path: string, line: number, opener: HTMLButtonElement) => void;
}) {
  const { path, start_line, end_line } = origin;
  const [index, setIndex] = useState(0);
  const trace = useQuery({
    queryKey: [base, "call-trace", path, start_line, end_line],
    queryFn: () =>
      api<Step[]>(`${base}/call-trace`, {
        method: "POST",
        body: JSON.stringify({ path, start_line, end_line }),
      }),
    enabled: false,
    retry: false,
  });
  const steps = trace.data;
  const step = steps?.[index];
  function link(label: string, file: string, line: number) {
    return (
      <button
        type="button"
        className="text-left text-accent underline [overflow-wrap:anywhere]"
        onClick={(event) => open(file, line, event.currentTarget)}
      >
        {label} ({file}:{line})
      </button>
    );
  }
  return (
    <div className="mt-3 space-y-2 text-sm [overflow-wrap:anywhere]">
      {!steps && (
        <button
          className="action"
          type="button"
          disabled={trace.isFetching}
          onClick={() => void trace.refetch()}
        >
          {trace.isFetching
            ? "Tracing calls..."
            : trace.isError
              ? "Retry local trace"
              : "Explore calls from this source"}
        </button>
      )}
      <p className="text-xs text-muted">
        {path}:{start_line} - {end_line} · Up to 4 levels and 12 calls, using
        the local index.
      </p>
      {trace.isError && <p role="alert">Could not load the call trace.</p>}
      {steps?.length === 0 && (
        <p role="status">
          No resolved calls found in these lines. Dynamic calls may be missing.
        </p>
      )}
      {steps && step && (
        <>
          <div aria-live="polite" className="space-y-1">
            <p>
              Call {index + 1} of {steps.length} · Level {step.hop}
            </p>
            <p>
              {link(step.caller, step.path, step.line)}{" "}
              {step.inferred ? "may call (inferred)" : "calls"}{" "}
              {link(step.callee, step.target_path, step.target_line)}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="action"
              disabled={index === 0}
              onClick={() => setIndex(index - 1)}
            >
              Previous call
            </button>
            <button
              type="button"
              className="action"
              disabled={index === steps.length - 1}
              onClick={() => setIndex(index + 1)}
            >
              Next call
            </button>
          </div>
        </>
      )}
    </div>
  );
}

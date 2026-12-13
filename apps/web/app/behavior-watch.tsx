"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, revisionLabel, type Version } from "./api";
import {
  type BehaviorRule,
  type Comparison,
  type EvidenceRange,
  type EvidenceSelection,
  type RuleRevision,
  readEvidence,
  readRules,
  ruleKey,
  ruleMarkdown,
  snapshotBase,
} from "./behavior-rules";

export type WatchSeed = {
  version: Version;
  evidence: EvidenceSelection;
  key: string;
};

const sampleRules = [
  {
    id: "sample-booking-cutoff",
    expected:
      "Bookings must be made at least 60 minutes before the appointment.",
    example: "A request 45 minutes before the appointment is rejected.",
    start_line: 3,
    end_line: 5,
  },
  {
    id: "sample-party-size",
    expected: "Party size must be a whole number between 1 and 6.",
    example: "A party of 6 is valid. A party of 7 is not.",
    start_line: 7,
    end_line: 9,
  },
] as const;

const inputClass =
  "w-full min-w-0 rounded-md border border-line bg-bg px-2 py-1.5 text-sm";
const notes = {
  excerpt_unchanged:
    "The exact excerpt was found once. This does not verify the whole behavior.",
  excerpt_changed:
    "The original excerpt is not present verbatim. Review the new source before updating the rule.",
  missing_file:
    "The original path is missing from this snapshot. It may have moved or been excluded from indexing.",
  ambiguous_excerpt:
    "The same excerpt appears more than once. Choose the correct evidence instead of guessing.",
};

function SourceExcerpt({
  title,
  source,
}: {
  title: string;
  source: EvidenceRange;
}) {
  return (
    <div className="min-w-0 rounded-md border border-line bg-bg p-3">
      <p className="mb-2 text-xs font-semibold">
        {title} · Lines {source.start_line}–{source.end_line}
      </p>
      <pre className="max-h-72 overflow-auto whitespace-pre-wrap text-xs [overflow-wrap:anywhere]">
        <code>{source.text}</code>
      </pre>
    </div>
  );
}

function RuleEditor({
  repoId,
  version,
  initial,
  previous,
  onSave,
  onCancel,
}: {
  repoId: string;
  version: Version;
  initial?: EvidenceSelection;
  previous?: RuleRevision;
  onSave: (revision: RuleRevision) => void;
  onCancel: () => void;
}) {
  const [expected, setExpected] = useState(previous?.expected ?? "");
  const [example, setExample] = useState(previous?.example ?? "");
  const [testReference, setTest] = useState(previous?.testReference ?? "");
  const [path, setPath] = useState(initial?.path ?? "");
  const [start, setStart] = useState(initial?.start_line.toString() ?? "");
  const [end, setEnd] = useState(initial?.end_line.toString() ?? "");
  const [selection, preview] = useState<EvidenceSelection>();
  const [confirmed, setConfirmed] = useState(false);
  const evidence = useQuery({
    queryKey: ["behavior-preview", repoId, version.id, selection],
    queryFn: ({ signal }) => {
      if (!selection) throw new Error("Choose a source range.");
      return readEvidence(repoId, version.id, selection, signal);
    },
    enabled: !!selection,
    retry: false,
  });
  const [decision, setDecision] = useState("");
  const changed = decision === "changed";
  const validReview =
    !previous ||
    decision === "retained" ||
    (changed &&
      (expected.trim() !== previous.expected ||
        example.trim() !== previous.example));
  function invalidate() {
    preview(undefined);
    setConfirmed(false);
  }
  const ready =
    !!evidence.data &&
    !evidence.isError &&
    confirmed &&
    validReview &&
    expected.trim() &&
    example.trim();

  return (
    <form
      className="space-y-3 rounded-md border border-line bg-panel p-3"
      onSubmit={(event) => {
        event.preventDefault();
        if (!ready || !evidence.data) return;
        const { id, commit_sha, snapshot_hash, published_at } = version;
        onSave({
          revision: { id, commit_sha, snapshot_hash, published_at },
          expected: expected.trim(),
          example: example.trim(),
          testReference: testReference.trim(),
          evidence: evidence.data,
          reviewedAt: new Date().toISOString(),
          outcome: previous
            ? changed
              ? "Behavior change confirmed"
              : "Expected behavior retained"
            : "Created",
        });
      }}
    >
      <h4 className="text-sm font-semibold">
        {previous ? "Review and pin new evidence" : "Save a behavior to watch"}
      </h4>
      <p className="text-xs text-muted">
        {revisionLabel(version)} · Use the narrowest source range that supports
        the rule.
      </p>
      {previous && (
        <label className="block text-sm">
          Review outcome
          <select
            className={inputClass}
            required
            value={decision}
            onChange={(event) => {
              setDecision(event.target.value);
              setConfirmed(false);
            }}
          >
            <option value="">Choose an outcome</option>
            <option value="retained">Expected behavior retained</option>
            <option value="changed">Behavior change confirmed</option>
          </select>
        </label>
      )}
      {previous && changed && !validReview && (
        <p className="text-xs text-muted">
          Update the expected behavior or example to describe the change.
        </p>
      )}
      <label className="block text-sm">
        Expected behavior
        <textarea
          className={inputClass}
          required
          maxLength={600}
          rows={2}
          value={expected}
          onChange={(event) => {
            setExpected(event.target.value);
            setConfirmed(false);
          }}
        />
      </label>
      <label className="block text-sm">
        Example input and expected outcome
        <textarea
          className={inputClass}
          required
          maxLength={1000}
          rows={2}
          value={example}
          onChange={(event) => {
            setExample(event.target.value);
            setConfirmed(false);
          }}
        />
      </label>
      <label className="block text-sm">
        Existing test reference (optional)
        <input
          className={inputClass}
          maxLength={500}
          value={testReference}
          onChange={(event) => setTest(event.target.value)}
          placeholder="tests/search.test.ts:42 or a test link"
        />
      </label>
      <label className="block text-sm">
        Source path
        <input
          className={inputClass}
          maxLength={1024}
          value={path}
          required
          onChange={(event) => {
            setPath(event.target.value);
            invalidate();
          }}
        />
      </label>
      <div className="grid grid-cols-2 gap-2">
        <label className="min-w-0 text-sm">
          Start line
          <input
            className={inputClass}
            type="number"
            min="1"
            step="1"
            required
            value={start}
            onChange={(event) => {
              setStart(event.target.value);
              invalidate();
            }}
          />
        </label>
        <label className="min-w-0 text-sm">
          End line
          <input
            className={inputClass}
            type="number"
            min="1"
            step="1"
            required
            value={end}
            onChange={(event) => {
              setEnd(event.target.value);
              invalidate();
            }}
          />
        </label>
      </div>
      <button
        type="button"
        className="action"
        disabled={!path.trim() || !start || !end || evidence.isFetching}
        onClick={() => {
          if (selection) void evidence.refetch();
          else
            preview({
              path: path.trim(),
              start_line: Number(start),
              end_line: Number(end),
            });
        }}
      >
        {evidence.isFetching ? "Loading source…" : "Preview evidence"}
      </button>
      {evidence.error && (
        <p role="alert" className="text-sm text-warn">
          {evidence.error.message}
        </p>
      )}
      {evidence.data && !evidence.isError && (
        <>
          <SourceExcerpt title="Selected evidence" source={evidence.data} />
          <label className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              className="mt-1"
              checked={confirmed}
              onChange={(event) => setConfirmed(event.target.checked)}
            />
            {changed
              ? "I verified the new behavior and example against this revision."
              : "I checked that this evidence supports the expected behavior."}
          </label>
        </>
      )}
      <div className="flex flex-wrap gap-2">
        <button
          type="submit"
          className="action fg-primary"
          disabled={!ready || evidence.isFetching}
        >
          {previous ? "Save reviewed revision" : "Save watched behavior"}
        </button>
        <button type="button" className="action" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function WatchCard({
  rule,
  repoId,
  targets,
  latestId,
  batchRevision,
  onReview,
  onRemove,
}: {
  rule: BehaviorRule;
  repoId: string;
  targets: Version[];
  latestId?: string;
  batchRevision?: number;
  onReview: (ruleRevision: RuleRevision, from: RuleRevision) => boolean;
  onRemove: () => void;
}) {
  const approved = rule.history[0];
  const choices = targets.filter(
    (version) =>
      version.id !== approved.revision.id &&
      Date.parse(version.published_at) >
        Date.parse(approved.revision.published_at),
  );
  const [selectedTarget, setTarget] = useState("");
  const [compared, setCompared] = useState("");
  const [review, setReview] = useState(false);
  const [ignoredBatch, ignoreBatch] = useState<number>();
  const latestChoice = choices.find((v) => v.id === latestId);
  const batchTarget =
    !review && batchRevision && batchRevision !== ignoredBatch
      ? latestChoice
      : undefined;
  const target =
    batchTarget ??
    choices.find((v) => v.id === selectedTarget) ??
    latestChoice ??
    choices[0];
  const comparedId = batchTarget?.id ?? compared;
  const [remove, setRemove] = useState(false);
  const [notice, setNotice] = useState("");
  const comparison = useQuery({
    queryKey: [
      "behavior-compare",
      repoId,
      approved.revision.id,
      approved.evidence,
      target?.id,
    ],
    queryFn: ({ signal }) =>
      api<Comparison>(
        `${snapshotBase(repoId, target?.id ?? "")}/compare-behavior-evidence`,
        {
          signal,
          method: "POST",
          body: JSON.stringify({
            baseline_version_id: approved.revision.id,
            path: approved.evidence.path,
            start_line: approved.evidence.start_line,
            end_line: approved.evidence.end_line,
          }),
        },
      ),
    enabled: !!target && comparedId === target.id,
    retry: false,
  });
  const result =
    target && comparedId === target.id ? comparison.data : undefined;
  const targetPreview = result?.target ?? result?.target_context;
  function exportRule() {
    const url = URL.createObjectURL(
      new Blob([ruleMarkdown(rule)], { type: "text/markdown;charset=utf-8" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = "understood-behavior.md";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setNotice("Markdown export prepared. Check the excerpts before sharing.");
  }

  return (
    <article className="min-w-0 space-y-3 rounded-lg border border-line bg-bg p-4 [overflow-wrap:anywhere]">
      <div>
        <p className="text-xs font-semibold text-muted">
          {approved.outcome} · {revisionLabel(approved.revision)}
        </p>
        <h3 className="mt-1 text-base font-semibold whitespace-pre-wrap">
          {approved.expected}
        </h3>
        <p className="mt-1 text-sm whitespace-pre-wrap">{approved.example}</p>
        {approved.testReference && (
          <p className="mt-1 text-xs text-muted">
            Test reference (not run): {approved.testReference}
          </p>
        )}
      </div>
      <details className="space-y-2">
        <summary className="cursor-pointer text-sm">
          Approved source and history ({rule.history.length})
        </summary>
        {rule.history.map((entry) => (
          <div key={entry.revision.id} className="space-y-1">
            <p className="font-mono text-xs">
              {entry.evidence.path} ·{" "}
              {entry.revision.snapshot_hash ?? entry.revision.commit_sha}
            </p>
            <SourceExcerpt title={entry.outcome} source={entry.evidence} />
            {entry !== approved && (
              <p className="text-sm whitespace-pre-wrap">
                {entry.expected}
                {"\n"}
                {entry.example}
              </p>
            )}
          </div>
        ))}
      </details>
      {target ? (
        <div className="flex flex-wrap items-end gap-2">
          <label className="min-w-0 text-sm">
            Compare with newer snapshot
            <select
              className={inputClass}
              value={target.id}
              disabled={review}
              onChange={(event) => {
                ignoreBatch(batchRevision);
                setTarget(event.target.value);
                setCompared("");
                setReview(false);
              }}
            >
              {choices.map((v) => (
                <option key={v.id} value={v.id}>
                  {revisionLabel(v, true)}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className="action"
            disabled={comparedId === target.id && comparison.isFetching}
            onClick={() => {
              if (comparedId === target.id) void comparison.refetch();
              else setCompared(target.id);
            }}
          >
            {comparedId === target.id && comparison.isFetching
              ? "Comparing…"
              : "Compare evidence"}
          </button>
        </div>
      ) : (
        <p className="text-xs text-muted">
          Re-index this repository to compare with a newer snapshot.
        </p>
      )}
      {target && comparedId === target.id && comparison.error && (
        <p role="alert" className="text-sm text-warn">
          {comparison.error.message}
        </p>
      )}
      {result && target && !comparison.isError && (
        <div className="space-y-3 rounded-lg border border-line bg-panel p-3">
          <div role="status">
            <p className="text-sm font-semibold">
              {result.state === "excerpt_unchanged"
                ? result.target?.start_line === result.baseline.start_line
                  ? "Evidence unchanged"
                  : "Evidence unchanged · reanchored"
                : "Needs review"}
            </p>
            <p className="text-xs text-muted">{notes[result.state]}</p>
          </div>
          <div className="grid min-w-0 gap-2 md:grid-cols-2">
            <SourceExcerpt title="Approved excerpt" source={result.baseline} />
            {targetPreview ? (
              <SourceExcerpt
                title={
                  result.target
                    ? "Matched excerpt"
                    : "Nearby lines only · not a match"
                }
                source={targetPreview}
              />
            ) : (
              <p className="text-sm text-muted">
                No candidate excerpt available at this path.
              </p>
            )}
          </div>
          {!review && (
            <button
              type="button"
              className="action"
              onClick={() => {
                setTarget(target.id);
                setCompared(target.id);
                ignoreBatch(batchRevision);
                setReview(true);
              }}
            >
              Review newer snapshot
            </button>
          )}
          {review && (
            <RuleEditor
              key={target.id}
              repoId={repoId}
              version={target}
              previous={approved}
              initial={{
                path: approved.evidence.path,
                start_line:
                  result.target?.start_line ?? approved.evidence.start_line,
                end_line: result.target?.end_line ?? approved.evidence.end_line,
              }}
              onSave={(newRevision) => {
                if (onReview(newRevision, approved)) {
                  ignoreBatch(batchRevision);
                  setCompared("");
                  setReview(false);
                  setNotice(
                    "Reviewed revision saved; prior evidence retained.",
                  );
                }
              }}
              onCancel={() => setReview(false)}
            />
          )}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="action" onClick={exportRule}>
          Export Markdown
        </button>
        <button
          type="button"
          className="action"
          onClick={() => setRemove(!remove)}
        >
          Remove rule
        </button>
        {remove && (
          <button type="button" className="action" onClick={onRemove}>
            Confirm removal
          </button>
        )}
      </div>
      {notice && (
        <p role="status" className="text-xs text-muted">
          {notice}
        </p>
      )}
    </article>
  );
}

export function BehaviorWatch({
  repoId,
  version,
  snapshots,
  latestId,
  seed,
  clearSeed,
  active,
  isDemo = false,
}: {
  repoId: string;
  version: Version;
  snapshots: Version[];
  latestId?: string;
  seed?: WatchSeed;
  clearSeed: () => void;
  active: boolean;
  isDemo?: boolean;
}) {
  const key = ruleKey(repoId);
  const [rules, setRules] = useState<BehaviorRule[]>([]);
  const [error, setError] = useState("");
  const [manual, setManual] = useState(false);
  const [status, setStatus] = useState("");
  const [batch, setBatch] = useState<{ snapshot: string; revision: number }>();
  useEffect(() => {
    function load() {
      try {
        setRules(readRules(key));
        setError("");
      } catch (e) {
        setRules([]);
        setError((e as Error).message);
      }
    }
    load();
    function onStorage(event: StorageEvent) {
      if (!event.key || event.key === key) load();
    }
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [key]);

  function update(revise: (old: BehaviorRule[]) => BehaviorRule[]) {
    try {
      const next = revise(readRules(key));
      localStorage.setItem(key, JSON.stringify(next));
      setRules(next);
      setError("");
      return true;
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Could not save in this browser.",
      );
      return false;
    }
  }
  function closeEditor() {
    setManual(false);
    clearSeed();
  }
  const options = [
    ...new Map([version, ...snapshots].map((v) => [v.id, v])).values(),
  ].sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at));
  const demoBaseline = isDemo
    ? options.find((v) => v.branch === "demo-before")
    : undefined;
  const latest = options.find((v) => v.id === latestId);
  const canCompareLatest =
    latest &&
    rules.some(
      ({ history: [entry] }) =>
        entry.revision.id !== latest.id &&
        Date.parse(entry.revision.published_at) <
          Date.parse(latest.published_at),
    );
  const missingExamples = sampleRules.some(
    (sample) => !rules.some((r) => r.id === sample.id),
  );
  const loadExample = useMutation({
    mutationFn: async (baseline: Version) => {
      const signal = AbortSignal.timeout(15_000);
      const { id, commit_sha, snapshot_hash, published_at } = baseline;
      return Promise.all(
        sampleRules.map(
          async (sample): Promise<BehaviorRule> => ({
            id: sample.id,
            history: [
              {
                revision: { id, commit_sha, snapshot_hash, published_at },
                expected: sample.expected,
                example: sample.example,
                testReference: "",
                outcome: "Created",
                reviewedAt: new Date().toISOString(),
                evidence: await readEvidence(
                  repoId,
                  id,
                  {
                    path: "src/booking.ts",
                    start_line: sample.start_line,
                    end_line: sample.end_line,
                  },
                  signal,
                ),
              },
            ],
          }),
        ),
      );
    },
    onSuccess: (examples) => {
      if (
        update((old) => {
          const additions = examples.filter(
            (sample) => !old.some((r) => r.id === sample.id),
          );
          if (old.length + additions.length > 20)
            throw new Error("Remove a rule before adding the sample rules.");
          return [...additions, ...old];
        })
      )
        setStatus("Sample rules saved from the original demo revision.");
    },
  });

  return (
    <div className="min-w-0 space-y-3 [overflow-wrap:anywhere]">
      <div className="space-y-1">
        <h3 className="text-base font-semibold">Watch a behavior</h3>
        <p className="text-sm text-muted">
          Save a rule with source evidence. After re-indexing, compare snapshots
          and review what changed.
        </p>
        <p className="text-xs text-muted">
          Saved in this browser only. No notifications, model calls, or tests
          run.
        </p>
      </div>
      {active && (
        <p role="status" className="text-xs text-muted">
          {status}
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm text-warn">
          {error}
        </p>
      )}
      {demoBaseline && missingExamples && (
        <div className="space-y-2 rounded-lg border border-line bg-bg p-3">
          <p className="text-sm">
            Start with two sample rules: the booking cutoff and the party-size
            limit.
          </p>
          <button
            type="button"
            className="action"
            disabled={loadExample.isPending}
            onClick={() => loadExample.mutate(demoBaseline)}
          >
            {loadExample.isPending ? "Loading rules…" : "Load sample rules"}
          </button>
          {loadExample.error && (
            <p role="alert" className="text-sm text-warn">
              {loadExample.error.message}
            </p>
          )}
        </div>
      )}
      {seed || manual ? (
        <RuleEditor
          key={seed?.key ?? version.id}
          repoId={repoId}
          version={seed?.version ?? version}
          initial={seed?.evidence}
          onCancel={closeEditor}
          onSave={(entry) => {
            if (
              update((old) => {
                if (old.length >= 20)
                  throw new Error(
                    "This repository has 20 watched behaviors. Remove one to add another.",
                  );
                return [{ id: crypto.randomUUID(), history: [entry] }, ...old];
              })
            ) {
              closeEditor();
              setStatus("Watched behavior saved.");
            }
          }}
        />
      ) : (
        <button
          type="button"
          className="action fg-primary"
          onClick={() => {
            setManual(true);
            setStatus("");
          }}
        >
          New watched behavior
        </button>
      )}
      {!rules.length && !error && !demoBaseline && (
        <p className="text-sm text-muted">
          No watched behaviors yet. Start with a rule a teammate might
          accidentally change.
        </p>
      )}
      {canCompareLatest && (
        <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3">
          <button
            type="button"
            className="action fg-primary"
            onClick={() => {
              setBatch((previous) => ({
                snapshot: latest.id,
                revision: (previous?.revision ?? 0) + 1,
              }));
              setStatus(
                "Comparing eligible saved rules with the latest snapshot.",
              );
            }}
          >
            Compare all with latest
          </button>
          <p className="text-xs text-muted">
            Open reviews stay on the snapshot you chose.
          </p>
        </div>
      )}
      {rules.map((rule) => (
        <WatchCard
          key={rule.id}
          rule={rule}
          repoId={repoId}
          targets={options}
          latestId={latestId}
          batchRevision={
            batch?.snapshot === latestId ? batch?.revision : undefined
          }
          onRemove={() => {
            if (update((old) => old.filter((r) => r.id !== rule.id)))
              setStatus("Watched behavior removed.");
          }}
          onReview={(entry, from) =>
            update((old) => {
              const current = old.find((r) => r.id === rule.id);
              if (current?.history[0]?.revision.id !== from.revision.id) {
                throw new Error(
                  "This rule changed in another tab. Compare again before saving.",
                );
              }
              if (current.history.length >= 25)
                throw new Error(
                  "This rule has reached 25 reviewed revisions. Export it before starting a new rule.",
                );
              return old.map((r) =>
                r.id === rule.id ? { ...r, history: [entry, ...r.history] } : r,
              );
            })
          }
        />
      ))}
    </div>
  );
}

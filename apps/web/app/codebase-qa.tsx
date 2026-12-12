"use client";

import {
  skipToken,
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { type FormEvent, useEffect, useId, useState } from "react";
import { api, revisionLabel, type Version } from "./api";
import { useDepth } from "./depth-context";
import {
  type QuestionBlock,
  QuestionTeaching,
  type TeachingClaim,
} from "./question-teaching";
import { SourcePreview } from "./source-preview";
import type { TeachingVisual } from "./teaching-director";

type Citation = {
  id: string;
  path: string;
  start_line: number;
  end_line: number;
  text: string;
};

type AnswerResponse = {
  mode: string;
  answer: string;
  citations: Citation[];
  insufficient_evidence: boolean;
  generation_error?: string | null;
  claims?: TeachingClaim[];
  uncertainties?: string[];
  teaching?: QuestionBlock[];
  visual?: TeachingVisual | null;
  cached?: boolean;
};

type Turn = {
  id: string;
  question: string;
  response: AnswerResponse;
};

type Session = { input: string; thread: Turn[] };
const emptySession: Session = { input: "", thread: [] };

type SavedLesson = Turn & {
  savedAt: string;
  // Legacy lessons carry no snapshot. Their excerpts remain readable, not links.
  versionId?: string;
};

const STARTER_QUESTIONS = [
  "How does a request or main action flow through this project?",
  "Where is data stored, queried, or mutated?",
  "How are errors, validation, or access permissions handled?",
  "What are the main entry points and how do they connect?",
];

function storageKey(repoId: string) {
  return `understood:saved-lessons:${repoId}`;
}

function readLessons(repoId: string): SavedLesson[] {
  const raw = window.localStorage.getItem(storageKey(repoId));
  if (raw === null) return [];
  const items = JSON.parse(raw);
  if (
    !Array.isArray(items) ||
    !items.every(
      (item) =>
        typeof item?.id === "string" &&
        typeof item.question === "string" &&
        typeof item.savedAt === "string" &&
        typeof item.response?.answer === "string" &&
        Array.isArray(item.response.citations) &&
        item.response.citations.every(
          (cite: Citation) =>
            typeof cite?.path === "string" &&
            Number.isInteger(cite.start_line) &&
            Number.isInteger(cite.end_line) &&
            (cite.text == null || typeof cite.text === "string"),
        ),
    )
  ) {
    throw new Error("Invalid saved lessons");
  }
  return items;
}

function CitationButton({
  cite,
  onOpen,
}: {
  cite: Citation;
  onOpen: () => void;
}) {
  const range = `${cite.start_line}–${cite.end_line}`;
  return (
    <button
      type="button"
      aria-label={`${cite.path}:${range}`}
      className="action min-w-0 max-w-full flex-wrap gap-2 py-2 text-left font-mono text-xs"
      onClick={onOpen}
    >
      <span className="min-w-0 flex-1 whitespace-normal [overflow-wrap:anywhere]">
        {cite.path}
      </span>
      <span className="shrink-0 rounded border border-line px-1.5 py-0.5 whitespace-nowrap">
        {cite.start_line === cite.end_line
          ? `Line ${cite.start_line}`
          : `Lines ${range}`}
      </span>
    </button>
  );
}

export function CodebaseQA({
  repoId,
  version,
  snapshots,
  latestPublishedId,
  base,
  open,
}: {
  repoId: string;
  version: Version;
  snapshots: Version[];
  latestPublishedId?: string;
  base: string;
  open: (path: string, line: number) => void;
}) {
  const { depth } = useDepth();
  const id = useId();
  const [view, setView] = useState<"ask" | "saved">("ask");
  // Keep unsaved work only in this workspace's memory, scoped to this revision.
  const client = useQueryClient();
  const sessionKey = [base, "qa-session"];
  const { data: session = emptySession } = useQuery<Session>({
    queryKey: sessionKey,
    queryFn: skipToken,
    gcTime: 30 * 60_000,
  });
  const pending = useIsMutating({ mutationKey: sessionKey }) > 0;
  const { thread } = session;
  // Cache notifications are batched; controlled inputs need synchronous feedback.
  const [draft, setDraft] = useState<string>();
  const input = draft ?? session.input;
  function edit(value: string) {
    setDraft(value);
    client.setQueryData<Session>(sessionKey, (prev = emptySession) => ({
      ...prev,
      input: value,
    }));
  }
  const [saved, setSaved] = useState<SavedLesson[]>([]);
  const [storageError, setStorageError] = useState("");
  const [preview, setPreview] = useState<{
    citation: Citation;
    version: Version;
  }>();

  useEffect(() => {
    function load() {
      try {
        setSaved(readLessons(repoId));
        setStorageError("");
      } catch {
        setStorageError(
          "Could not read saved lessons. Check browser storage before saving.",
        );
      }
    }
    const sync = (event: StorageEvent) => {
      if (event.key === null || event.key === storageKey(repoId)) load();
    };
    load();
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, [repoId]);

  function changeSaved(update: (items: SavedLesson[]) => SavedLesson[]) {
    try {
      const next = update(readLessons(repoId));
      if (next.length > 30) {
        setStorageError(
          "This repository has 30 saved lessons. Remove one to save another.",
        );
        return;
      }
      window.localStorage.setItem(storageKey(repoId), JSON.stringify(next));
      setSaved(next);
      setStorageError("");
    } catch {
      setStorageError(
        "Could not update saved lessons. Check browser storage and try again.",
      );
    }
  }

  const ask = useMutation({
    mutationKey: sessionKey,
    mutationFn: (question: string) =>
      api<AnswerResponse>(`${base}/questions`, {
        method: "POST",
        body: JSON.stringify({
          question,
          director: true,
          depth,
        }),
      }),
    onSuccess: (response, question) => {
      const reply = { id: crypto.randomUUID(), question, response };
      client.setQueryData<Session>(sessionKey, (prev = emptySession) => ({
        thread: [reply, ...prev.thread.slice(0, 29)],
        input: prev.input.trim() === question ? "" : prev.input,
      }));
      setDraft((current) =>
        current?.trim() === question ? undefined : current,
      );
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const q = input.trim();
    if (!q || pending) return;
    ask.mutate(q);
  };

  const toggleSave = (item: Turn) => {
    changeSaved((items) =>
      items.some((s) => s.id === item.id)
        ? items.filter((s) => s.id !== item.id)
        : [
            {
              ...item,
              versionId: version.id,
              savedAt: new Date().toISOString(),
            },
            ...items,
          ],
    );
  };

  return (
    <section
      className="space-y-4 rounded-xl border border-line bg-panel/50 p-5"
      data-workbench-ask=""
      aria-label="Ask the codebase and saved lessons"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
        <div>
          <p className="text-xs uppercase tracking-wider text-muted">
            Source-grounded Q&amp;A
          </p>
          <h2 className="text-xl font-semibold">Ask &amp; Saved Lessons</h2>
        </div>
        <div
          className="flex flex-wrap gap-2"
          role="tablist"
          aria-label="Questions and saved lessons"
        >
          {(["ask", "saved"] as const).map((tab) => (
            <button
              key={tab}
              type="button"
              role="tab"
              id={`${id}-${tab}-tab`}
              aria-controls={`${id}-${tab}`}
              aria-selected={view === tab}
              tabIndex={view === tab ? 0 : -1}
              className={`action ${view === tab ? "fg-primary" : ""}`}
              onClick={() => setView(tab)}
              onKeyDown={(event) => {
                let next: typeof view;
                if (event.key === "Home") next = "ask";
                else if (event.key === "End") next = "saved";
                else if (
                  event.key === "ArrowLeft" ||
                  event.key === "ArrowRight"
                ) {
                  next = tab === "ask" ? "saved" : "ask";
                } else return;
                event.preventDefault();
                setView(next);
                document.getElementById(`${id}-${next}-tab`)?.focus();
              }}
            >
              {tab === "ask"
                ? `Ask (${thread.length})`
                : `Saved Lessons (${saved.length})`}
            </button>
          ))}
        </div>
      </div>

      {storageError && (
        <p role="alert" className="text-sm text-warn">
          {storageError}
        </p>
      )}
      <div
        id={`${id}-ask`}
        role="tabpanel"
        aria-labelledby={`${id}-ask-tab`}
        hidden={view !== "ask"}
        className="space-y-4 [overflow-wrap:anywhere]"
      >
        <form onSubmit={submit} className="flex flex-wrap gap-2">
          <input
            type="text"
            value={input}
            onChange={(event) => edit(event.target.value)}
            placeholder="Ask anything about how this repository works…"
            aria-label="Ask a question about this repository"
            className="min-w-0 flex-1 rounded-lg border border-line bg-bg px-3 py-2 text-sm"
          />
          <button
            type="submit"
            className="action fg-primary"
            disabled={pending || !input.trim()}
          >
            {pending ? "Searching source…" : "Ask"}
          </button>
        </form>

        <span role="status" className="sr-only">
          {pending
            ? "Searching source…"
            : thread[0] &&
              `Answer ready for ${thread[0].question}. ${thread[0].response.citations.length} citations.`}
        </span>

        {thread.length === 0 && (
          <div className="space-y-2">
            <p className="text-xs text-muted">
              Starter questions grounded in indexed code:
            </p>
            <div className="flex flex-wrap gap-2">
              {STARTER_QUESTIONS.map((q) => (
                <button
                  key={q}
                  type="button"
                  className="action text-xs"
                  disabled={pending}
                  onClick={() => ask.mutate(q)}
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        {ask.error && (
          <p role="alert" className="text-sm text-warn">
            {ask.error.message}
          </p>
        )}

        <div className="space-y-4">
          {thread.map((turn, index) => {
            const isSaved = saved.some((s) => s.id === turn.id);
            return (
              <article
                key={turn.id}
                className="space-y-3 rounded-lg border border-line bg-bg p-4"
              >
                {thread.length > 1 && (
                  <p className="text-xs font-semibold text-muted">
                    Question {thread.length - index}
                    {index === 0 && " · Latest answer"}
                  </p>
                )}
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h3 className="text-sm font-semibold">{turn.question}</h3>
                  <button
                    type="button"
                    className="action text-xs"
                    onClick={() => toggleSave(turn)}
                  >
                    {isSaved ? "Saved ✓" : "Save lesson"}
                  </button>
                </div>
                {turn.response.generation_error && (
                  <p className="text-xs text-muted">
                    {turn.response.generation_error}
                  </p>
                )}
                <div className="whitespace-pre-wrap text-sm leading-relaxed">
                  {turn.response.answer}
                </div>
                {turn.response.citations.length > 0 && (
                  <div className="space-y-1.5 border-t border-line pt-2">
                    <p className="text-xs font-semibold text-muted">
                      Cited source ({turn.response.citations.length})
                    </p>
                    <div className="flex flex-wrap gap-2">
                      {turn.response.citations.map((cite) => (
                        <CitationButton
                          key={cite.id}
                          cite={cite}
                          onOpen={() => open(cite.path, cite.start_line)}
                        />
                      ))}
                    </div>
                  </div>
                )}
                {turn.response.teaching &&
                  turn.response.teaching.length > 0 &&
                  turn.response.claims && (
                    <QuestionTeaching
                      blocks={turn.response.teaching}
                      claims={turn.response.claims}
                      references={turn.response.citations}
                      uncertainties={turn.response.uncertainties ?? []}
                      visual={turn.response.visual}
                      base={base}
                      identity={turn.id}
                      initialDepth={depth}
                      open={open}
                    />
                  )}
              </article>
            );
          })}
        </div>
      </div>

      <div
        id={`${id}-saved`}
        role="tabpanel"
        aria-labelledby={`${id}-saved-tab`}
        hidden={view !== "saved"}
        className="space-y-3 [overflow-wrap:anywhere]"
        tabIndex={saved.length === 0 ? 0 : -1}
      >
        {saved.length === 0 ? (
          <p className="text-sm text-muted">
            No saved lessons for this repository yet. Ask a question and click{" "}
            <strong>Save lesson</strong> to build your personal reference.
          </p>
        ) : (
          saved.map((item) => {
            const original =
              item.versionId === version.id
                ? version
                : snapshots.find((snapshot) => snapshot.id === item.versionId);
            return (
              <article
                key={item.id}
                className="space-y-2 rounded-lg border border-line bg-bg p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold">{item.question}</h3>
                    <p className="text-[11px] text-muted">
                      Saved {new Date(item.savedAt).toLocaleString()}
                      {original && ` · ${revisionLabel(original)}`}
                    </p>
                  </div>
                  <button
                    type="button"
                    className="action text-xs"
                    onClick={() =>
                      changeSaved((items) =>
                        items.filter((s) => s.id !== item.id),
                      )
                    }
                  >
                    Remove
                  </button>
                </div>
                <div className="whitespace-pre-wrap text-sm leading-relaxed">
                  {item.response.answer}
                </div>
                {item.response.citations.length > 0 &&
                  (original ? (
                    <div className="flex flex-wrap gap-2 pt-1">
                      {item.response.citations.map((cite) => (
                        <CitationButton
                          key={cite.id}
                          cite={cite}
                          onOpen={() =>
                            original.id === version.id
                              ? open(cite.path, cite.start_line)
                              : setPreview({
                                  citation: cite,
                                  version: original,
                                })
                          }
                        />
                      ))}
                    </div>
                  ) : (
                    <div className="space-y-2 text-sm">
                      <p className="text-muted">
                        {item.versionId
                          ? "Original snapshot unavailable."
                          : "Saved before snapshot tracking."}{" "}
                        Only the saved evidence is shown.
                      </p>
                      {item.response.citations.map((cite) => (
                        <details key={cite.id}>
                          <summary className="cursor-pointer break-all font-mono text-xs">
                            {cite.path}:{cite.start_line}
                          </summary>
                          <pre className="overflow-auto text-xs">
                            {cite.text || "No excerpt was saved."}
                          </pre>
                        </details>
                      ))}
                    </div>
                  ))}
              </article>
            );
          })
        )}
      </div>
      {preview && (
        <SourcePreview
          root={`/repositories/${repoId}/versions`}
          version={preview.version}
          latestPublishedId={latestPublishedId}
          citation={{
            ...preview.citation,
            side: "after",
            content: preview.citation.text,
            version_id: preview.version.id,
          }}
          close={() => setPreview(undefined)}
        />
      )}
    </section>
  );
}

"use client";

import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { api } from "./api";
import { useDepth } from "./depth-context";
import {
  type QuestionBlock,
  QuestionTeaching,
  type TeachingClaim,
} from "./question-teaching";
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

type SavedLesson = {
  id: string;
  question: string;
  savedAt: string;
  response: AnswerResponse;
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

export function CodebaseQA({
  repoId,
  base,
  open,
}: {
  repoId: string;
  base: string;
  open: (path: string, line: number) => void;
}) {
  const { depth } = useDepth();
  const [view, setView] = useState<"ask" | "saved">("ask");
  const [input, setInput] = useState("");
  const [thread, setThread] = useState<
    Array<{ id: string; question: string; response: AnswerResponse }>
  >([]);
  const [saved, setSaved] = useState<SavedLesson[]>([]);

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(storageKey(repoId));
      setSaved(raw ? (JSON.parse(raw) as SavedLesson[]) : []);
    } catch {
      setSaved([]);
    }
    setThread([]);
  }, [repoId]);

  const persistSaved = (next: SavedLesson[]) => {
    setSaved(next);
    try {
      window.localStorage.setItem(storageKey(repoId), JSON.stringify(next));
    } catch {
      // ignore storage quota errors
    }
  };

  const ask = useMutation({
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
      setThread((prev) => [
        { id: `${Date.now()}-${prev.length}`, question, response },
        ...prev,
      ]);
      setInput("");
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const q = input.trim();
    if (!q || ask.isPending) return;
    ask.mutate(q);
  };

  const toggleSave = (item: {
    id: string;
    question: string;
    response: AnswerResponse;
  }) => {
    const exists = saved.some((s) => s.question === item.question);
    if (exists) {
      persistSaved(saved.filter((s) => s.question !== item.question));
    } else {
      persistSaved([
        {
          id: item.id,
          question: item.question,
          savedAt: new Date().toISOString(),
          response: item.response,
        },
        ...saved.slice(0, 29),
      ]);
    }
  };

  return (
    <section
      className="space-y-4 rounded-xl border border-line bg-panel/50 p-5"
      aria-label="Ask the codebase and saved lessons"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
        <div>
          <p className="text-xs uppercase tracking-wider text-muted">
            Source-grounded Q&amp;A
          </p>
          <h2 className="text-xl font-semibold">Ask &amp; Saved Lessons</h2>
        </div>
        <div className="flex gap-2" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={view === "ask"}
            className={`action ${view === "ask" ? "fg-primary" : ""}`}
            onClick={() => setView("ask")}
          >
            Ask ({thread.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={view === "saved"}
            className={`action ${view === "saved" ? "fg-primary" : ""}`}
            onClick={() => setView("saved")}
          >
            Saved Lessons ({saved.length})
          </button>
        </div>
      </div>

      {view === "ask" && (
        <div className="space-y-4">
          <form onSubmit={submit} className="flex flex-wrap gap-2">
            <input
              type="text"
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder="Ask anything about how this repository works…"
              aria-label="Ask a question about this repository"
              className="min-w-0 flex-1 rounded-lg border border-line bg-bg px-3 py-2 text-sm"
            />
            <button
              type="submit"
              className="action fg-primary"
              disabled={ask.isPending || !input.trim()}
            >
              {ask.isPending ? "Searching source…" : "Ask"}
            </button>
          </form>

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
                    disabled={ask.isPending}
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
              const isSaved = saved.some((s) => s.question === turn.question);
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
                          <button
                            key={cite.id}
                            type="button"
                            className="action font-mono text-xs"
                            onClick={() => open(cite.path, cite.start_line)}
                          >
                            {cite.path}:{cite.start_line}–{cite.end_line}
                          </button>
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
      )}

      {view === "saved" && (
        <div className="space-y-3">
          {saved.length === 0 ? (
            <p className="text-sm text-muted">
              No saved lessons for this repository yet. Ask a question and click{" "}
              <strong>Save lesson</strong> to build your personal reference.
            </p>
          ) : (
            saved.map((item) => (
              <article
                key={item.id}
                className="space-y-2 rounded-lg border border-line bg-bg p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold">{item.question}</h3>
                    <p className="text-[11px] text-muted">
                      Saved {new Date(item.savedAt).toLocaleString()}
                    </p>
                  </div>
                  <button
                    type="button"
                    className="action text-xs"
                    onClick={() =>
                      persistSaved(saved.filter((s) => s.id !== item.id))
                    }
                  >
                    Remove
                  </button>
                </div>
                <div className="whitespace-pre-wrap text-sm leading-relaxed">
                  {item.response.answer}
                </div>
                {item.response.citations.length > 0 && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    {item.response.citations.map((cite) => (
                      <button
                        key={cite.id}
                        type="button"
                        className="action font-mono text-xs"
                        onClick={() => open(cite.path, cite.start_line)}
                      >
                        {cite.path}:{cite.start_line}
                      </button>
                    ))}
                  </div>
                )}
              </article>
            ))
          )}
        </div>
      )}
    </section>
  );
}

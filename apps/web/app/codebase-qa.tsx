"use client";

import {
  skipToken,
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { type FormEvent, useEffect, useId, useRef, useState } from "react";
import styles from "./answer-evidence.module.css";
import { AnswerPractice } from "./answer-practice";
import { api, revisionLabel, type Version } from "./api";
import { AskStarters } from "./ask-starters";
import type { WatchSeed } from "./behavior-watch";
import { CallExplorer } from "./call-explorer";
import { CodeDrawer } from "./code-drawer";
import { useDepth } from "./depth-context";
import {
  type QuestionBlock,
  QuestionTeaching,
  type TeachingClaim,
} from "./question-teaching";
import { type Depth, DepthSelect } from "./teaching";
import type { TeachingVisual } from "./teaching-director";

type Citation = {
  id: string;
  path: string;
  start_line: number;
  end_line: number;
  text: string;
  symbol?: string | null;
};

type AnswerResponse = {
  mode: string;
  answer: string;
  citations: Citation[];
  insufficient_evidence: boolean;
  evidence_status?: "sufficient" | "partial" | "insufficient" | "unverified";
  diagnostics?: {
    local_only?: boolean;
    provider_error?: {
      status?: number;
      code?: string;
      retry_after_seconds?: number;
    };
    semantic_coverage?: { indexed: number; total: number } | null;
    call_links?: {
      from_path: string;
      from_line: number;
      to_path: string;
      to_line: number;
      support: "direct" | "inferred";
    }[];
  };
  generation_error?: string | null;
  claims?: TeachingClaim[];
  uncertainties?: string[];
  teaching?: QuestionBlock[];
  visual?: TeachingVisual | null;
  cached?: boolean;
};

type Turn = {
  id: string;
  retryAt?: number;
  providerMode?: "free" | "local" | "provider";
  priorQuestions?: string[];
  question: string;
  depth?: Depth;
  response: AnswerResponse;
};

type AskScope = {
  turnId: string;
  citation: Pick<Citation, "path" | "start_line" | "symbol">;
};
export type PreferredSource = {
  path: string;
  line: number;
  symbol?: string | null;
};

export type LessonScope = {
  starterQuestion?: string;
  source: PreferredSource;
  mode: "prefer" | "only" | "none";
};

export type Session = {
  input: string;
  depth?: Depth;
  thread: Turn[];
  inspected?: AskScope;
  scopeChoice?: { turnId: string; mode: "prefer" | "only" | "none" };
  lessonScope?: LessonScope;
};
const followUpStart =
  /^(?:if\b|what (?:if|about)\b|(?:why|how|what|(?:which|where|when))\b[^?]{0,90}\b(?:it|that|those|these)\b|(?:and|then)\b|(?:does|do|can|could|would|will|is|are) (?:it|that|they|these|those)\b)/i;
const emptySession: Session = { input: "", thread: [] };

// Keep the original topic and two recent follow-ups in the API's 240-character budget.
export function followUpQuestions(turn: Turn) {
  const previous = turn.priorQuestions ?? [];
  const chain =
    previous.length > 2 ? [previous[0], previous.at(-1) as string] : previous;
  const questions = [...chain, turn.question];
  const budget = Math.floor(
    (240 - (questions.length - 1) * 3) / questions.length,
  );
  return questions.map((question) =>
    Array.from(question).slice(0, budget).join("").trim(),
  );
}

type SavedLesson = Turn & {
  savedAt: string;
  // Legacy lessons carry no snapshot. Their excerpts remain readable, not links.
  versionId?: string;
};

export function storageKey(repoId: string) {
  return `understood:saved-lessons:${repoId}`;
}

function LessonChanges({
  lesson,
  latestBase,
}: {
  lesson: SavedLesson;
  latestBase: string;
}) {
  const spans = lesson.response.citations.map(
    ({ path, start_line, end_line }) => ({ path, start_line, end_line }),
  );
  const changes = useQuery({
    queryKey: [latestBase, "lesson-changes", lesson.versionId, spans],
    queryFn: () =>
      api<
        Array<
          Pick<Citation, "path" | "start_line" | "end_line"> & {
            status: "missing" | "changed" | "unavailable";
            before?: string;
            current?: string;
          }
        >
      >(`${latestBase}/lesson-changes`, {
        method: "POST",
        body: JSON.stringify({ original: lesson.versionId, spans }),
      }),
    staleTime: Infinity,
    retry: false,
  });
  if (changes.isError)
    return (
      <p role="status">
        Could not compare the saved sources with the latest snapshot.
      </p>
    );
  if (!changes.data?.length) return null;
  return (
    <details className="text-sm space-y-2">
      <summary className="cursor-pointer font-semibold text-warn">
        Review saved evidence · {changes.data.length} source locations need
        attention
      </summary>
      {changes.data.map((change) => (
        <div
          key={`${change.path}:${change.start_line}:${change.end_line}`}
          className="space-y-1"
        >
          <strong>
            {change.path}:{change.start_line}–{change.end_line}
          </strong>
          {change.status === "unavailable" ? (
            <p>Original lines unavailable.</p>
          ) : (
            <>
              <p>Saved lines</p>
              <pre className="overflow-auto text-xs">{change.before}</pre>
              {change.status === "missing" ? (
                <p>File removed or renamed. No replacement assumed.</p>
              ) : (
                <>
                  <p>
                    Same line numbers in the latest snapshot. Code may have
                    moved.
                  </p>
                  <pre className="overflow-auto text-xs">
                    {change.current || "No lines remain here."}
                  </pre>
                </>
              )}
            </>
          )}
        </div>
      ))}
    </details>
  );
}

export function readLessons(repoId: string): SavedLesson[] {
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
        (item.priorQuestions === undefined ||
          (Array.isArray(item.priorQuestions) &&
            item.priorQuestions.length <= 3 &&
            item.priorQuestions.every(
              (q: unknown) => typeof q === "string",
            ))) &&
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

function providerNotice(response: AnswerResponse) {
  const error = response.generation_error;
  if (!error) return null;
  const status = response.diagnostics?.provider_error?.status;
  if (status === 429) return "The provider reached a usage limit.";
  if (status === 402)
    return "The provider requires payment. Local search is free.";
  if (status === 401 || status === 403)
    return "Check the chat provider credentials and model access in Settings.";
  if (
    error === "AI generation is not configured or source sharing is disabled."
  )
    return "Using local search. Check the chat provider and project sharing in Settings to enable AI.";
  if (
    status === 400 ||
    status === 422 ||
    /JSON|format|citations|truncated/i.test(error)
  )
    return "The chat model could not produce a verified answer. Try another model or use local search.";
  return error;
}

function AnswerEvidence({ response }: { response: AnswerResponse }) {
  const coverage = response.diagnostics?.semantic_coverage;
  if (response.mode === "extractive" && response.citations.length > 0)
    return null;
  const insufficient =
    response.insufficient_evidence ||
    response.evidence_status === "insufficient";
  const partial = response.evidence_status === "partial";
  const inferred = response.claims?.some(
    (claim) => claim.support === "inferred",
  );
  const limited = coverage && coverage.indexed < coverage.total;
  if (!insufficient && !partial && !inferred && !limited) return null;
  return (
    <div className="space-y-1 border-l-2 border-line pl-3 text-sm text-muted">
      {insufficient ? (
        <p>
          <strong>More evidence needed.</strong> Try naming a file, function or
          route, or search the entire project.
        </p>
      ) : partial ? (
        <p>
          <strong>Partial answer.</strong> Some details could not be confirmed
          from this snapshot.
        </p>
      ) : null}
      {inferred && (
        <p>
          Some conclusions are inferred from the code. Check the cited lines
          before relying on them.
        </p>
      )}
      {limited && (
        <p>
          Semantic search covered {coverage.indexed} of {coverage.total} code
          sections. Relevant matches may be missing.
        </p>
      )}
    </div>
  );
}

function CallLinks({
  response,
  inspect,
  children,
}: {
  response: AnswerResponse;
  inspect: (
    citation: Citation,
    opener: HTMLButtonElement,
    line: number,
  ) => void;
  children: React.ReactNode;
}) {
  const links = response.diagnostics?.call_links ?? [];
  function endpoint(path: string, line: number) {
    const cite = response.citations.find(
      (entry) =>
        entry.path === path &&
        entry.start_line <= line &&
        entry.end_line >= line,
    );
    if (!cite) return null;
    return (
      <button
        type="button"
        className="max-w-full text-left font-mono text-xs text-accent underline underline-offset-4 [overflow-wrap:anywhere]"
        onClick={(event) => inspect(cite, event.currentTarget, line)}
      >
        {path}:{line}
      </button>
    );
  }
  const rows = (Array.isArray(links) ? links : []).map((link) => {
    const from = endpoint(link.from_path, link.from_line);
    const to = endpoint(link.to_path, link.to_line);
    if (!from || !to) return null;
    return (
      <li
        key={JSON.stringify(link)}
        className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-sm"
      >
        {from}
        <span>
          {link.support === "direct" ? "calls" : "may call (inferred)"}
        </span>
        {to}
      </li>
    );
  });
  return (
    <details className="ask-trace">
      <summary className="cursor-pointer text-sm font-semibold">
        Trace calls in the cited code
      </summary>
      <p className="my-2 text-xs text-muted">
        These links come from source analysis. Runtime order may differ.
      </p>
      {rows.some(Boolean) && <ul className="space-y-2">{rows}</ul>}
      {children}
    </details>
  );
}

function CitationButton({
  cite,
  selected,
  onOpen,
}: {
  cite: Citation;
  selected: boolean;
  onOpen: (opener: HTMLButtonElement) => void;
}) {
  const range = `${cite.start_line}–${cite.end_line}`;
  return (
    <button
      type="button"
      aria-label={`${cite.path}:${range}`}
      className="action ask-citation min-w-0 max-w-full flex-wrap gap-2 py-2 text-left font-mono text-xs"
      aria-expanded={selected}
      onClick={(event) => onOpen(event.currentTarget)}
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

export type LessonQuestion = {
  question: string;
  depth: Depth;
  source?: PreferredSource;
};

export type LessonReturn = {
  id: string;
  path?: string;
  line?: number;
  depth: Depth;
};

export function buildQuestionScopePayload(
  source: PreferredSource | undefined,
  mode: "prefer" | "only" | "none",
): Record<string, string | number | undefined> {
  if (!source || mode === "none" || source.path.length > 512) return {};
  if (mode === "only") {
    return {
      path_prefix: source.path,
      ...(source.symbol && source.symbol.trim().length <= 160
        ? { context: source.symbol }
        : {}),
    };
  }
  return {
    preferred_path: source.path,
    preferred_line: source.line,
  };
}

export function applyLessonQuestionToSession(
  prev: Session,
  lessonQuestion: LessonQuestion,
): {
  next: Session;
  preserved: { draft: boolean; depth: boolean; scope: boolean };
} {
  const hasDraft = prev.input.trim().length > 0;
  const hasDifferentDepth =
    prev.depth !== undefined && prev.depth !== lessonQuestion.depth;
  const hasExistingScope =
    prev.scopeChoice !== undefined ||
    (prev.lessonScope !== undefined && prev.lessonScope.mode !== "none");
  const validSource =
    lessonQuestion.source &&
    lessonQuestion.source.path.trim().length > 0 &&
    lessonQuestion.source.path.length <= 512
      ? {
          path: lessonQuestion.source.path,
          line:
            Number.isFinite(lessonQuestion.source.line) &&
            lessonQuestion.source.line >= 1
              ? Math.floor(lessonQuestion.source.line)
              : 1,
          ...(lessonQuestion.source.symbol
            ? { symbol: lessonQuestion.source.symbol }
            : {}),
        }
      : undefined;

  if (hasDraft) {
    return {
      next: prev,
      preserved: {
        draft: true,
        depth: hasDifferentDepth,
        scope: Boolean(validSource && hasExistingScope),
      },
    };
  }

  const nextDepth = prev.depth ?? lessonQuestion.depth;
  const nextLessonScope: LessonScope | undefined =
    validSource && !hasExistingScope
      ? { source: validSource, mode: "prefer" }
      : prev.lessonScope;

  return {
    next: {
      ...prev,
      input: lessonQuestion.question,
      depth: nextDepth,
      ...(nextLessonScope ? { lessonScope: nextLessonScope } : {}),
    },
    preserved: {
      draft: false,
      depth: hasDifferentDepth,
      scope: Boolean(validSource && hasExistingScope),
    },
  };
}

export function CodebaseQA({
  isDemo = false,
  repoId,
  version,
  snapshots,
  latestPublishedId,
  onWatch,
  base,
  openInWorkspace,
  initialView = "ask",
  lessonQuestion,
  clearLessonQuestion,
  lessonReturn,
  onBackToLesson,
}: {
  initialView?: "ask" | "saved";
  lessonQuestion?: LessonQuestion;
  clearLessonQuestion?: () => void;
  lessonReturn?: LessonReturn;
  onBackToLesson?: () => void;
  isDemo?: boolean;
  repoId: string;
  version: Version;
  snapshots: Version[];
  latestPublishedId?: string;
  onWatch: (seed: WatchSeed) => void;
  base: string;
  openInWorkspace: (path: string, line: number) => void;
}) {
  const { depth: defaultDepth } = useDepth();
  const id = useId();
  const [view, setActiveView] = useState<"ask" | "saved">(initialView);
  const [historyFor, setHistoryFor] = useState<string>();
  const [answerSource, setAnswerSource] = useState<
    "free" | "local" | "provider"
  >(() => {
    try {
      const saved = localStorage.getItem("understood.ask.hostedSource");
      if (saved === "provider" || saved === "local" || saved === "free")
        return saved;
      if (localStorage.getItem("understood.ask.localOnly") === "true")
        return "local";
    } catch {
      // Keep paid models opt-in if preferences cannot be read.
    }
    return "free";
  });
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
  const depth = session.depth ?? defaultDepth;
  // Cache notifications are batched; controlled inputs need synchronous feedback.
  const [draft, setDraft] = useState<string>();
  const draftRef = useRef(draft);
  draftRef.current = draft;
  const consumedLesson = useRef<LessonQuestion | undefined>(undefined);
  useEffect(() => {
    if (!lessonQuestion) return;
    setActiveView("ask");
    if (consumedLesson.current === lessonQuestion) return;
    consumedLesson.current = lessonQuestion;
    const key = [base, "qa-session"];
    const prev = client.getQueryData<Session>(key) ?? emptySession;
    const existingInput = draftRef.current ?? prev.input ?? "";
    const { next, preserved } = applyLessonQuestionToSession(
      { ...prev, input: existingInput },
      lessonQuestion,
    );
    if (!preserved.draft) {
      setDraft(next.input);
    }
    client.setQueryData<Session>(key, next);
    if (!preserved.draft && !preserved.depth && !preserved.scope) {
      clearLessonQuestion?.();
    }
  }, [lessonQuestion, base, client, clearLessonQuestion]);
  const currentInput = draft ?? session.input;
  const input = currentInput;
  const recent = thread[0];
  const recentCitation =
    session.inspected?.turnId === recent?.id
      ? session.inspected?.citation
      : recent?.response.citations[0];
  const lessonScope = session.lessonScope;
  const usingLessonScope =
    !!lessonScope && lessonScope.source.path.length <= 512;
  const activeSource: PreferredSource | undefined = usingLessonScope
    ? lessonScope.source
    : recentCitation
      ? {
          path: recentCitation.path,
          line: recentCitation.start_line,
          symbol: recentCitation.symbol,
        }
      : undefined;
  // An explicit file in the question should not silently reuse the old file.
  const sourceAvailable = !!activeSource && activeSource.path.length <= 512;
  const sourceMode = !sourceAvailable
    ? "none"
    : usingLessonScope
      ? lessonScope.mode
      : recent
        ? session.scopeChoice?.turnId === recent.id
          ? session.scopeChoice.mode
          : followUpStart.test(input.trim()) &&
              !/\b[\w.-]+\.(?:tsx?|jsx?|py|mjs|go|rs|md|sql|vue|svelte)\b/i.test(
                input,
              )
            ? "prefer"
            : "none"
        : "none";
  const priorQuestion =
    recent &&
    !usingLessonScope &&
    sourceMode !== "none" &&
    recent.providerMode === answerSource &&
    input.trim().length <= 160 &&
    followUpStart.test(input.trim()) &&
    !/\b[\w.-]+\.\w+\b|\w+\(|\//.test(input)
      ? followUpQuestions(recent)
      : undefined;
  function chooseScope(mode: LessonScope["mode"]) {
    if (usingLessonScope) {
      client.setQueryData<Session>(sessionKey, (prev = emptySession) =>
        prev.lessonScope
          ? {
              ...prev,
              lessonScope:
                mode === "none" && prev.lessonScope.starterQuestion
                  ? undefined
                  : { source: prev.lessonScope.source, mode },
            }
          : prev,
      );
      return;
    }
    if (!recent) return;
    client.setQueryData<Session>(sessionKey, (prev = emptySession) => ({
      ...prev,
      scopeChoice: { turnId: recent.id, mode },
    }));
  }
  function rememberSource(turnId: string, citation: AskScope["citation"]) {
    client.setQueryData<Session>(sessionKey, (prev = emptySession) => ({
      ...prev,
      inspected: { turnId, citation },
    }));
  }
  function edit(value: string, starter?: PreferredSource) {
    setDraft(value);
    client.setQueryData<Session>(sessionKey, (prev = emptySession) => ({
      ...prev,
      input: value,
      lessonScope:
        prev.lessonScope?.starterQuestion &&
        prev.lessonScope.starterQuestion !== value.trim()
          ? undefined
          : (prev.lessonScope ??
            (starter
              ? { source: starter, mode: "prefer", starterQuestion: value }
              : undefined)),
    }));
  }
  const [saved, setSaved] = useState<SavedLesson[]>([]);
  const [storageError, setStorageError] = useState("");
  const [lastSource, setLastSource] = useState<{
    turnId: string;
    citation: Citation;
  }>();
  const [evidence, setEvidence] = useState<{
    turnId: string;
    versionId: string;
    citation: Citation;
    assessed?: { path?: string; start_line: number; end_line: number };
    opener: HTMLButtonElement;
  }>();

  function setView(next: typeof view) {
    if (next !== view) setEvidence(undefined);
    setActiveView(next);
  }

  function renderAnswer(turn: Turn, tab: typeof view, original?: Version) {
    const { answer, citations } = turn.response;
    const matchesOnly =
      original &&
      turn.response.mode === "extractive" &&
      turn.response.insufficient_evidence &&
      citations.length > 0;
    const selected =
      tab === view &&
      evidence?.turnId === turn.id &&
      evidence.versionId === original?.id
        ? evidence
        : undefined;
    const current = original?.id === version.id;
    function inspect(
      citation: Citation,
      opener: HTMLButtonElement,
      line?: number,
    ) {
      if (!original) return;
      setLastSource({ turnId: turn.id, citation });
      if (tab === "ask" && turn.id === thread[0]?.id)
        rememberSource(
          turn.id,
          line ? { ...citation, start_line: line } : citation,
        );
      setEvidence(
        selected?.opener === opener
          ? undefined
          : {
              turnId: turn.id,
              versionId: original.id,
              citation,
              opener,
              assessed: line ? { start_line: line, end_line: line } : undefined,
            },
      );
    }
    const watchCitation =
      selected?.citation ??
      (lastSource?.turnId === turn.id ? lastSource.citation : undefined) ??
      citations[0];
    return (
      <div className={styles.pair}>
        <div className="min-w-0 space-y-3">
          {matchesOnly && (
            <pre className="whitespace-pre-wrap rounded-lg bg-bg p-3 text-xs leading-relaxed [overflow-wrap:anywhere]">
              <code>
                {citations[0].text
                  .split("\n")
                  .slice(0, 8)
                  .join("\n")
                  .slice(0, 600)}
              </code>
            </pre>
          )}
          {matchesOnly ? (
            <details className="text-sm">
              <summary>View search details</summary>
              <p className="mt-2 whitespace-pre-wrap [overflow-wrap:anywhere]">
                {answer}
              </p>
            </details>
          ) : (
            <div className="ask-answer whitespace-pre-wrap text-sm leading-relaxed">
              {answer}
            </div>
          )}
          <AnswerEvidence response={turn.response} />
          {original && watchCitation && (
            <CallLinks response={turn.response} inspect={inspect}>
              <CallExplorer
                key={JSON.stringify([
                  original.id,
                  watchCitation.path,
                  watchCitation.start_line,
                  watchCitation.end_line,
                ])}
                base={
                  current
                    ? base
                    : `/repositories/${repoId}/versions/${original.id}`
                }
                origin={watchCitation}
                open={(path, line, opener) => {
                  if (tab === "ask" && turn.id === thread[0]?.id)
                    rememberSource(turn.id, { path, start_line: line });
                  setEvidence({
                    turnId: turn.id,
                    versionId: original.id,
                    citation: watchCitation,
                    assessed: { path, start_line: line, end_line: line },
                    opener,
                  });
                }}
              />
            </CallLinks>
          )}
          {original && watchCitation && (
            <AnswerPractice
              base={
                current
                  ? base
                  : `/repositories/${repoId}/versions/${original.id}`
              }
              citation={watchCitation}
              open={(opener, assessed) =>
                setEvidence({
                  turnId: turn.id,
                  versionId: original.id,
                  citation: watchCitation,
                  assessed,
                  opener,
                })
              }
            />
          )}
          {original && citations.length > 0 && (
            <div className="space-y-1.5 border-t border-line pt-2">
              <p className="text-xs font-semibold text-muted">
                {matchesOnly ? "Matching source" : "Cited source"} (
                {citations.length})
              </p>
              <div className="flex flex-wrap gap-2">
                {citations.map((cite) => (
                  <CitationButton
                    key={cite.id}
                    cite={cite}
                    selected={selected?.citation.id === cite.id}
                    onOpen={(opener) => inspect(cite, opener)}
                  />
                ))}
              </div>
              {watchCitation && (
                <button
                  type="button"
                  className="action text-xs"
                  onClick={() => {
                    onWatch({
                      version: original,
                      evidence: watchCitation,
                      key: crypto.randomUUID(),
                    });
                  }}
                >
                  Track rule
                </button>
              )}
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
                base={
                  original
                    ? current
                      ? base
                      : `/repositories/${repoId}/versions/${original.id}`
                    : base
                }
                identity={`${tab}:${turn.id}`}
                initialDepth={turn.depth ?? depth}
                open={(path, line, opener) => {
                  const citation = turn.response.citations.find(
                    (ref) => ref.path === path && ref.start_line === line,
                  );
                  if (citation && original) {
                    setLastSource({ turnId: turn.id, citation });
                    if (tab === "ask" && turn.id === thread[0]?.id)
                      rememberSource(turn.id, citation);
                    setEvidence({
                      turnId: turn.id,
                      versionId: original.id,
                      citation,
                      opener,
                    });
                  }
                }}
              />
            )}
        </div>
        {selected && original && (
          <CodeDrawer
            besideAnswer
            opener={selected.opener}
            base={
              current ? base : `/repositories/${repoId}/versions/${original.id}`
            }
            revision={`${original.id === latestPublishedId ? "Current" : "Historical"} · ${revisionLabel(original)}`}
            target={{
              path: selected.assessed?.path ?? selected.citation.path,
              line:
                selected.assessed?.start_line ?? selected.citation.start_line,
              endLine:
                selected.assessed?.end_line ?? selected.citation.end_line,
            }}
            onClose={() => setEvidence(undefined)}
            onOpenFullWorkspace={current ? openInWorkspace : undefined}
          />
        )}
      </div>
    );
  }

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
    mutationFn: ({
      question,
      depth,
      source,
      mode,
      providerMode,
      prior,
    }: {
      question: string;
      depth: Depth;
      source?: PreferredSource;
      mode: LessonScope["mode"];
      providerMode: typeof answerSource;
      prior?: string[];
    }) =>
      api<AnswerResponse>(`${base}/questions`, {
        method: "POST",
        body: JSON.stringify({
          question,
          prior_question: prior?.join(" → "),
          director: true,
          ...(providerMode === "local" ? { local_only: true } : {}),
          ...(providerMode === "free" ? { hosted_free: true } : {}),
          depth,
          ...buildQuestionScopePayload(source, mode),
        }),
      }),
    onSuccess: (response, { question, depth, providerMode, prior }) => {
      const wait = response.diagnostics?.provider_error?.retry_after_seconds;
      const reply = {
        id: crypto.randomUUID(),
        retryAt: wait ? Date.now() + 1000 * wait : undefined,
        priorQuestions: prior,
        question,
        depth,
        response,
        providerMode,
      };
      client.setQueryData<Session>(sessionKey, (prev = emptySession) => ({
        depth: prev.depth,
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
    // Query cache updates synchronously even when React has not rendered the
    // latest scope choice yet. Respect a just-clicked clear or scope button.
    const latest = client.getQueryData<Session>(sessionKey);
    const latestLessonScope = latest?.lessonScope;
    const selectedMode = latestLessonScope
      ? latestLessonScope.mode
      : latest?.scopeChoice && recent && latest.scopeChoice.turnId === recent.id
        ? latest.scopeChoice.mode
        : sourceMode;
    const selectedSource = latestLessonScope?.source ?? activeSource;
    ask.mutate({
      question: q,
      depth,
      source: selectedMode !== "none" ? selectedSource : undefined,
      mode: selectedMode,
      providerMode: answerSource,
      prior: selectedMode === "none" ? undefined : priorQuestion,
    });
  };

  function resumeLesson(item: SavedLesson) {
    if (pending || item.versionId !== version.id || input.trim()) return;
    client.setQueryData<Session>(sessionKey, (prev = emptySession) => ({
      input: "",
      depth: item.depth ?? prev.depth,
      thread: [
        item,
        ...prev.thread.filter((turn) => turn.id !== item.id).slice(0, 29),
      ],
    }));
    setView("ask");
    requestAnimationFrame(() =>
      document.getElementById(`${id}-prompt`)?.focus(),
    );
  }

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
        <h2 className="sr-only">Ask &amp; Saved Lessons</h2>
        <div
          className="flex flex-wrap gap-2"
          role="tablist"
          aria-label="Questions and saved lessons"
        >
          {(["ask", "saved"] as const).map((tab, index, tabs) => (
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
                  next =
                    tabs[
                      (index +
                        (event.key === "ArrowRight" ? 1 : tabs.length - 1)) %
                        tabs.length
                    ];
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
        {lessonReturn && onBackToLesson && (
          <button
            type="button"
            className="action text-xs"
            onClick={onBackToLesson}
          >
            Back to lesson
          </button>
        )}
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
        {lessonQuestion &&
          (() => {
            const draftDiffers =
              currentInput.trim().length > 0 &&
              currentInput.trim() !== lessonQuestion.question.trim();
            const depthDiffers = depth !== lessonQuestion.depth;
            const lessonSource =
              lessonQuestion.source && lessonQuestion.source.path.length <= 512
                ? lessonQuestion.source
                : undefined;
            const sourceDiffers =
              !!lessonSource &&
              (activeSource?.path !== lessonSource.path ||
                activeSource?.line !== lessonSource.line ||
                sourceMode !== "prefer");
            return (
              <div role="status" className="space-y-2">
                <p>
                  {draftDiffers
                    ? "Your existing draft is preserved. Suggested lesson question:"
                    : "Your existing question settings are preserved. Lesson suggestions:"}
                </p>
                {draftDiffers && <p>{lessonQuestion.question}</p>}
                {(draftDiffers || depthDiffers) && (
                  <p className="text-xs text-muted">
                    Depth: {lessonQuestion.depth}
                  </p>
                )}
                {lessonSource && (draftDiffers || sourceDiffers) && (
                  <p className="text-xs text-muted [overflow-wrap:anywhere]">
                    Preferred source:{" "}
                    <code>
                      {lessonSource.path}:{lessonSource.line}
                    </code>
                  </p>
                )}
                <div className="flex flex-wrap gap-2">
                  {draftDiffers ? (
                    <button
                      type="button"
                      className="action"
                      onClick={() => {
                        setDraft(lessonQuestion.question);
                        client.setQueryData<Session>(
                          sessionKey,
                          (prev = emptySession) => ({
                            ...prev,
                            input: lessonQuestion.question,
                            depth: lessonQuestion.depth,
                            ...(lessonSource
                              ? {
                                  lessonScope: {
                                    source: lessonSource,
                                    mode: "prefer" as const,
                                  },
                                }
                              : {}),
                          }),
                        );
                        clearLessonQuestion?.();
                      }}
                    >
                      Replace draft with lesson question
                    </button>
                  ) : (
                    <>
                      {depthDiffers && (
                        <button
                          type="button"
                          className="action"
                          onClick={() => {
                            client.setQueryData<Session>(
                              sessionKey,
                              (prev = emptySession) => ({
                                ...prev,
                                depth: lessonQuestion.depth,
                              }),
                            );
                            if (!sourceDiffers) clearLessonQuestion?.();
                          }}
                        >
                          Use lesson depth
                        </button>
                      )}
                      {lessonSource && sourceDiffers && (
                        <button
                          type="button"
                          className="action"
                          onClick={() => {
                            client.setQueryData<Session>(
                              sessionKey,
                              (prev = emptySession) => ({
                                ...prev,
                                lessonScope: {
                                  source: lessonSource,
                                  mode: "prefer",
                                },
                              }),
                            );
                            if (!depthDiffers) clearLessonQuestion?.();
                          }}
                        >
                          Use lesson source
                        </button>
                      )}
                    </>
                  )}
                  <button
                    type="button"
                    className="action"
                    onClick={clearLessonQuestion}
                  >
                    Dismiss suggestion
                  </button>
                </div>
              </div>
            );
          })()}
        <form onSubmit={submit} className="ask-composer flex flex-wrap gap-2">
          <textarea
            id={`${id}-prompt`}
            rows={2}
            onKeyDown={(event) => {
              if (
                event.key === "Enter" &&
                !event.shiftKey &&
                !event.nativeEvent.isComposing
              ) {
                event.preventDefault();
                if (!pending && input.trim())
                  event.currentTarget.form?.requestSubmit();
              }
            }}
            maxLength={800}
            value={input}
            onChange={(event) => edit(event.target.value)}
            placeholder="Ask a question…"
            aria-label="Ask a question about this repository"
            className="min-w-0 flex-1 rounded-lg border border-line bg-bg px-3 py-2 text-sm"
          />
          <button
            type="submit"
            className="action fg-primary"
            disabled={pending || !input.trim()}
            aria-busy={pending}
          >
            <svg
              aria-hidden="true"
              width="17"
              height="17"
              viewBox="0 0 24 24"
              stroke="currentColor"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
              fill="none"
            >
              <path
                d={pending ? "M21 12a9 9 0 1 1-9-9" : "M12 20V4m-7 7 7-7 7 7"}
              />
            </svg>
            {pending ? "Searching source…" : "Ask"}
          </button>
          <div className="flex w-full flex-wrap items-center gap-x-3 gap-y-1">
            <label className="fg-teaching-depth">
              <span className="sr-only">Answer source</span>
              <select
                className="action"
                value={answerSource}
                disabled={pending}
                onChange={(event) => {
                  const source = event.target.value;
                  if (
                    source !== "local" &&
                    source !== "free" &&
                    source !== "provider"
                  )
                    return;
                  setAnswerSource(source);
                  try {
                    localStorage.setItem("understood.ask.hostedSource", source);
                  } catch {
                    // Keep the selection for this view if storage is unavailable.
                  }
                }}
              >
                <option value="free">Hosted free tier</option>
                <option value="provider">Configured AI (may cost)</option>
                <option value="local">Local search (free)</option>
              </select>
            </label>
            {answerSource === "local" ? (
              <span className="text-xs text-muted">No provider requests</span>
            ) : (
              <DepthSelect
                label="Next answer"
                value={depth}
                change={(value) =>
                  client.setQueryData<Session>(
                    sessionKey,
                    (prev = emptySession) => ({
                      ...prev,
                      depth: value,
                    }),
                  )
                }
              />
            )}
          </div>
          {answerSource === "free" && (
            <span className="text-xs text-muted">
              Groq Free Plan or OpenRouter free models. Account limits apply.
            </span>
          )}
          {priorQuestion && (
            <p className="text-xs text-muted [overflow-wrap:anywhere]">
              Including the previous{" "}
              {priorQuestion.length === 1 ? "question" : "questions"} with this
              source: {priorQuestion.join(" → ")}
            </p>
          )}
          {sourceAvailable && activeSource && (
            <div className="flex w-full flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
              {sourceMode === "none" ? (
                <button
                  type="button"
                  className="action min-w-0 max-w-full flex-wrap text-left text-xs [overflow-wrap:anywhere]"
                  disabled={pending}
                  onClick={() => chooseScope("prefer")}
                >
                  Prefer {activeSource.path} (line {activeSource.line})
                </button>
              ) : (
                <p className="min-w-0 [overflow-wrap:anywhere]">
                  {sourceMode === "only"
                    ? "Only this file: "
                    : "Prioritizing: "}
                  <code>{activeSource.path}</code>
                  {sourceMode === "prefer"
                    ? ` (line ${activeSource.line})`
                    : ""}
                </p>
              )}
              {sourceMode !== "only" && (
                <button
                  type="button"
                  className="action px-2 py-1 text-xs"
                  onClick={() => chooseScope("only")}
                  disabled={pending}
                >
                  Search only this file
                </button>
              )}
              {sourceMode !== "none" && (
                <button
                  type="button"
                  className="action px-2 py-1 text-xs"
                  onClick={() => chooseScope("none")}
                  disabled={pending}
                >
                  {sourceMode === "only"
                    ? "Search entire repository"
                    : "Clear file preference"}
                </button>
              )}
            </div>
          )}
        </form>

        <span role="status" className="sr-only">
          {pending
            ? "Searching source…"
            : thread[0] &&
              `${thread[0].response.insufficient_evidence ? "Insufficient evidence" : "Answer ready"} for ${thread[0].question}. ${thread[0].response.citations.length} citations.`}
        </span>

        {view === "ask" && !thread.length && !input.trim() && !pending && (
          <AskStarters
            isDemo={isDemo}
            base={base}
            choose={({ question, source }) => {
              edit(question, source);
              document.getElementById(`${id}-prompt`)?.focus();
            }}
          />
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
                hidden={index > 0 && historyFor !== recent.id}
                className="ask-sheet space-y-3"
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
                    className="action ask-bookmark text-xs"
                    aria-pressed={isSaved}
                    onClick={() => toggleSave(turn)}
                  >
                    <svg
                      aria-hidden="true"
                      viewBox="0 0 24 24"
                      width="16"
                      height="16"
                      stroke="currentColor"
                      strokeWidth="1.8"
                      strokeLinejoin="round"
                      fill={isSaved ? "currentColor" : "none"}
                    >
                      <path d="M5 4q0-1 1-1h12q1 0 1 1v17l-7-5-7 5z" />
                    </svg>
                    {isSaved ? "Saved ✓" : "Save lesson"}
                  </button>
                </div>
                {turn.response.generation_error && (
                  <div className="text-xs text-muted">
                    {providerNotice(turn.response)}
                    {turn.response.diagnostics?.provider_error?.status ===
                      429 && (
                      <>
                        {turn.retryAt && (
                          <span>
                            {" "}
                            Retry after{" "}
                            {new Date(turn.retryAt).toLocaleTimeString()}.
                          </span>
                        )}
                        {index === 0 && answerSource !== "local" && (
                          <button
                            type="button"
                            className="action ml-2 text-xs"
                            disabled={pending}
                            onClick={() => {
                              setAnswerSource("local");
                              document.getElementById(`${id}-prompt`)?.focus();
                            }}
                          >
                            Use local search for now
                          </button>
                        )}
                      </>
                    )}
                  </div>
                )}
                {renderAnswer(turn, "ask", version)}
                {index === 0 && thread.length > 1 && (
                  <button
                    type="button"
                    className="action text-xs"
                    aria-expanded={historyFor === turn.id}
                    onClick={() => {
                      setEvidence(undefined);
                      setHistoryFor(
                        historyFor === turn.id ? undefined : turn.id,
                      );
                    }}
                  >
                    {historyFor === turn.id ? "Hide" : "Show"} earlier answers (
                    {thread.length - 1})
                  </button>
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
        <p className="text-xs text-muted">
          Saved in this browser, up to 30 lessons per project. Saving does not
          count as practice.
        </p>
        {saved.length === 0 ? (
          <p className="ask-library-empty text-sm text-muted">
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
              <article key={item.id} className="ask-sheet space-y-2">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold">{item.question}</h3>
                    {item.versionId === version.id && (
                      <button
                        type="button"
                        className="action text-xs"
                        disabled={pending || !!input.trim()}
                        onClick={() => resumeLesson(item)}
                      >
                        Continue in Ask
                      </button>
                    )}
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
                {view === "saved" &&
                  original &&
                  latestPublishedId &&
                  original.id !== latestPublishedId &&
                  item.response.citations.length > 0 && (
                    <LessonChanges
                      lesson={item}
                      latestBase={`/repositories/${repoId}/versions/${latestPublishedId}`}
                    />
                  )}
                {renderAnswer(item, "saved", original)}
                {item.response.citations.length > 0 && !original && (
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
                )}
              </article>
            );
          })
        )}
      </div>
    </section>
  );
}

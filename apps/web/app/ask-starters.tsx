"use client";

import { useQuery } from "@tanstack/react-query";
import { api, type SourceFile } from "./api";
import { type MapResponse, useCapabilityMap } from "./navigation-observations";

const prompts = {
  screen: (name: string) => `What happens when I open “${name}”?`,
  api: (name: string) => `How does the server handle ${name}?`,
  command: (name: string) => `What runs when I use the ${name} command?`,
  worker: (name: string) => `What does the ${name} background task do?`,
  function: (name: string) => `What does ${name} do?`,
};

type Starter = { question: string; source?: { path: string; line: number } };

function entryQuestions(entries: MapResponse["entries"]) {
  const questions: Starter[] = [];
  let followUp: Starter | undefined;
  // Prefer two different surfaces over the first two items of a long menu.
  for (const kind of Object.keys(prompts) as (keyof typeof prompts)[]) {
    const item = entries[kind]?.find(
      ({ label }) => label.trim() && label.length <= 96,
    );
    if (!item) continue;
    const label = item.label.trim().replace(/\s+/g, " ");
    const line = item.handler_line ?? item.line;
    const source =
      item.path &&
      item.path.length <= 512 &&
      Number.isInteger(line) &&
      line > 0 &&
      line <= 1_000_000_000
        ? { path: item.path, line }
        : undefined;
    questions.push({ question: prompts[kind](label), source });
    if (questions.length === 2) return questions;
    followUp = { question: `Where is “${label}” defined in the code?`, source };
  }
  if (followUp) questions.push(followUp);
  return questions;
}

export function AskStarters({
  isDemo,
  base,
  choose,
}: {
  isDemo: boolean;
  base: string;
  choose: (starter: Starter) => void;
}) {
  const map = useCapabilityMap(base);
  const questions: Starter[] = isDemo
    ? [
        "How far in advance does bookingAllowed require me to book?",
        "Can I book for seven people under the validPartySize rule?",
      ].map((question) => ({ question }))
    : map.data
      ? entryQuestions(map.data.entries)
      : [];
  // An unsupported framework can still have a useful indexed file inventory.
  const files = useQuery({
    queryKey: [base, "files", "", ""],
    queryFn: () => api<SourceFile[]>(`${base}/files?prefix=`),
    enabled: !map.isPending && !questions.length,
    staleTime: Infinity,
  });

  if (!questions.length) {
    if (map.isPending || files.isPending)
      return (
        <p role="status" className="text-sm text-muted">
          Finding examples in this revision…
        </p>
      );
    const usable = files.data?.filter((file) => file.path.length <= 120);
    const path =
      usable?.find((file) =>
        /\.(py|[cm]?[jt]sx?|go|rs|rb|java)$/i.test(file.path),
      )?.path ?? usable?.[0]?.path;
    if (!path) return null;
    questions.push(
      { question: `What is the purpose of ${path}?` },
      { question: `How does ${path} connect to the rest of the project?` },
    );
  }

  return (
    <fieldset className="ask-starters min-w-0">
      <legend className="mb-2 text-sm text-muted">Try a question</legend>
      <p className="mb-2 text-xs text-muted">
        Pick a question, then press Ask. Inspect a source and choose Practice
        this answer to test your prediction. Local search works without a
        provider.
      </p>
      <div className="grid gap-2 lg:grid-cols-2">
        {questions.map(({ question, source }) => (
          <button
            key={question}
            type="button"
            className="action min-w-0 justify-start py-2 text-left whitespace-normal [overflow-wrap:anywhere]"
            onClick={() => choose({ question, source })}
          >
            <span>{question}</span>
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              aria-hidden="true"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M6 18 18 6M6 6h12v12" />
            </svg>
          </button>
        ))}
      </div>
    </fieldset>
  );
}

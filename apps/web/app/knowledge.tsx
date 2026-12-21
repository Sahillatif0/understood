"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "./api";
import {
  type Activity,
  LearningHistory,
  LearningReviews,
  type LessonFocus,
  LessonPanel,
  useLearningActivity,
} from "./contextual-lesson";
import { CacheExperiment, QueueExperiment } from "./field-experiments";
import { GuideIcon } from "./field-guide";
import { LearningPanel } from "./learning-panel";
import { LearningPath } from "./learning-path";

type Concept = {
  id: string;
  name: string;
  description: string;
  category: string;
  aliases: string[];
  prerequisites: string[];
  evidence: {
    id: string;
    path: string;
    start_line: number;
    end_line: number;
    explanation: string;
  }[];
};
type Review = {
  concept_id: string;
  concept_name: string;
  due_at: string;
  due: boolean;
};
export function useConcepts(base: string) {
  return useQuery({
    queryKey: [base, "concepts"],
    queryFn: () => api<{ concepts: Concept[] }>(`${base}/concepts`),
  });
}

export function useReviews() {
  return useQuery({
    queryKey: ["practice", "reviews"],
    queryFn: () => api<{ items: Review[] }>("/reviews"),
  });
}

const statusLabels: Record<string, string> = {
  not_started: "Not started",
  encountered: "Encountered",
  explored: "Explored",
  practiced: "Practiced",
  demonstrated: "Demonstrated in an exercise",
};

function nextLesson(concepts: Concept[], activity: Activity) {
  const review = activity.reviews.find((item) =>
    concepts.some((concept) => concept.id === item.concept_id),
  );
  if (review) {
    return {
      focus: { id: review.concept_id, ...review.focus },
      title: review.name,
      reason:
        review.reason === "source_changed"
          ? "The source changed since your last review."
          : "Your next review is due.",
    };
  }
  const unfinished = activity.recent.find(
    (item) =>
      activity.states[item.id] === "explored" &&
      concepts.some((concept) => concept.id === item.id),
  );
  if (unfinished) {
    return {
      focus: { id: unfinished.id },
      title: unfinished.name,
      reason: "Try the exercise for a concept you recently explored.",
    };
  }
  const candidates = concepts.filter(
    (topic) => !activity.states[topic.id] && topic.evidence.length > 0,
  );
  const topic =
    candidates.find((candidate) =>
      candidate.prerequisites.every((id) =>
        ["practiced", "demonstrated"].includes(activity.states[id] ?? ""),
      ),
    ) ?? candidates[0];
  return (
    topic && {
      title: topic.name,
      focus: { id: topic.id },
      reason: "Start a new concept with an example from this snapshot.",
    }
  );
}

export function Knowledge({
  base,
  versionId,
  focus,
  choose,
  open,
  practice,
  openCapability,
  openChanges,
  openHistoricalLesson,
}: {
  base: string;
  versionId?: string;
  focus?: LessonFocus;
  choose: (focus?: LessonFocus) => void;
  open: (path: string, line: number) => void;
  practice: () => void;
  openCapability: (id: string) => void;
  openChanges: () => void;
  openHistoricalLesson: (version: string, focus: LessonFocus) => void;
}) {
  const [knowledgeTab, setKnowledgeTab] = useState<"concepts" | "quiz">(
    "concepts",
  );
  const [mode, setMode] = useState<"path" | "concepts" | "practice">("path");
  const concepts = useConcepts(base);
  const activity = useLearningActivity(base);
  const [search, setSearch] = useState("");
  const filtered = concepts.data?.concepts.filter((concept) =>
    [concept.name, ...(concept.aliases ?? [])].some((name) =>
      name.toLowerCase().includes(search.trim().toLowerCase()),
    ),
  );
  const topics = [...(filtered ?? [])].sort((a, b) => {
    const states = activity.data?.states;
    return (
      Number(Boolean(states?.[b.id])) - Number(Boolean(states?.[a.id])) ||
      a.name.localeCompare(b.name)
    );
  });
  const categories = [...new Set(topics.map((topic) => topic.category))].sort();
  const practiced =
    concepts.data?.concepts.filter(({ id }) => {
      const state = activity.data?.states[id];
      return state === "practiced" || state === "demonstrated";
    }).length ?? 0;
  const error = concepts.error ?? activity.error;
  const next =
    concepts.data &&
    activity.data &&
    nextLesson(concepts.data.concepts, activity.data);
  return (
    <div className="learn-library space-y-7">
      {error && (
        <p role="alert" className="text-warn">
          {error.message}
        </p>
      )}
      {focus ? (
        <div className="fg-knowledge-layout">
          <aside className="fg-atlas" aria-label="Concept atlas">
            <h2>Concept atlas</h2>
            <p>Explore concepts from this project.</p>
            <ul>
              {topics.map((concept) => (
                <li key={concept.id}>
                  <button
                    type="button"
                    aria-current={focus.id === concept.id ? "page" : undefined}
                    onClick={() => choose({ id: concept.id })}
                  >
                    <GuideIcon name="Knowledge" />
                    <span>{concept.name}</span>
                  </button>
                </li>
              ))}
            </ul>
          </aside>
          <LessonPanel
            key={JSON.stringify(focus)}
            base={base}
            focus={focus}
            back={() => choose()}
            open={open}
            choose={choose}
            openCapability={openCapability}
            openChanges={openChanges}
          />
        </div>
      ) : (
        <section className="learn-home space-y-3">
          <h2 className="text-xl font-semibold">Learn this project</h2>
          <nav
            className="learn-mode flex flex-wrap gap-2"
            aria-label="Learning sections"
          >
            {(
              [
                ["path", "Learning path"],
                ["concepts", "Concepts"],
                ["practice", "Practice"],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                type="button"
                className="action"
                aria-pressed={mode === value}
                onClick={() => setMode(value)}
              >
                {label}
              </button>
            ))}
            <button type="button" className="action" onClick={openChanges}>
              Learn from changes
            </button>
          </nav>
          {activity.data &&
            concepts.data &&
            concepts.data.concepts.length > 0 && (
              <div className="learn-progress">
                <strong>Concepts practiced</strong>
                <span>
                  {practiced} of {concepts.data.concepts.length}
                </span>
                <progress
                  aria-label="Concepts practiced"
                  value={practiced}
                  max={concepts.data.concepts.length}
                />
              </div>
            )}
          {next && mode === "path" && !search && (
            <div className="learn-next">
              <h3 className="font-semibold">Up next · {next.title}</h3>
              <p className="text-sm text-muted">{next.reason}</p>
              <button
                type="button"
                className="action fg-primary"
                onClick={() => choose(next.focus)}
              >
                Open suggested lesson
              </button>
            </div>
          )}
          {mode === "path" && (
            <LearningPath
              base={base}
              activity={activity.data}
              choose={choose}
            />
          )}
          {mode === "practice" && (
            <div className="learn-mode flex flex-wrap gap-2 pt-2">
              {versionId ? (
                <button
                  type="button"
                  className="action"
                  aria-expanded={knowledgeTab === "quiz"}
                  onClick={() =>
                    setKnowledgeTab(
                      knowledgeTab === "quiz" ? "concepts" : "quiz",
                    )
                  }
                >
                  {knowledgeTab === "quiz"
                    ? "Hide practice quiz"
                    : "Open practice quiz & reviews"}
                </button>
              ) : (
                <button type="button" className="action" onClick={practice}>
                  Open quick practice
                </button>
              )}
            </div>
          )}
          {mode === "practice" && versionId && knowledgeTab === "quiz" && (
            <div className="mt-4">
              <LearningPanel base={base} versionId={versionId} open={open} />
            </div>
          )}
          {!!activity.data?.recent.length && (
            <details className="fg-teaching-check">
              <summary>Recently encountered</summary>
              <div className="flex flex-wrap gap-2">
                {activity.data.recent.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className="fg-source-link"
                    onClick={() => choose({ id: item.id })}
                  >
                    Open {item.name}
                  </button>
                ))}
              </div>
            </details>
          )}
          {mode === "concepts" && (
            <>
              {concepts.isPending && (
                <p role="status">Reading indexed concepts…</p>
              )}
              {concepts.data?.concepts.length === 0 && (
                <p>No concepts have been indexed in this snapshot.</p>
              )}
              {Boolean(concepts.data?.concepts.length) && (
                <label className="field learn-search">
                  Find a concept
                  <input
                    placeholder="Name or alias"
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                  />
                </label>
              )}
              {search && topics.length === 0 && (
                <p>No concept matches this search.</p>
              )}
              {categories.map((category) => (
                <section key={category} aria-label={`${category} concepts`}>
                  <h3 className="font-semibold">{category}</h3>
                  <ul className="learn-topics">
                    {topics
                      .filter((concept) => concept.category === category)
                      .map((concept) => (
                        <li key={concept.id}>
                          <button
                            className="text-left font-semibold text-accent"
                            type="button"
                            onClick={() => choose({ id: concept.id })}
                          >
                            {concept.name}
                          </button>
                          <span>
                            {
                              statusLabels[
                                activity.data?.states[concept.id] ??
                                  "not_started"
                              ]
                            }
                          </span>
                          <p className="text-sm text-muted">
                            {concept.description}
                          </p>
                        </li>
                      ))}
                  </ul>
                </section>
              ))}
            </>
          )}
          <details className="fg-lesson-reading">
            <summary>Illustrative practice examples</summary>
            <QueueExperiment />
            <CacheExperiment />
          </details>
        </section>
      )}
      <LearningReviews base={base} activity={activity.data} choose={choose} />
      <LearningHistory
        activity={activity.data}
        openAttempt={openHistoricalLesson}
      />
    </div>
  );
}

export function Reflection({
  title,
  hint,
  explanation,
}: {
  title: string;
  hint: string;
  explanation: string;
}) {
  const [showHint, setHint] = useState(false);
  const [showAnswer, setAnswer] = useState(false);
  return (
    <details className="learn-reflection my-4">
      <summary className="cursor-pointer text-sm">Pause and reflect</summary>
      <div className="mt-3 space-y-3">
        <p className="text-sm">
          In your own words, what responsibility does this step take on in{" "}
          {title}?
        </p>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="action"
            onClick={() => setHint(!showHint)}
            aria-expanded={showHint}
          >
            Hint
          </button>
          <button
            type="button"
            className="action"
            onClick={() => setAnswer(!showAnswer)}
            aria-expanded={showAnswer}
          >
            Reveal explanation
          </button>
        </div>
        {showHint && <p className="text-sm text-muted">{hint}</p>}
        {showAnswer && <p className="text-sm leading-6">{explanation}</p>}
      </div>
    </details>
  );
}

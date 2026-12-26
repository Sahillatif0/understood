"use client";

import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useState } from "react";
import { api } from "./api";
import {
  LearningHistory,
  LearningReviews,
  type LessonFocus,
  LessonPanel,
  useLearningActivity,
} from "./contextual-lesson";
import { useDepth } from "./depth-context";
import { CacheExperiment, QueueExperiment } from "./field-experiments";
import { GuideIcon } from "./field-guide";
import { LearnHomeProgress } from "./learn-home-progress";
import { LearningConceptMap } from "./learning-concept-map";
import { LearningPanel } from "./learning-panel";
import { LearningPath } from "./learning-path";
import { LearningProject } from "./learning-project";
import {
  buildEvidenceByConcept,
  resolveConceptState,
  useMasteryEvidence,
} from "./mastery-evidence-panel";
import type { Depth } from "./teaching";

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
    queryFn: () =>
      api<{ concepts: Concept[]; truncated?: boolean }>(
        `${base}/concepts?limit=10000`,
      ),
  });
}

export function useReviews() {
  return useQuery({
    queryKey: ["practice", "reviews"],
    queryFn: () => api<{ items: Review[] }>("/reviews"),
  });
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
  askLesson,
  askProject,
  changesContent,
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
  askLesson: (question: string, depth: Depth) => void;
  askProject: (
    question: string,
    depth: Depth,
    source?: { path: string; line: number },
  ) => void;
  changesContent?: (back: () => void) => ReactNode;
}) {
  const [mode, setMode] = useState<
    "path" | "concepts" | "practice" | "changes"
  >("path");
  const { depth } = useDepth();
  const concepts = useConcepts(base);
  const activity = useLearningActivity(base);
  const evidence = useMasteryEvidence(base);
  const evidenceByConcept = buildEvidenceByConcept(evidence.data?.items);
  const [search, setSearch] = useState("");
  const filtered = concepts.data?.concepts.filter((concept) =>
    [concept.name, ...(concept.aliases ?? [])].some((name) =>
      name.toLowerCase().includes(search.trim().toLowerCase()),
    ),
  );
  const topics = [...(filtered ?? [])].sort((a, b) => {
    const aStarted =
      resolveConceptState(
        activity.data?.states[a.id],
        evidenceByConcept.get(a.id),
      ).state !== "encountered";
    const bStarted =
      resolveConceptState(
        activity.data?.states[b.id],
        evidenceByConcept.get(b.id),
      ).state !== "encountered";
    return Number(bStarted) - Number(aStarted) || a.name.localeCompare(b.name);
  });
  const categories = [...new Set(topics.map((topic) => topic.category))].sort();
  const error = concepts.error ?? activity.error ?? evidence.error;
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
            <button
              type="button"
              className="fg-source-link"
              onClick={() => choose()}
            >
              {mode === "concepts"
                ? "Back to concepts"
                : mode === "changes"
                  ? "Back to changes"
                  : "Back to learning path"}
            </button>
            <h2>Concept atlas</h2>
            <ul>
              {(concepts.data?.concepts ?? []).map((concept) => (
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
            askLesson={askLesson}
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
          <h2 className="sr-only">Learn this project</h2>
          <nav
            className="learn-mode flex flex-wrap gap-2"
            aria-label="Learning sections"
          >
            {(
              [
                ["path", "Learning path"],
                ["concepts", "Concepts"],
                ["changes", "Learn from changes"],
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
          </nav>
          {mode === "changes" &&
            (changesContent ? (
              changesContent(() => setMode("path"))
            ) : (
              <button type="button" className="action" onClick={openChanges}>
                Open changes
              </button>
            ))}
          {mode === "path" && concepts.data && (
            <LearnHomeProgress
              base={base}
              topics={concepts.data.concepts}
              choose={choose}
            />
          )}
          {mode === "path" && (
            <>
              <LearningPath
                base={base}
                activity={activity.data}
                evidenceReports={evidence.data?.items}
                choose={choose}
                open={open}
              />
              <LearningProject
                base={base}
                open={open}
                openCapability={openCapability}
                ask={(question, source) => askProject(question, depth, source)}
              />
            </>
          )}
          {mode === "practice" && !versionId && (
            <div className="learn-mode flex flex-wrap gap-2 pt-2">
              <button type="button" className="action" onClick={practice}>
                Open quick practice
              </button>
            </div>
          )}
          {mode === "practice" && versionId && (
            <div className="mt-4">
              <LearningPanel
                key={`${base}:${versionId}`}
                base={base}
                versionId={versionId}
                open={open}
              />
            </div>
          )}
          {mode === "path" && !!activity.data?.recent.length && (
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
              {Boolean(concepts.data?.concepts.length) && (
                <label className="field learn-search">
                  Find a concept
                  <input
                    type="search"
                    placeholder="Name or alias"
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                  />
                </label>
              )}
              <details className="fg-lesson-reading">
                <summary>Explore concept relationships</summary>
                <LearningConceptMap base={base} choose={choose} />
              </details>
              {concepts.data?.truncated && (
                <p role="status">
                  Only the first 10,000 indexed concepts are shown.
                </p>
              )}
              {concepts.isPending && (
                <p role="status">Reading indexed concepts…</p>
              )}
              {concepts.data?.concepts.length === 0 && (
                <p>No concepts have been indexed in this snapshot.</p>
              )}
              {search && topics.length === 0 && (
                <p role="status">No concept matches this search.</p>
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
                              resolveConceptState(
                                activity.data?.states[concept.id],
                                evidenceByConcept.get(concept.id),
                              ).label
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
      {mode !== "practice" && (
        <>
          <LearningReviews
            base={base}
            activity={activity.data}
            choose={choose}
          />
          <LearningHistory
            activity={activity.data}
            openAttempt={openHistoricalLesson}
          />
        </>
      )}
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

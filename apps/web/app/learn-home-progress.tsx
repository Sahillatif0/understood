"use client";

import { type LessonFocus, useLearningActivity } from "./contextual-lesson";
import {
  buildEvidenceByConcept,
  isPracticedState,
  resolveConceptState,
  summarizeSnapshotProgress,
  useMasteryEvidence,
} from "./mastery-evidence-panel";
import type { Depth } from "./teaching";

type Topic = { id: string; name: string; prerequisites: string[] };
type ExploredFocus = { path?: string; line?: number; depth?: Depth };
type RecentlyExplored = {
  id: string;
  name: string;
  explored_at: string;
  focus?: ExploredFocus | null;
};

/** Suggestions use the current index, mastery evidence, and project learning activity. */
export function LearnHomeProgress({
  base,
  topics,
  choose,
}: {
  base: string;
  topics: Topic[];
  choose: (focus: LessonFocus) => void;
}) {
  const activity = useLearningActivity(base);
  const evidence = useMasteryEvidence(base);
  if (activity.isPending && evidence.isPending)
    return <p role="status">Loading learning activity…</p>;
  if (activity.error && evidence.error)
    return <p role="alert">Could not load learning activity.</p>;
  if ((!activity.data && !evidence.data) || !topics.length) return null;

  const data = activity.data;
  const topicIds = topics.map((topic) => topic.id);
  const indexed = new Set(topicIds);
  const evidenceByConcept = buildEvidenceByConcept(evidence.data?.items);
  const stateFor = (id: string) =>
    resolveConceptState(data?.states[id], evidenceByConcept.get(id)).state;
  const summary = summarizeSnapshotProgress(
    topicIds,
    data?.states,
    data?.reviews.map((review) => review.concept_id),
    evidence.data?.items,
  );
  const activityReview = data?.reviews.find((review) =>
    indexed.has(review.concept_id),
  );
  const evidenceReview = evidence.data?.items.find(
    (item) => indexed.has(item.concept_id) && item.review.status === "due",
  );
  const hasReview = Boolean(activityReview || evidenceReview);
  const recentlyExplored = (
    data as
      | (typeof data & { recently_explored?: RecentlyExplored[] })
      | undefined
  )?.recently_explored;
  const recent =
    recentlyExplored !== undefined
      ? recentlyExplored.find(
          (topic) => indexed.has(topic.id) && stateFor(topic.id) === "explored",
        )
      : data?.recent.find(
          (topic) => indexed.has(topic.id) && stateFor(topic.id) === "explored",
        );
  const recentFocus =
    recent && "focus" in recent && recent.focus ? recent.focus : undefined;
  const unstarted = topics.filter(
    (topic) => stateFor(topic.id) === "encountered",
  );
  const next =
    unstarted.find((topic) =>
      topic.prerequisites.every(
        (id) => !indexed.has(id) || isPracticedState(stateFor(id)),
      ),
    ) ?? unstarted[0];
  const focus: LessonFocus | undefined = activityReview
    ? { id: activityReview.concept_id, ...activityReview.focus }
    : evidenceReview
      ? { id: evidenceReview.concept_id }
      : recent
        ? { id: recent.id, ...recentFocus }
        : next
          ? { id: next.id }
          : undefined;
  const title =
    activityReview?.name ??
    evidenceReview?.concept_name ??
    recent?.name ??
    next?.name;
  const reason = activityReview
    ? activityReview.reason === "source_changed"
      ? "The source changed since your last practice."
      : "This topic is due for review."
    : evidenceReview
      ? "A spaced review from your graded practice is due."
      : recent
        ? "Continue a topic you explored."
        : "Start a concept found in this snapshot.";

  return (
    <section
      className="learn-progress space-y-2"
      aria-label="Your learning progress"
    >
      <h3 className="font-semibold">Your learning progress</h3>
      <p className="text-sm text-muted">
        Snapshot-scoped progress from graded assessments and lesson activity
      </p>
      {evidence.data?.is_historical_snapshot && (
        <p className="text-xs text-muted">
          Historical snapshot: future attempts and current workspace-wide review
          state are excluded.
        </p>
      )}
      <progress
        aria-label="Concepts started"
        value={summary.started}
        max={topics.length}
      />
      <p>
        {summary.started} of {topics.length} started · {summary.counts.explored}{" "}
        explored · {summary.counts.practiced} practiced ·{" "}
        {summary.counts.demonstrated} demonstrated · {summary.counts.mastered}{" "}
        meeting criteria · {summary.reviewsDue} reviews due
      </p>
      {focus && (
        <div className="learn-next">
          <h4 className="font-semibold">Continue learning · {title}</h4>
          <p className="text-sm text-muted">{reason}</p>
          <button
            type="button"
            className="action fg-primary"
            onClick={() => choose(focus)}
          >
            {hasReview
              ? "Review topic"
              : recent
                ? "Continue lesson"
                : "Start lesson"}
          </button>
        </div>
      )}
      <p className="text-sm text-muted">
        Demonstrated means at least one verified correct exercise. Meeting
        criteria reflects configured product criteria for repeated, unassisted,
        spaced practice.
      </p>
      {evidence.error && (
        <p className="text-xs text-muted" role="status">
          Detailed mastery criteria evidence is unavailable; showing lesson
          activity only.
        </p>
      )}
    </section>
  );
}

"use client";

import { type LessonFocus, useLearningActivity } from "./contextual-lesson";
import type { Depth } from "./teaching";

type Topic = { id: string; name: string; prerequisites: string[] };
type ExploredFocus = { path?: string; line?: number; depth?: Depth };
type RecentlyExplored = {
  id: string;
  name: string;
  explored_at: string;
  focus?: ExploredFocus | null;
};

/** Suggestions use the current index and recorded project learning activity. */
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
  if (activity.isPending)
    return <p role="status">Loading learning activity…</p>;
  if (activity.error)
    return <p role="alert">Could not load learning activity.</p>;
  if (!activity.data || !topics.length) return null;

  const data = activity.data;
  const indexed = new Set(topics.map((topic) => topic.id));
  const due = data.reviews.filter((review) => indexed.has(review.concept_id));
  const review = due[0];
  const recentlyExplored = (
    data as typeof data & { recently_explored?: RecentlyExplored[] }
  ).recently_explored;
  const recent =
    recentlyExplored !== undefined
      ? recentlyExplored.find(
          (topic) =>
            indexed.has(topic.id) && data.states[topic.id] === "explored",
        )
      : data.recent.find(
          (topic) =>
            indexed.has(topic.id) && data.states[topic.id] === "explored",
        );
  const recentFocus =
    recent && "focus" in recent && recent.focus ? recent.focus : undefined;
  const unstarted = topics.filter((topic) => !data.states[topic.id]);
  const next =
    unstarted.find((topic) =>
      topic.prerequisites.every(
        (id) =>
          !indexed.has(id) ||
          ["practiced", "demonstrated"].includes(data.states[id] ?? ""),
      ),
    ) ?? unstarted[0];
  const focus: LessonFocus | undefined = review
    ? { id: review.concept_id, ...review.focus }
    : recent
      ? { id: recent.id, ...recentFocus }
      : next
        ? { id: next.id }
        : undefined;
  const title = review?.name ?? recent?.name ?? next?.name;
  const reason = review
    ? review.reason === "source_changed"
      ? "The source changed since your last practice."
      : "This topic is due for review."
    : recent
      ? "Continue a topic you explored."
      : "Start a concept found in this snapshot.";
  const started = topics.filter((topic) => !!data.states[topic.id]).length;
  const practiced = topics.filter((topic) =>
    ["practiced", "demonstrated"].includes(data.states[topic.id] ?? ""),
  ).length;
  const demonstrated = topics.filter(
    (topic) => data.states[topic.id] === "demonstrated",
  ).length;

  return (
    <section
      className="learn-progress space-y-2"
      aria-label="Your learning progress"
    >
      <h3 className="font-semibold">Your learning progress</h3>
      <p className="text-sm text-muted">
        Recent project activity for concepts in this snapshot
      </p>
      <progress
        aria-label="Concepts started"
        value={started}
        max={topics.length}
      />
      <p>
        {started} of {topics.length} started · {practiced} practiced ·{" "}
        {demonstrated} demonstrated · {due.length} reviews due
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
            {review
              ? "Review topic"
              : recent
                ? "Continue lesson"
                : "Start lesson"}
          </button>
        </div>
      )}
      <p className="text-sm text-muted">
        Demonstrated means the recorded exercise criteria were met. Progress
        uses recent project history through this version.
      </p>
    </section>
  );
}

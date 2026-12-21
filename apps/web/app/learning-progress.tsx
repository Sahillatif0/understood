"use client";

import { useLearningActivity } from "./contextual-lesson";

type Topic = { id: string; name: string };

export function LearningProgress({
  base,
  topics,
}: {
  base: string;
  topics: Topic[];
}) {
  const activity = useLearningActivity(base);
  if (activity.isPending)
    return <p role="status">Loading learning progress…</p>;
  if (activity.error)
    return <p role="alert">Learning progress is unavailable.</p>;
  if (!activity.data || topics.length === 0) return null;

  const states = activity.data.states;
  const count = (state: string) =>
    topics.filter((topic) => states[topic.id] === state).length;
  const due = activity.data.reviews.filter((review) =>
    topics.some((topic) => topic.id === review.concept_id),
  );
  const started = topics.filter((topic) => !!states[topic.id]).length;
  return (
    <section
      className="practice-question space-y-2"
      aria-label="Learning progress for this project"
    >
      <h3 className="font-semibold">Learning progress</h3>
      <p className="text-sm text-muted">
        Concepts indexed in this snapshot, based on recent learning activity
        from this project up to this version.
      </p>
      <progress
        aria-label="Concepts started"
        value={started}
        max={topics.length}
      />
      <p>
        {started} of {topics.length} concepts started
      </p>
      <ul className="text-sm text-muted">
        <li>{count("explored")} explored</li>
        <li>{count("practiced")} practiced</li>
        <li>{count("demonstrated")} demonstrated in an exercise</li>
        <li>{due.length} reviews due</li>
      </ul>
      <p className="text-sm text-muted">
        Demonstrated means the recorded exercise criteria were met. Reviews can
        be due because time passed or source changed.
      </p>
    </section>
  );
}

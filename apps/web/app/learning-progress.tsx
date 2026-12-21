"use client";

import { useLearningActivity } from "./contextual-lesson";
import {
  MasteryEvidencePanel,
  summarizeSnapshotProgress,
  useMasteryEvidence,
} from "./mastery-evidence-panel";

type Topic = { id: string; name: string };

export function LearningProgress({
  base,
  topics,
}: {
  base: string;
  topics: Topic[];
}) {
  const activity = useLearningActivity(base);
  const evidence = useMasteryEvidence(base);
  if (activity.isPending && evidence.isPending)
    return <p role="status">Loading learning progress…</p>;
  if (activity.error && evidence.error)
    return <p role="alert">Learning progress is unavailable.</p>;
  if ((!activity.data && !evidence.data) || topics.length === 0) return null;

  const topicIds = topics.map((topic) => topic.id);
  const topicIdSet = new Set(topicIds);
  const scopedReports = (evidence.data?.items ?? []).filter((item) =>
    topicIdSet.has(item.concept_id),
  );
  const summary = summarizeSnapshotProgress(
    topicIds,
    activity.data?.states,
    activity.data?.reviews.map((review) => review.concept_id),
    scopedReports,
  );
  return (
    <section
      className="practice-question space-y-2"
      aria-label="Learning progress for this project"
    >
      <h3 className="font-semibold">Learning progress</h3>
      <p className="text-sm text-muted">
        Snapshot-scoped progress for concepts indexed in this version, combining
        graded assessments and recorded lesson activity.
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
        {summary.started} of {topics.length} concepts started
      </p>
      <ul className="text-sm text-muted">
        <li>{summary.counts.explored} explored</li>
        <li>{summary.counts.practiced} practiced</li>
        <li>{summary.counts.demonstrated} demonstrated</li>
        <li>{summary.counts.mastered} meeting criteria</li>
        <li>{summary.reviewsDue} reviews due</li>
      </ul>
      <p className="text-sm text-muted">
        Demonstrated means at least one verified correct exercise. Meeting
        criteria means configured product criteria for repeated, unassisted,
        spaced practice are met — not a guarantee of true understanding.
      </p>
      {activity.error && (
        <p className="text-xs text-muted" role="status">
          Lesson activity history is unavailable; showing mastery evidence only.
        </p>
      )}
      {evidence.error ? (
        <p className="text-xs text-muted" role="status">
          Detailed mastery criteria evidence is unavailable.
        </p>
      ) : (
        scopedReports.length > 0 && (
          <details className="text-sm">
            <summary className="cursor-pointer font-medium">
              View exercise &amp; spaced review evidence
            </summary>
            <div className="pt-2">
              <MasteryEvidencePanel
                reports={scopedReports}
                isHistoricalSnapshot={evidence.data?.is_historical_snapshot}
                policyNote={evidence.data?.criteria_policy.note}
              />
            </div>
          </details>
        )
      )}
    </section>
  );
}

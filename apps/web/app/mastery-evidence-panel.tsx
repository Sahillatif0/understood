"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

export type ProgressState =
  | "encountered"
  | "explored"
  | "practiced"
  | "demonstrated"
  | "mastered";

export type ReviewStatus = "not_scheduled" | "scheduled" | "due";

export type EvidenceBreakdown = {
  explored_events: number;
  assessment_attempts: number;
  assessment_passes: number;
  distinct_assessments_attempted: number;
  distinct_assessments_passed: number;
  independent_assessment_attempts: number;
  independent_assessment_passes: number;
  delayed_recall_attempts?: number;
  delayed_recall_passes?: number;
  distinct_independent_exercises_passed: number;
  assisted_assessment_passes: number;
  distinct_evidence_paths: number;
  distinct_categories_passed: string[];
  reflection_attempts: number;
  reflection_passes: number;
  distinct_reflections_passed: number;
  reflection_hints_unknown: boolean;
  earliest_independent_pass_at: string | null;
  latest_independent_pass_at: string | null;
  independent_spacing_hours: number | null;
  latest_attempt_at: string | null;
  latest_attempt_correct: boolean | null;
  latest_attempt_independent: boolean | null;
  mastery_summary_attempts: number | null;
  mastery_summary_successes: number | null;
  mastery_summary_streak: number | null;
};

export type SpacedReviewStatus = {
  status: ReviewStatus;
  due_at: string | null;
  last_practiced_at: string | null;
  overdue_hours: number | null;
  source: "concept_mastery" | "none";
};

export type ConceptProgressReport = {
  concept_id: string;
  concept_name: string;
  state: ProgressState;
  mastery_supported: boolean;
  is_historical_snapshot?: boolean;
  evidence: EvidenceBreakdown;
  review: SpacedReviewStatus;
  unmet_mastery_criteria: string[];
  limitations: string[];
};

export type MasteryCriteriaPolicy = {
  min_distinct_exercises: number;
  min_independent_passes: number;
  min_spacing_hours: number;
  require_latest_correct: boolean;
  require_not_overdue: boolean;
  note: string;
};

export type MasteryEvidenceResponse = {
  repository_id: string;
  version_id: string;
  is_historical_snapshot: boolean;
  criteria_policy: MasteryCriteriaPolicy;
  items: ConceptProgressReport[];
};

export function useMasteryEvidence(base: string) {
  return useQuery({
    queryKey: ["mastery-evidence", base],
    queryFn: ({ signal }) =>
      api<MasteryEvidenceResponse>(`${base}/mastery-evidence`, { signal }),
  });
}

/**
 * Query keys that must be invalidated whenever graded assessments, reflections,
 * lesson opens, or review actions mutate learning state for a snapshot.
 */
export function progressQueryKeysToInvalidate(base: string): string[][] {
  return [
    ["practice"],
    ["mastery-evidence", base],
    [base, "learning-activity"],
    [base, "curriculum"],
  ];
}

const STATE_RANK: Record<ProgressState, number> = {
  encountered: 0,
  explored: 1,
  practiced: 2,
  demonstrated: 3,
  mastered: 4,
};

function isProgressState(value: string | undefined): value is ProgressState {
  return (
    value === "encountered" ||
    value === "explored" ||
    value === "practiced" ||
    value === "demonstrated" ||
    value === "mastered"
  );
}

export function isPracticedState(state: ProgressState): boolean {
  return (
    state === "practiced" || state === "demonstrated" || state === "mastered"
  );
}

export function isDemonstratedState(state: ProgressState): boolean {
  return state === "demonstrated" || state === "mastered";
}

export function buildEvidenceByConcept(
  reports?: ConceptProgressReport[],
): Map<string, ConceptProgressReport> {
  const map = new Map<string, ConceptProgressReport>();
  for (const report of reports ?? []) {
    map.set(report.concept_id, report);
  }
  return map;
}

export function resolveConceptState(
  activityState?: string,
  evidenceReport?: ConceptProgressReport,
): { state: ProgressState; masterySupported: boolean; label: string } {
  const masterySupported = Boolean(
    evidenceReport?.state === "mastered" && evidenceReport.mastery_supported,
  );
  let state: ProgressState = "encountered";

  if (evidenceReport) {
    state =
      evidenceReport.state === "mastered" && !evidenceReport.mastery_supported
        ? "demonstrated"
        : evidenceReport.state;
  }

  // Activity can reflect a just-recorded lesson open/reflection before
  // mastery-evidence refetches; never allow it to claim "mastered".
  if (isProgressState(activityState)) {
    const cappedActivity: ProgressState =
      activityState === "mastered" ? "demonstrated" : activityState;
    if (STATE_RANK[cappedActivity] > STATE_RANK[state]) {
      state = cappedActivity;
    }
  }

  return {
    state,
    masterySupported,
    label: progressStateLabel(state, masterySupported),
  };
}

export function summarizeSnapshotProgress(
  topicIds: string[],
  activityStates?: Record<string, string>,
  activityReviewConceptIds?: string[],
  evidenceReports?: ConceptProgressReport[],
) {
  const evidenceByConcept = buildEvidenceByConcept(evidenceReports);
  const indexed = new Set(topicIds);
  const counts: Record<ProgressState, number> = {
    encountered: 0,
    explored: 0,
    practiced: 0,
    demonstrated: 0,
    mastered: 0,
  };
  let started = 0;

  for (const id of topicIds) {
    const { state } = resolveConceptState(
      activityStates?.[id],
      evidenceByConcept.get(id),
    );
    counts[state] += 1;
    if (state !== "encountered") started += 1;
  }

  const dueConceptIds = new Set<string>();
  for (const id of activityReviewConceptIds ?? []) {
    if (indexed.has(id)) dueConceptIds.add(id);
  }
  for (const report of evidenceReports ?? []) {
    if (indexed.has(report.concept_id) && report.review.status === "due") {
      dueConceptIds.add(report.concept_id);
    }
  }

  return {
    total: topicIds.length,
    started,
    counts,
    practicedOrHigher: counts.practiced + counts.demonstrated + counts.mastered,
    dueConceptIds,
    reviewsDue: dueConceptIds.size,
  };
}

const STATE_LABELS: Record<ProgressState, string> = {
  encountered: "Encountered",
  explored: "Explored",
  practiced: "Practiced",
  demonstrated: "Demonstrated",
  mastered: "Meets criteria",
};

const STATE_DESCRIPTIONS: Record<ProgressState, string> = {
  encountered: "Indexed in this snapshot; no learner activity recorded yet.",
  explored: "Lesson viewed, without any practice attempts recorded yet.",
  practiced: "Exercise attempted, without a verified correct result yet.",
  demonstrated:
    "Correct in at least one exercise, but product criteria for repeated unassisted spaced practice are not all met.",
  mastered:
    "Meets configured product criteria for repeated, unassisted, spaced practice (not a guarantee of true understanding).",
};

export function progressStateLabel(
  state: ProgressState,
  masterySupported: boolean,
): string {
  // Guardrail: never display the meets-criteria label unless backend evidence supports it.
  if (state === "mastered" && !masterySupported) {
    return STATE_LABELS.demonstrated;
  }
  return STATE_LABELS[state] ?? STATE_LABELS.encountered;
}

export function formatUnmetCriterion(code: string): string {
  if (code.startsWith("requires_distinct_exercises:")) {
    const counts = code.split(":")[1] ?? "";
    return `Needs distinct unassisted exercises passed (${counts})`;
  }
  if (code.startsWith("requires_independent_passes:")) {
    const counts = code.split(":")[1] ?? "";
    return `Needs unassisted passes without hints (${counts})`;
  }
  if (code.startsWith("requires_spacing_hours:")) {
    const counts = code.split(":")[1] ?? "";
    return `Needs spaced review gap between passes (${counts} hours)`;
  }
  if (code === "latest_attempt_incorrect") {
    return "Most recent graded attempt was incorrect";
  }
  if (code === "spaced_review_due") {
    return "Scheduled spaced review is currently due";
  }
  return code;
}

export function summarizeProgressReports(reports: ConceptProgressReport[]) {
  const counts: Record<ProgressState, number> = {
    encountered: 0,
    explored: 0,
    practiced: 0,
    demonstrated: 0,
    mastered: 0,
  };
  let reviewsDue = 0;
  let hintsUnknownCount = 0;
  for (const report of reports) {
    const safeState: ProgressState =
      report.state === "mastered" && !report.mastery_supported
        ? "demonstrated"
        : report.state;
    counts[safeState] += 1;
    if (report.review.status === "due") reviewsDue += 1;
    if (report.evidence.reflection_hints_unknown) hintsUnknownCount += 1;
  }
  return { total: reports.length, counts, reviewsDue, hintsUnknownCount };
}

function formatSpacing(hours: number | null): string {
  if (hours === null) return "none";
  if (hours < 24) return `${hours.toFixed(1)} h`;
  return `${(hours / 24).toFixed(1)} d`;
}

/**
 * Standalone, read-only panel displaying concept progress against product
 * mastery criteria and the underlying exercise/review evidence.
 */
export function MasteryEvidencePanel({
  reports,
  title = "Mastery criteria evidence",
  isHistoricalSnapshot = false,
  policyNote,
}: {
  reports: ConceptProgressReport[];
  title?: string;
  isHistoricalSnapshot?: boolean;
  policyNote?: string;
}) {
  if (reports.length === 0) return null;
  const summary = summarizeProgressReports(reports);
  const effectivePolicyNote =
    policyNote ??
    "Product criteria require at least 2 distinct exercises passed without hints, spaced at least 24 hours apart, with the latest attempt correct and no overdue review — not proof or a guarantee of true understanding.";

  return (
    <section className="space-y-3" aria-label={title}>
      <header className="space-y-1">
        <h3 className="font-semibold">{title}</h3>
        <p className="text-sm text-muted">
          {summary.counts.encountered} encountered · {summary.counts.explored}{" "}
          explored · {summary.counts.practiced} practiced ·{" "}
          {summary.counts.demonstrated} demonstrated · {summary.counts.mastered}{" "}
          meeting criteria · {summary.reviewsDue} reviews due
        </p>
        <p className="text-xs text-muted">{effectivePolicyNote}</p>
        {isHistoricalSnapshot && (
          <p className="text-xs text-muted">
            Historical snapshot: future attempts and current workspace-wide
            summary state are excluded.
          </p>
        )}
      </header>

      <ul className="space-y-2">
        {reports.map((report) => {
          const safeState: ProgressState =
            report.state === "mastered" && !report.mastery_supported
              ? "demonstrated"
              : report.state;
          const label = progressStateLabel(
            report.state,
            report.mastery_supported,
          );
          return (
            <li
              key={report.concept_id}
              className="rounded border p-3 space-y-2"
              data-progress-state={safeState}
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <strong className="font-medium">{report.concept_name}</strong>
                <span className="text-xs font-medium">{label}</span>
              </div>
              <p className="text-xs text-muted">
                {STATE_DESCRIPTIONS[safeState]}
              </p>

              <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
                <div>
                  <dt className="text-muted">Distinct unassisted passes</dt>
                  <dd>
                    {report.evidence.distinct_independent_exercises_passed}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted">Independent spacing</dt>
                  <dd>
                    {formatSpacing(report.evidence.independent_spacing_hours)}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted">Graded assessments</dt>
                  <dd>
                    {report.evidence.assessment_passes} /{" "}
                    {report.evidence.assessment_attempts} passed (
                    {report.evidence.assisted_assessment_passes} with hints)
                  </dd>
                </div>
                <div>
                  <dt className="text-muted">Reflections</dt>
                  <dd>
                    {report.evidence.reflection_passes} /{" "}
                    {report.evidence.reflection_attempts} correct
                    {report.evidence.reflection_hints_unknown
                      ? " (hints unrecorded)"
                      : ""}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted">Spaced review</dt>
                  <dd>
                    {report.review.status === "due"
                      ? `Due${report.review.overdue_hours !== null ? ` (${formatSpacing(report.review.overdue_hours)} overdue)` : ""}`
                      : report.review.status === "scheduled"
                        ? "Scheduled"
                        : "Not scheduled"}
                  </dd>
                </div>
              </dl>

              {report.unmet_mastery_criteria.length > 0 && (
                <div className="text-xs space-y-1">
                  <p className="font-medium text-muted">
                    Remaining product criteria
                  </p>
                  <ul className="list-disc pl-4 space-y-0.5 text-muted">
                    {report.unmet_mastery_criteria.map((criterion) => (
                      <li key={criterion}>{formatUnmetCriterion(criterion)}</li>
                    ))}
                  </ul>
                </div>
              )}

              {report.limitations.length > 0 && (
                <div className="text-xs space-y-1">
                  <p className="font-medium text-muted">Data limitations</p>
                  <ul className="list-disc pl-4 space-y-0.5 text-muted">
                    {report.limitations.map((limitation) => (
                      <li key={limitation}>{limitation}</li>
                    ))}
                  </ul>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

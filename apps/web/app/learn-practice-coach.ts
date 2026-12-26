import type { MasteryEvidenceResponse } from "./mastery-evidence-panel";

type Topic = { id: string; name: string };

export function recommendPractice<T extends Topic>(
  snapshot: MasteryEvidenceResponse | undefined,
  versionId: string,
  topics: T[],
  selectedId?: string,
) {
  if (!snapshot || snapshot.version_id !== versionId) return;
  const indexed = new Map(topics.map((topic) => [topic.id, topic]));
  const candidates = snapshot.items.filter(
    (item) =>
      indexed.has(item.concept_id) &&
      (!selectedId || item.concept_id === selectedId) &&
      item.evidence.assessment_attempts > 0,
  );
  candidates.sort(
    (a, b) =>
      Number(b.review.status === "due") - Number(a.review.status === "due") ||
      Number(b.evidence.latest_attempt_correct === false) -
        Number(a.evidence.latest_attempt_correct === false) ||
      (b.evidence.latest_attempt_at ?? "").localeCompare(
        a.evidence.latest_attempt_at ?? "",
      ),
  );
  const report = candidates[0];
  if (!report) return;
  const topic = indexed.get(report.concept_id);
  if (!topic) return;
  const evidence = report.evidence;
  if (evidence.latest_attempt_correct === false) {
    const misses = evidence.assessment_attempts - evidence.assessment_passes;
    return {
      topic,
      category: "explain",
      difficulty: "easy",
      reason:
        misses > 1
          ? `You missed ${misses} of ${evidence.assessment_attempts} attempts, including the latest. Trace one example before answering.`
          : "You missed the last question. Explain one example in your own words first.",
    };
  }
  if (evidence.latest_attempt_correct !== true) return;
  if (evidence.latest_attempt_independent === false) {
    return {
      topic,
      category: "explain",
      difficulty: "easy",
      reason:
        "You passed with a hint. Try explaining the code without a hint this time.",
    };
  }
  if (report.review.status === "due") {
    return {
      topic,
      category: "explain",
      difficulty: "medium",
      reason: "A review is due. Recall the behavior before opening the source.",
    };
  }
  const passes = evidence.distinct_independent_exercises_passed;
  if (passes >= 2 && evidence.latest_attempt_independent === true) {
    return {
      topic,
      category: "defend",
      difficulty: "hard",
      reason: `You passed ${passes} different exercises without hints. Compare two approaches and justify your choice.`,
    };
  }
}

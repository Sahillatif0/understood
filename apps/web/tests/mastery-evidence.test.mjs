import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

// Transpile the pure helper exports from mastery-evidence-panel.tsx for Node testing.
const source = readFileSync(
  new URL("../app/mastery-evidence-panel.tsx", import.meta.url),
  "utf8",
);
const { outputText } = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
    jsx: ts.JsxEmit.ReactJSX,
  },
});
const testSafeOutput = outputText
  .replace(
    'import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";',
    "const _jsx = (t, p) => ({ t, p }); const _jsxs = _jsx;",
  )
  .replace(
    'import { useQuery } from "@tanstack/react-query";',
    "const useQuery = (opts) => opts;",
  )
  .replace('import { api } from "./api";', "const api = async () => null;");
const dataUrl = `data:text/javascript;base64,${Buffer.from(testSafeOutput).toString("base64")}`;
const {
  buildEvidenceByConcept,
  formatUnmetCriterion,
  isDemonstratedState,
  isPracticedState,
  progressQueryKeysToInvalidate,
  progressStateLabel,
  resolveConceptState,
  summarizeProgressReports,
  summarizeSnapshotProgress,
} = await import(dataUrl);

const baseEvidence = {
  explored_events: 0,
  assessment_attempts: 0,
  assessment_passes: 0,
  distinct_assessments_attempted: 0,
  distinct_assessments_passed: 0,
  independent_assessment_attempts: 0,
  independent_assessment_passes: 0,
  distinct_independent_exercises_passed: 0,
  assisted_assessment_passes: 0,
  distinct_evidence_paths: 0,
  distinct_categories_passed: [],
  reflection_attempts: 0,
  reflection_passes: 0,
  distinct_reflections_passed: 0,
  reflection_hints_unknown: false,
  earliest_independent_pass_at: null,
  latest_independent_pass_at: null,
  independent_spacing_hours: null,
  latest_attempt_at: null,
  latest_attempt_correct: null,
  latest_attempt_independent: null,
  mastery_summary_attempts: null,
  mastery_summary_successes: null,
  mastery_summary_streak: null,
};

test("progressStateLabel uses criteria wording and downgrades unsupported mastery", () => {
  assert.equal(progressStateLabel("mastered", false), "Demonstrated");
  assert.equal(progressStateLabel("mastered", true), "Meets criteria");
  assert.equal(progressStateLabel("encountered", false), "Encountered");
});

test("summarizeProgressReports downgrades unsupported mastery and counts due reviews", () => {
  const reports = [
    {
      concept_id: "functions",
      concept_name: "Functions",
      state: "mastered",
      mastery_supported: true,
      evidence: baseEvidence,
      review: {
        status: "scheduled",
        due_at: null,
        last_practiced_at: null,
        overdue_hours: 0,
        source: "concept_mastery",
      },
      unmet_mastery_criteria: [],
      limitations: [],
    },
    {
      concept_id: "closures",
      concept_name: "Closures",
      state: "mastered",
      mastery_supported: false,
      evidence: { ...baseEvidence, reflection_hints_unknown: true },
      review: {
        status: "due",
        due_at: null,
        last_practiced_at: null,
        overdue_hours: 4,
        source: "concept_mastery",
      },
      unmet_mastery_criteria: ["spaced_review_due"],
      limitations: [],
    },
  ];
  const summary = summarizeProgressReports(reports);
  assert.equal(summary.total, 2);
  assert.equal(summary.counts.mastered, 1);
  assert.equal(summary.counts.demonstrated, 1);
  assert.equal(summary.reviewsDue, 1);
  assert.equal(summary.hintsUnknownCount, 1);
});

test("formatUnmetCriterion produces readable explanations", () => {
  assert.match(
    formatUnmetCriterion("requires_distinct_exercises:1/2"),
    /distinct unassisted exercises.*1\/2/i,
  );
  assert.match(
    formatUnmetCriterion("requires_spacing_hours:1.5/24.0"),
    /spaced review gap.*1\.5\/24\.0 hours/i,
  );
  assert.match(formatUnmetCriterion("spaced_review_due"), /due/i);
});

test("resolveConceptState combines assessment evidence and activity safely", () => {
  const report = (concept_id, state, mastery_supported = false) => ({
    concept_id,
    concept_name: concept_id,
    state,
    mastery_supported,
    evidence: baseEvidence,
    review: {
      status: "not_scheduled",
      due_at: null,
      last_practiced_at: null,
      overdue_hours: null,
      source: "none",
    },
    unmet_mastery_criteria: [],
    limitations: [],
  });

  // Assessment-only demonstrated state overrides empty/explored activity.
  assert.deepEqual(
    resolveConceptState(undefined, report("functions", "demonstrated", false)),
    {
      state: "demonstrated",
      masterySupported: false,
      label: "Demonstrated",
    },
  );
  assert.deepEqual(
    resolveConceptState("explored", report("functions", "practiced", false)),
    {
      state: "practiced",
      masterySupported: false,
      label: "Practiced",
    },
  );

  // Unsupported mastered is downgraded to Demonstrated.
  assert.deepEqual(
    resolveConceptState(undefined, report("closures", "mastered", false)),
    {
      state: "demonstrated",
      masterySupported: false,
      label: "Demonstrated",
    },
  );

  // Supported mastered keeps Meets criteria.
  assert.deepEqual(
    resolveConceptState("demonstrated", report("async", "mastered", true)),
    {
      state: "mastered",
      masterySupported: true,
      label: "Meets criteria",
    },
  );

  // Stale encountered evidence yields to a just-recorded explored activity event.
  assert.deepEqual(
    resolveConceptState("explored", report("loops", "encountered", false)),
    {
      state: "explored",
      masterySupported: false,
      label: "Explored",
    },
  );

  // Activity can never promote to mastered on its own.
  assert.deepEqual(resolveConceptState("mastered", undefined), {
    state: "demonstrated",
    masterySupported: false,
    label: "Demonstrated",
  });

  // Unstarted topic defaults to Encountered.
  assert.deepEqual(resolveConceptState(undefined, undefined), {
    state: "encountered",
    masterySupported: false,
    label: "Encountered",
  });
});

test("summarizeSnapshotProgress scopes counts and deduplicates due reviews", () => {
  const reports = [
    {
      concept_id: "functions",
      concept_name: "Functions",
      state: "demonstrated",
      mastery_supported: false,
      evidence: baseEvidence,
      review: {
        status: "due",
        due_at: null,
        last_practiced_at: null,
        overdue_hours: 2,
        source: "concept_mastery",
      },
      unmet_mastery_criteria: ["spaced_review_due"],
      limitations: [],
    },
    {
      concept_id: "outside-snapshot",
      concept_name: "Outside",
      state: "mastered",
      mastery_supported: true,
      evidence: baseEvidence,
      review: {
        status: "due",
        due_at: null,
        last_practiced_at: null,
        overdue_hours: 1,
        source: "concept_mastery",
      },
      unmet_mastery_criteria: [],
      limitations: [],
    },
  ];
  const map = buildEvidenceByConcept(reports);
  assert.equal(map.get("functions")?.state, "demonstrated");

  const summary = summarizeSnapshotProgress(
    ["functions", "variables", "closures", "loops"],
    { variables: "explored" },
    ["functions", "closures", "other-project"],
    reports,
  );
  assert.equal(summary.total, 4);
  assert.equal(summary.started, 2);
  assert.equal(summary.counts.encountered, 2);
  assert.equal(summary.counts.explored, 1);
  assert.equal(summary.counts.demonstrated, 1);
  assert.equal(summary.counts.practiced, 0);
  assert.equal(summary.counts.mastered, 0);
  assert.equal(summary.practicedOrHigher, 1);
  // functions is due in both activity and evidence; counted once.
  assert.equal(summary.reviewsDue, 2);
  assert.deepEqual([...summary.dueConceptIds].sort(), [
    "closures",
    "functions",
  ]);
  assert.equal(isPracticedState("practiced"), true);
  assert.equal(isPracticedState("explored"), false);
  assert.equal(isDemonstratedState("mastered"), true);
  assert.equal(isDemonstratedState("practiced"), false);
});

test("progressQueryKeysToInvalidate covers practice, mastery-evidence, activity, and curriculum", () => {
  const base = "/repositories/r1/versions/v1";
  assert.deepEqual(progressQueryKeysToInvalidate(base), [
    ["practice"],
    ["mastery-evidence", base],
    [base, "learning-activity"],
    [base, "curriculum"],
  ]);
});

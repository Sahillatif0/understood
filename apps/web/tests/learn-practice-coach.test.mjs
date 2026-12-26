import assert from "node:assert/strict";
import test from "node:test";
import { recommendPractice } from "../app/learn-practice-coach.ts";

const topics = [
  { id: "functions", name: "Functions" },
  { id: "classes", name: "Classes" },
];
const report = (id, overrides = {}, due = false) => ({
  concept_id: id,
  review: { status: due ? "due" : "scheduled" },
  evidence: {
    assessment_attempts: 3,
    assessment_passes: 1,
    latest_attempt_correct: false,
    latest_attempt_independent: true,
    distinct_independent_exercises_passed: 1,
    ...overrides,
  },
});
const snapshot = (...items) => ({ version_id: "active", items });
const recommend = (data, selected) =>
  recommendPractice(data, "active", topics, selected);

test("coaching requires evidence from this snapshot and an indexed concept", () => {
  const data = snapshot(report("functions"));
  assert.equal(recommend(undefined), undefined);
  assert.equal(recommend({ ...data, version_id: "other" }), undefined);
  assert.equal(recommend(snapshot(report("removed"))), undefined);
  assert.equal(
    recommend(snapshot(report("functions", { assessment_attempts: 0 }))),
    undefined,
  );
  assert.equal(recommend(data, "classes"), undefined);
});

test("due practice takes priority unless the learner selects a different concept", () => {
  const data = snapshot(
    report("functions"),
    report("classes", { latest_attempt_correct: true }, true),
  );
  assert.equal(recommend(data).topic.id, "classes");
  assert.equal(recommend(data).difficulty, "medium");
  const plan = recommend(data, "functions");
  assert.equal(plan.category, "explain");
  assert.equal(plan.difficulty, "easy");
  assert.match(plan.reason, /2 of 3/);
});

test("assisted passes prompt a retry and repeat passes cannot unlock harder practice", () => {
  const passed = { latest_attempt_correct: true, assessment_passes: 3 };
  assert.equal(recommend(snapshot(report("functions", passed))), undefined);
  const strong = { ...passed, distinct_independent_exercises_passed: 2 };
  const challenge = recommend(snapshot(report("functions", strong)));
  assert.equal(challenge.difficulty, "hard");
  assert.equal(challenge.category, "defend");
  const assisted = recommend(
    snapshot(
      report("functions", { ...strong, latest_attempt_independent: false }),
    ),
  );
  assert.equal(assisted.difficulty, "easy");
  assert.match(assisted.reason, /with a hint/);
});

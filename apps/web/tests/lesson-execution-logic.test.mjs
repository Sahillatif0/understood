import assert from "node:assert/strict";
import { test } from "node:test";
import {
  buildExecutionExercise,
  resolveCollectionFilter,
  resolveSettingsGate,
  selectExecutionExercise,
} from "../app/lesson-execution-logic.ts";
import {
  collectionFilter,
  filterBehavior,
  settingsGate,
  teachingObservation,
} from "../app/source-behavior.ts";

const parsers = {
  collectionFilter,
  filterBehavior,
  settingsGate,
  teachingObservation,
};

function ev(id, path, content, start_line = 10) {
  return { id, path, start_line, content };
}

test("collection filter exercise resolves positive and negated predicates accurately", () => {
  const positive = buildExecutionExercise(
    ev("e1", "items.py", '    return [row for row in ITEMS if row["enabled"]]'),
    parsers,
  );
  assert.equal(positive?.kind, "collection-filter");
  assert.equal(resolveCollectionFilter(positive, true).correctId, "pass");
  assert.equal(resolveCollectionFilter(positive, false).correctId, "filtered");
  assert.ok(positive.hint.length > 0);
  assert.match(resolveCollectionFilter(positive, true).explanation, /truthy/);

  const negated = buildExecutionExercise(
    ev(
      "e2",
      "items.py",
      '    return [row for row in ITEMS if not row["disabled"]]',
    ),
    parsers,
  );
  assert.equal(negated?.kind, "collection-filter");
  assert.equal(resolveCollectionFilter(negated, true).correctId, "filtered");
  assert.equal(resolveCollectionFilter(negated, false).correctId, "pass");
  assert.match(negated.hint, /not/);
  assert.match(resolveCollectionFilter(negated, false).explanation, /falsy/);
});

test("settings gate exercise tracks individual env vars and avoids claiming delivery", () => {
  const source = [
    "const { API_KEY, API_URL } = process.env;",
    "if (!API_KEY || !API_URL) {",
    '  return { status: "error" };',
    "}",
    "try {",
    "  const res = await fetch(API_URL);",
    "}",
  ].join("\n");
  const exercise = buildExecutionExercise(ev("s1", "send.ts", source), parsers);
  assert.equal(exercise?.kind, "settings-gate");
  assert.deepEqual(exercise.settings, ["API_KEY", "API_URL"]);

  const missingOne = resolveSettingsGate(exercise, {
    API_KEY: false,
    API_URL: true,
  });
  assert.equal(missingOne.correctId, "error");
  assert.match(missingOne.explanation, /API_KEY/);

  const allPresent = resolveSettingsGate(exercise, {
    API_KEY: true,
    API_URL: true,
  });
  assert.equal(allPresent.correctId, "fetch");
  assert.match(allPresent.explanation, /whether delivery succeeds/);
  assert.match(allPresent.explanation, /depend on the code inside the block/);
  assert.doesNotMatch(allPresent.options[1].label, /Proceeds to attempt/);

  const withExtraProp = [
    "const { API_KEY, API_URL, API_SECRET } = process.env;",
    "if (!API_KEY || !API_URL || !API_SECRET) {",
    '  return { status: "error", message: "Missing config" };',
    "}",
    "try {",
    "  const res = await fetch(API_URL);",
    "}",
  ].join("\n");
  const extraExercise = buildExecutionExercise(
    ev("s2", "send.ts", withExtraProp),
    parsers,
  );
  assert.equal(extraExercise?.kind, "settings-gate");
  assert.match(extraExercise.expression, /message: "Missing config"/);

  const missingAll = resolveSettingsGate(extraExercise, {});
  assert.equal(missingAll.correctId, "error");
  assert.match(missingAll.explanation, /API_KEY, API_URL, API_SECRET are missing/);
});

test("string normalization handles CRLF endings and both scenarios", () => {
  const norm = buildExecutionExercise(
    ev("n1", "label.ts", "  return label.trim().toLowerCase();\r\n"),
    parsers,
  );
  assert.equal(norm?.kind, "choice-scenario");
  assert.equal(norm.variant, "string-normalization");
  assert.equal(norm.expression, "return label.trim().toLowerCase();");
  assert.equal(norm.scenarios.length, 2);
  assert.equal(norm.scenarios[0].resolution.correctId, "trimmed-lower");
  assert.equal(norm.scenarios[1].resolution.correctId, "trimmed-lower");
  assert.equal(norm.scenarios[0].resolution.trace.length, 3);

  const total = buildExecutionExercise(
    ev("n2", "stats.py", "    return sum(scores)"),
    parsers,
  );
  assert.equal(total?.kind, "choice-scenario");
  assert.equal(total.variant, "number-total");
  assert.match(total.note, /ordinary whole numbers/);
  assert.equal(total.scenarios[0].resolution.correctId, "7");
  assert.equal(total.scenarios[1].resolution.correctId, "8");
});

test("type guard, not-found, 202 acceptance, and row claim exercises preserve evidence limits", () => {
  const guard = buildExecutionExercise(
    ev(
      "g1",
      "handler.ts",
      '  if (typeof name !== "string") return res.sendStatus(400);',
    ),
    parsers,
  );
  assert.equal(guard?.kind, "choice-scenario");
  assert.equal(guard.variant, "type-guard-400");
  assert.equal(guard.scenarios[0].resolution.correctId, "status-400");
  assert.equal(guard.scenarios[1].resolution.correctId, "continue");

  const notFound = buildExecutionExercise(
    ev(
      "f1",
      "lookup.ts",
      "  if (!item) return res.status(404).json({});\n  return res.json(item);",
    ),
    parsers,
  );
  assert.equal(notFound?.kind, "choice-scenario");
  assert.equal(notFound.variant, "not-found-404");
  const missingScenario = notFound.scenarios[0].resolution;
  const foundScenario = notFound.scenarios[1].resolution;
  assert.equal(missingScenario.correctId, "status-404");
  assert.match(missingScenario.trace[1].label, /!item/);
  assert.match(missingScenario.trace[0].value, /null or undefined/);
  assert.equal(foundScenario.correctId, "json");
  assert.match(foundScenario.trace[1].label, /!item/);
  assert.doesNotMatch(foundScenario.options[1].label, /Returns the found JSON result/);
  assert.match(foundScenario.explanation, /exact response payload depends/);

  const accepted = buildExecutionExercise(
    ev(
      "j1",
      "jobs.py",
      '@router.post("/run", status_code=202)\ndef run():\n    return Handle(job_id=job.id)',
    ),
    parsers,
  );
  assert.equal(accepted?.kind, "choice-scenario");
  assert.equal(accepted.variant, "job-202");
  assert.match(accepted.expression, /status_code=202/);
  assert.match(accepted.expression, /job_id=job\.id/);
  assert.match(
    accepted.scenarios[0].resolution.explanation,
    /Completion depends on subsequent processing/,
  );

  const claim = buildExecutionExercise(
    ev(
      "c1",
      "worker.py",
      'job = query.with_for_update().first()\njob.status = "running"',
    ),
    parsers,
  );
  assert.equal(claim?.kind, "choice-scenario");
  assert.equal(claim.variant, "claim-work");
  assert.match(claim.expression, /with_for_update\(/);
  assert.match(claim.expression, /\.status = "running"/);
  assert.doesNotMatch(claim.prompt, /waiting row/i);
  assert.doesNotMatch(claim.prompt, /After locking/i);
  assert.equal(claim.scenarios[0].resolution.correctId, "running");
  assert.match(claim.note, /cannot confirm.*any particular job ran/i);
});

test("returns undefined gracefully for unsupported source or empty content", () => {
  assert.equal(
    buildExecutionExercise(ev("u1", "x.ts", ""), parsers),
    undefined,
  );
  assert.equal(
    buildExecutionExercise(
      ev("u2", "x.ts", "const res = await fetch(url);"),
      parsers,
    ),
    undefined,
  );
  assert.equal(
    buildExecutionExercise(
      ev("u3", "x.py", "    return average(measurements)"),
      parsers,
    ),
    undefined,
  );
});

test("selectExecutionExercise prioritizes focusPath when multiple snippets match", () => {
  const items = [
    ev("first", "a.py", "    return sum(xs)"),
    ev("second", "b.py", '    return [x for x in XS if x["active"]]'),
  ];
  const selected = selectExecutionExercise(items, parsers, "b.py");
  assert.equal(selected?.evidenceId, "second");
  assert.equal(selected?.kind, "collection-filter");
});

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import {
  buildFillCodeExercise,
  evaluateFillCodeChoice,
  evaluateFillCodeText,
  fillCodeExerciseKey,
  normalizeFillAnswer,
  selectFillCodeExercise,
} from "../app/lesson-fill-code-logic.ts";
import {
  collectionFilter,
  filterBehavior,
  settingsGate,
  teachingObservation,
  teachingObservations,
} from "../app/source-behavior.ts";

const __dirname = dirname(fileURLToPath(import.meta.url));
const appDir = join(__dirname, "..", "app");

const parsers = {
  collectionFilter,
  filterBehavior,
  settingsGate,
  teachingObservation,
  teachingObservations,
};

function ev(id, path, content, start_line = 10, end_line = start_line) {
  return { id, path, start_line, end_line, content };
}

test("collection-filter builds positive and negated choice exercises with exact citations", () => {
  const positive = buildFillCodeExercise(
    ev(
      "f1",
      "items.py",
      'def active(items):\n    return [row for row in items if row["enabled"]]',
      20,
      21,
    ),
    parsers,
  );
  assert.equal(positive?.variant, "collection-filter");
  assert.equal(positive?.inputMode, "choice");
  assert.equal(positive?.startLine, 21);
  assert.equal(positive?.citationLabel, "items.py:21");
  assert.equal(positive?.expectedValue, 'row["enabled"]');
  assert.equal(evaluateFillCodeChoice(positive, "correct").correct, true);
  assert.equal(evaluateFillCodeChoice(positive, "opposite").correct, false);
  assert.equal(evaluateFillCodeChoice(positive, "container").correct, false);

  const negated = buildFillCodeExercise(
    ev("f2", "items.py", "    return [x for x in XS if not x['disabled']]", 30),
    parsers,
  );
  assert.equal(negated?.variant, "collection-filter");
  assert.equal(negated?.expectedValue, "not x['disabled']");
  assert.match(negated.hint, /not/);
  assert.equal(evaluateFillCodeChoice(negated, "correct").correct, true);
  assert.equal(evaluateFillCodeChoice(negated, "opposite").correct, false);
  assert.match(
    evaluateFillCodeChoice(negated, "correct").filledLine,
    /if not x\['disabled'\]\]/,
  );
});

test("settings-gate builds OR-operator choice exercise and preserves delivery boundary", () => {
  const source = [
    "const { API_KEY, API_URL } = process.env;",
    "if (!API_KEY || !API_URL) {",
    '  return { status: "error" };',
    "}",
    "try {",
    "  await fetch(API_URL);",
    "}",
  ].join("\n");
  const exercise = buildFillCodeExercise(
    ev("s1", "send.ts", source, 40, 46),
    parsers,
  );
  assert.equal(exercise?.variant, "settings-gate");
  assert.equal(exercise?.inputMode, "choice");
  assert.equal(exercise?.startLine, 41);
  assert.equal(exercise?.citationLabel, "send.ts:41");
  assert.equal(evaluateFillCodeChoice(exercise, "or").correct, true);
  assert.equal(evaluateFillCodeChoice(exercise, "and").correct, false);
  assert.equal(evaluateFillCodeChoice(exercise, "eq").correct, false);
  assert.match(exercise.boundaryNote, /does not confirm external delivery/i);
});

test("string-normalization accepts normalized method names and rejects wrong case", () => {
  const exercise = buildFillCodeExercise(
    ev("n1", "label.ts", "  return label.trim().toLowerCase();\r\n", 12),
    parsers,
  );
  assert.equal(exercise?.variant, "string-normalization");
  assert.equal(exercise?.inputMode, "text");
  assert.equal(exercise?.normalizeMode, "method-name");
  assert.equal(evaluateFillCodeText(exercise, "toLowerCase()").correct, true);
  assert.equal(
    evaluateFillCodeText(exercise, "  .toLowerCase  ").correct,
    true,
  );
  assert.equal(evaluateFillCodeText(exercise, "toLowerCase").correct, true);
  assert.equal(evaluateFillCodeText(exercise, "tolowercase").correct, false);
  assert.equal(evaluateFillCodeText(exercise, "toUpperCase()").correct, false);
  assert.equal(evaluateFillCodeText(exercise, "   ").empty, true);
});

test("type-guard-400 and not-found-404 use strict status-code normalization", () => {
  const guard = buildFillCodeExercise(
    ev(
      "g1",
      "handler.ts",
      '  if (typeof name !== "string") return res.sendStatus(400);',
      15,
    ),
    parsers,
  );
  assert.equal(guard?.variant, "type-guard-400");
  assert.equal(guard?.inputMode, "text");
  assert.equal(evaluateFillCodeText(guard, " 400 ").correct, true);
  assert.equal(evaluateFillCodeText(guard, "400.0").correct, false);
  assert.equal(evaluateFillCodeText(guard, "400 ok").correct, false);
  assert.equal(evaluateFillCodeText(guard, "404").correct, false);

  const notFound = buildFillCodeExercise(
    ev(
      "nf1",
      "lookup.ts",
      "  if (!item) return res.status(404).json({});\n  return res.json(item);",
      50,
      51,
    ),
    parsers,
  );
  assert.equal(notFound?.variant, "not-found-404");
  assert.equal(notFound?.startLine, 50);
  assert.match(notFound.prompt, /!item/);
  assert.equal(evaluateFillCodeText(notFound, "404").correct, true);
  assert.equal(evaluateFillCodeText(notFound, "200").correct, false);
  assert.match(notFound.boundaryNote, /depends on surrounding code/i);
});

test("job-202, claim-work, and number-total preserve evidence boundaries", () => {
  const job = buildFillCodeExercise(
    ev(
      "j1",
      "jobs.py",
      '@router.post("/run", status_code=202)\ndef run():\n    return Handle(job_id=job.id)',
      7,
      9,
    ),
    parsers,
  );
  assert.equal(job?.variant, "job-202");
  assert.equal(job?.inputMode, "choice");
  assert.equal(evaluateFillCodeChoice(job, "202").correct, true);
  assert.equal(evaluateFillCodeChoice(job, "200").correct, false);
  assert.match(job.boundaryNote, /does not prove the job finished/i);

  const claim = buildFillCodeExercise(
    ev(
      "c1",
      "worker.py",
      'job = query.with_for_update().first()\njob.status = "running"',
      80,
      81,
    ),
    parsers,
  );
  assert.equal(claim?.variant, "claim-work");
  assert.equal(claim?.inputMode, "text");
  assert.equal(claim?.startLine, 81);
  assert.equal(evaluateFillCodeText(claim, "running").correct, true);
  assert.equal(evaluateFillCodeText(claim, '"running"').correct, true);
  assert.equal(evaluateFillCodeText(claim, "'running'").correct, true);
  assert.equal(evaluateFillCodeText(claim, "\"running'").correct, false);
  assert.equal(evaluateFillCodeText(claim, "RUNNING").correct, false);
  assert.match(claim.boundaryNote, /cannot confirm prior row state/i);

  const total = buildFillCodeExercise(
    ev("t1", "stats.py", "    return sum(scores)", 3),
    parsers,
  );
  assert.equal(total?.variant, "number-total");
  assert.equal(total?.inputMode, "choice");
  assert.equal(evaluateFillCodeChoice(total, "sum").correct, true);
  assert.equal(evaluateFillCodeChoice(total, "len").correct, false);
  assert.match(total.boundaryNote, /ordinary whole numbers/i);
});

test("rejects adversarial comment, docstring, string-literal, and inline-comment decoys", () => {
  const pyComment = '# return [x for x in items if x["ok"]]';
  assert.equal(
    buildFillCodeExercise(ev("a1", "a.py", pyComment), parsers),
    undefined,
  );

  const pyDocstring = [
    '"""',
    '    return [x for x in items if x["ok"]]',
    "    return sum(values)",
    '"""',
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("a2", "a.py", pyDocstring), parsers),
    undefined,
  );

  const jsComment = "// return label.trim().toLowerCase();";
  assert.equal(
    buildFillCodeExercise(ev("a3", "a.ts", jsComment), parsers),
    undefined,
  );

  const jsBlockComment = [
    "/*",
    '  if (typeof x !== "string") return res.sendStatus(400);',
    "*/",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("a4", "a.ts", jsBlockComment), parsers),
    undefined,
  );

  const stringDecoy =
    "const example = 'if (typeof x !== \"string\") return res.sendStatus(400);';";
  assert.equal(
    buildFillCodeExercise(ev("a5", "a.ts", stringDecoy), parsers),
    undefined,
  );

  const trailingInline =
    'if (typeof x !== "string") return res.sendStatus(400); // actually 401';
  assert.equal(
    buildFillCodeExercise(ev("a6", "a.ts", trailingInline), parsers),
    undefined,
  );
});

test("rejects ambiguous snippets with conflicting patterns", () => {
  const twoFilters = [
    '    return [row for row in ITEMS if row["enabled"]]',
    '    return [row for row in ITEMS if not row["archived"]]',
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("amb1", "items.py", twoFilters), parsers),
    undefined,
  );

  const twoStatuses = [
    "job = query.with_for_update().first()",
    'job.status = "running"',
    'job.status = "failed"',
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("amb2", "worker.py", twoStatuses), parsers),
    undefined,
  );

  const twoRouteCodes = [
    '@router.post("/run", status_code=202)',
    '@router.get("/done", status_code=200)',
    "def run():",
    "    return Handle(job_id=job.id)",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("amb3", "jobs.py", twoRouteCodes), parsers),
    undefined,
  );

  const singleSetting = [
    "const { API_KEY } = process.env;",
    "if (!API_KEY) {",
    '  return { status: "error" };',
    "}",
    "try { await fetch(url); }",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("amb4", "send.ts", singleSetting), parsers),
    undefined,
  );

  // Python comprehension inside a TypeScript file should not match
  assert.equal(
    buildFillCodeExercise(
      ev("amb5", "items.ts", '    return [x for x in XS if x["active"]]'),
      parsers,
    ),
    undefined,
  );
});

test("handles empty and unsupported excerpts gracefully", () => {
  assert.equal(buildFillCodeExercise(ev("u1", "x.ts", ""), parsers), undefined);
  assert.equal(
    buildFillCodeExercise(ev("u2", "x.ts", "   \n\t  "), parsers),
    undefined,
  );
  assert.equal(
    buildFillCodeExercise(
      ev("u3", "x.ts", "const res = await fetch(url);"),
      parsers,
    ),
    undefined,
  );
  assert.equal(
    buildFillCodeExercise(
      ev("u4", "x.py", "    return average(values)"),
      parsers,
    ),
    undefined,
  );
});

test("selectFillCodeExercise respects focusPath, focusLine, concept filter, and key uniqueness", () => {
  const items = [
    ev("first", "a.py", "    return sum(xs)", 10, 12),
    ev("second", "b.py", '    return [x for x in XS if x["active"]]', 40, 45),
  ];
  assert.equal(
    selectFillCodeExercise(items, parsers, "b.py")?.evidenceId,
    "second",
  );
  assert.equal(
    selectFillCodeExercise(
      [ev("only", "b.py", "const x = 1;")],
      parsers,
      "b.py",
    ),
    undefined,
  );
  assert.equal(
    selectFillCodeExercise(
      [
        ev("top", "b.py", "    return sum(xs)", 10, 15),
        ev(
          "bottom",
          "b.py",
          '    return [x for x in XS if x["active"]]',
          40,
          45,
        ),
      ],
      parsers,
      "b.py",
      { focusLine: 42 },
    )?.evidenceId,
    "bottom",
  );
  assert.equal(
    selectFillCodeExercise([items[0]], parsers, undefined, {
      conceptId: "comprehensions",
    }),
    undefined,
  );
  assert.equal(
    selectFillCodeExercise(items, parsers, undefined, {
      conceptId: "comprehensions",
    })?.variant,
    "collection-filter",
  );

  const exA = buildFillCodeExercise(
    ev("k1", "x.ts", "  return a.trim().toLowerCase();", 5),
    parsers,
  );
  const exB = buildFillCodeExercise(
    ev("k1", "x.py", "    return sum(xs)", 5),
    parsers,
  );
  assert.notEqual(fillCodeExerciseKey(exA), fillCodeExerciseKey(exB));
});

test("normalizeFillAnswer and empty evaluations behave deterministically", () => {
  assert.equal(normalizeFillAnswer("  a   b  ", "exact"), "a b");
  assert.equal(
    normalizeFillAnswer(" .toLowerCase() ", "method-name"),
    "toLowerCase",
  );
  assert.equal(normalizeFillAnswer(" 404 ", "status-code"), "404");
  assert.equal(normalizeFillAnswer(" 'running' ", "string-literal"), "running");
  assert.equal(normalizeFillAnswer(' "running" ', "string-literal"), "running");
  assert.equal(
    normalizeFillAnswer(" \"running' ", "string-literal"),
    "\"running'",
  );

  const choiceEx = buildFillCodeExercise(
    ev("e1", "stats.py", "    return sum(xs)", 1),
    parsers,
  );
  const missingChoice = evaluateFillCodeChoice(choiceEx, "nonexistent");
  assert.equal(missingChoice.correct, false);
  assert.equal(missingChoice.empty, true);
});

test("component and stylesheet meet accessibility and safety contracts", () => {
  const tsx = readFileSync(join(appDir, "lesson-fill-code.tsx"), "utf8");
  const css = readFileSync(join(appDir, "lesson-fill-code.css"), "utf8");

  assert.match(tsx, /aria-labelledby=\{headingId\}/);
  assert.match(tsx, /aria-expanded=\{showHint\}/);
  assert.match(tsx, /aria-controls=\{hintId\}/);
  assert.match(tsx, /role="status"/);
  assert.match(tsx, /aria-live="polite"/);
  assert.match(tsx, /aria-atomic="true"/);
  assert.match(tsx, /aria-invalid=/);
  assert.match(tsx, /htmlFor=\{inputId\}/);
  assert.match(tsx, /<fieldset/);
  assert.match(tsx, /<legend>/);
  assert.match(tsx, /role="note"/);
  assert.match(tsx, /autoComplete="off"/);
  assert.match(tsx, /spellCheck=\{false\}/);
  assert.doesNotMatch(tsx, /dangerouslySetInnerHTML/);
  assert.doesNotMatch(tsx, /\beval\s*\(/);
  assert.doesNotMatch(tsx, /new Function/);

  const logic = readFileSync(join(appDir, "lesson-fill-code-logic.ts"), "utf8");
  assert.doesNotMatch(logic, /\beval\s*\(/);
  assert.doesNotMatch(logic, /new Function/);

  assert.match(css, /:focus-visible/);
  assert.match(css, /min-block-size:\s*44px/);
});

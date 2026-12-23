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
  inferLanguage,
  maskNonCodeLines,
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

test("collection-filter builds answerable positive and negated choice exercises without leaking syntax", () => {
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
  assert.match(positive.prompt, /truthy/);
  assert.equal(evaluateFillCodeChoice(positive, "correct").correct, true);
  assert.equal(evaluateFillCodeChoice(positive, "opposite").correct, false);
  assert.equal(evaluateFillCodeChoice(positive, "container").correct, false);

  const negated = buildFillCodeExercise(
    ev("f2", "items.py", "    return [x for x in XS if not x['disabled']]", 30),
    parsers,
  );
  assert.equal(negated?.variant, "collection-filter");
  assert.equal(negated?.expectedValue, "not x['disabled']");
  assert.match(negated.prompt, /falsy/);
  assert.doesNotMatch(negated.hint, /"not"/);
  assert.equal(evaluateFillCodeChoice(negated, "correct").correct, true);
  assert.equal(evaluateFillCodeChoice(negated, "opposite").correct, false);
  assert.match(
    evaluateFillCodeChoice(negated, "correct").filledLine,
    /if not x\['disabled'\]\]/,
  );
});

test("settings-gate hides sibling || for 2 and 3+ settings and preserves delivery boundary", () => {
  const twoVar = [
    "const { API_KEY, API_URL } = process.env;",
    "if (!API_KEY || !API_URL) {",
    '  return { status: "error" };',
    "}",
    "try {",
    "  await fetch(API_URL);",
    "}",
  ].join("\n");
  const ex2 = buildFillCodeExercise(
    ev("s1", "send.ts", twoVar, 40, 46),
    parsers,
  );
  assert.equal(ex2?.variant, "settings-gate");
  assert.equal(ex2?.startLine, 41);
  assert.equal(ex2?.beforeBlank.includes("||"), false);
  assert.equal(ex2?.afterBlank.includes("||"), false);
  assert.equal(evaluateFillCodeChoice(ex2, "or").correct, true);
  assert.equal(evaluateFillCodeChoice(ex2, "and").correct, false);
  assert.equal(evaluateFillCodeChoice(ex2, "eq").correct, false);
  assert.match(ex2.boundaryNote, /does not confirm external delivery/i);

  const threeVar = [
    "const { API_KEY, API_URL, API_SECRET } = process.env;",
    "if (!API_KEY || !API_URL || !API_SECRET) {",
    '  return { status: "error", message: "Missing config" };',
    "}",
    "try {",
    "  await fetch(API_URL);",
    "}",
  ].join("\n");
  const ex3 = buildFillCodeExercise(
    ev("s2", "send.ts", threeVar, 10, 16),
    parsers,
  );
  assert.equal(ex3?.variant, "settings-gate");
  assert.equal(ex3?.beforeBlank.includes("||"), false);
  assert.equal(ex3?.afterBlank.includes("||"), false);
  assert.equal(ex3?.expectedValue, "!API_KEY || !API_URL || !API_SECRET");
  assert.equal(evaluateFillCodeChoice(ex3, "or").correct, true);
  assert.equal(evaluateFillCodeChoice(ex3, "and").correct, false);
  assert.equal(evaluateFillCodeChoice(ex3, "present").correct, false);
});

test("string-normalization accepts normalized method names and rejects wrong case", () => {
  const exercise = buildFillCodeExercise(
    ev("n1", "label.ts", "  return label.trim().toLowerCase();\r\n", 12),
    parsers,
  );
  assert.equal(exercise?.variant, "string-normalization");
  assert.equal(exercise?.inputMode, "text");
  assert.equal(exercise?.normalizeMode, "method-name");
  assert.match(exercise.prompt, /exact casing/i);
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

test("job-202, claim-work (choice), and number-total preserve evidence boundaries without leaking", () => {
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
  assert.doesNotMatch(job.hint, /202/);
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
  assert.equal(claim?.inputMode, "choice");
  assert.equal(claim?.startLine, 81);
  assert.equal(evaluateFillCodeChoice(claim, "running").correct, true);
  assert.equal(evaluateFillCodeChoice(claim, "pending").correct, false);
  assert.equal(evaluateFillCodeChoice(claim, "completed").correct, false);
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

test("lexer handles JS multiline template strings, interpolations, and mid-line block comments", () => {
  const multilineTemplate = [
    "const tpl = `",
    '  if (typeof x !== "string") return res.sendStatus(400);',
    "`;",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("tpl1", "a.ts", multilineTemplate), parsers),
    undefined,
  );

  const nestedTemplate = [
    "const tpl = `hello $" + "{name}`;",
    'if (typeof x !== "string") return res.sendStatus(400);',
  ].join("\n");
  assert.equal(maskNonCodeLines(nestedTemplate, "typescript").ambiguous, true);
  assert.equal(
    buildFillCodeExercise(ev("tpl2", "a.ts", nestedTemplate), parsers),
    undefined,
  );

  const midLineBlock =
    'if (typeof x !== "string") /* comment */ return res.sendStatus(400);';
  assert.equal(
    buildFillCodeExercise(ev("blk1", "a.ts", midLineBlock), parsers),
    undefined,
  );

  // Unterminated block comment must be marked ambiguous and rejected.
  const unterminatedBlock = [
    "/* start comment",
    'if (typeof x !== "string") return res.sendStatus(400);',
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("blk2", "a.ts", unterminatedBlock), parsers),
    undefined,
  );

  // "//" inside a string literal must not corrupt comment state.
  const slashInString = [
    'const url = "https://example.com";',
    "return label.trim().toLowerCase();",
  ].join("\n");
  const ok = buildFillCodeExercise(
    ev("str1", "a.ts", slashInString, 10, 11),
    parsers,
  );
  assert.equal(ok?.variant, "string-normalization");
  assert.equal(ok?.startLine, 11);
});

test("lexer handles Python comments/strings with triple quotes without corrupting state", () => {
  // A triple quote inside a # comment must NOT open a multiline string.
  const commentWithTriple = [
    '# docstring example """',
    "def total(values):",
    "    return sum(values)",
  ].join("\n");
  const ok = buildFillCodeExercise(
    ev("py1", "stats.py", commentWithTriple, 1, 3),
    parsers,
  );
  assert.equal(ok?.variant, "number-total");
  assert.equal(ok?.startLine, 3);

  // A triple quote inside a single-line string must NOT corrupt state.
  const stringWithTriple = [
    'marker = """',
    "# nope",
    '"""',
    '    return [x for x in XS if x["active"]]',
  ].join("\n");
  const afterDoc = buildFillCodeExercise(
    ev("py2", "items.py", stringWithTriple, 10, 13),
    parsers,
  );
  assert.equal(afterDoc?.variant, "collection-filter");
  assert.equal(afterDoc?.startLine, 13);

  // Single-line quoted triple quotes do not corrupt state.
  const quotedTriple = ['delim = \'"""\'', "    return sum(values)"].join("\n");
  const afterQuoted = buildFillCodeExercise(
    ev("py3", "stats.py", quotedTriple, 5, 6),
    parsers,
  );
  assert.equal(afterQuoted?.variant, "number-total");
  assert.equal(afterQuoted?.startLine, 6);

  // Unterminated triple-quoted string is rejected conservatively.
  const unterminatedPy = ['doc = """', "    return sum(values)"].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("py4", "stats.py", unterminatedPy), parsers),
    undefined,
  );
});

test("inferLanguage rejects unsupported extensions and gates language-specific variants", () => {
  assert.equal(inferLanguage("notes.md"), undefined);
  assert.equal(inferLanguage("data.json"), undefined);
  assert.equal(inferLanguage("main.go"), undefined);
  assert.equal(inferLanguage("Makefile"), undefined);
  assert.equal(inferLanguage("script.py"), "python");
  assert.equal(inferLanguage("handler.ts"), "typescript");
  assert.equal(inferLanguage("handler.mjs"), "javascript");

  assert.equal(
    buildFillCodeExercise(
      ev("u1", "notes.md", "    return sum(values)"),
      parsers,
    ),
    undefined,
  );
  assert.equal(
    buildFillCodeExercise(
      ev("u2", "items.ts", '    return [x for x in XS if x["active"]]'),
      parsers,
    ),
    undefined,
  );
  assert.equal(
    buildFillCodeExercise(
      ev("u3", "label.py", "  return label.trim().toLowerCase();"),
      parsers,
    ),
    undefined,
  );
});

test("job-202, claim-work, and not-found-404 enforce same scope and ordering", () => {
  // job-202: unrelated function between decorator and return must reject.
  const splitJob = [
    '@router.post("/run", status_code=202)',
    "def first():",
    "    return None",
    "def second():",
    "    return Handle(job_id=job.id)",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("j_bad1", "jobs.py", splitJob), parsers),
    undefined,
  );

  // job-202: statement between decorator and def must reject.
  const detachedDecorator = [
    '@router.post("/run", status_code=202)',
    "x = 1",
    "def run():",
    "    return Handle(job_id=job.id)",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("j_bad2", "jobs.py", detachedDecorator), parsers),
    undefined,
  );

  // claim-work: different variables must reject.
  const diffVars = [
    "job = query.with_for_update().first()",
    'other.status = "running"',
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("c_bad1", "worker.py", diffVars), parsers),
    undefined,
  );

  // claim-work: status assignment BEFORE lock must reject.
  const reversedOrder = [
    'job.status = "running"',
    "job = query.with_for_update().first()",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("c_bad2", "worker.py", reversedOrder), parsers),
    undefined,
  );

  // claim-work: def boundary between lock and status must reject.
  const acrossDef = [
    "def a():",
    "    job = query.with_for_update().first()",
    "def b():",
    '    job.status = "running"',
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("c_bad3", "worker.py", acrossDef), parsers),
    undefined,
  );

  // not-found-404: follow-up return in another function must reject.
  const crossFuncNotFound = [
    "function a(item, res) {",
    "  if (!item) return res.status(404).json({});",
    "}",
    "function b(res) {",
    "  return res.json({});",
    "}",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("nf_bad1", "api.ts", crossFuncNotFound), parsers),
    undefined,
  );

  // not-found-404: follow-up return uses a different response variable.
  const diffResNotFound = [
    "if (!item) return res.status(404).json({});",
    "return other.json(item);",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("nf_bad2", "api.ts", diffResNotFound), parsers),
    undefined,
  );

  // not-found-404: return before guard must reject.
  const reversedNotFound = [
    "return res.json(item);",
    "if (!item) return res.status(404).json({});",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("nf_bad3", "api.ts", reversedNotFound), parsers),
    undefined,
  );
});

test("rejects single-line string decoys, dedented claim status, non-string RHS status, and nested def returns", () => {
  // Single-line string decoy for with_for_update().
  const lockInString = [
    'job = "call query.with_for_update() first"',
    'job.status = "running"',
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("sd1", "worker.py", lockInString), parsers),
    undefined,
  );

  // Route decorator path string containing status_code=202.
  const statusInPath = [
    "@router.post('/status_code=202')",
    "def run():",
    "    return Handle(job_id=job.id)",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("sd2", "jobs.py", statusInPath), parsers),
    undefined,
  );

  // String literal containing return Handle(job_id=1).
  const returnInString = [
    '@router.post("/run", status_code=202)',
    "def run():",
    '    return "return Handle(job_id=1)"',
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("sd3", "jobs.py", returnInString), parsers),
    undefined,
  );

  // String literal containing await fetch(url).
  const fetchInString = [
    "const { API_KEY, API_URL } = process.env;",
    "if (!API_KEY || !API_URL) {",
    '  return { status: "error" };',
    "}",
    "try {",
    '  const note = "await fetch(url)";',
    "}",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("sd4", "send.ts", fetchInString), parsers),
    undefined,
  );

  // claim-work: status line immediately dedented from lock.
  const dedentedStatus = [
    "if True:",
    "    job = query.with_for_update().first()",
    'job.status = "running"',
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("cw_d", "worker.py", dedentedStatus), parsers),
    undefined,
  );

  // claim-work: additional non-string RHS status assignment.
  const nonStringStatus = [
    "job = query.with_for_update().first()",
    'job.status = "running"',
    "job.status = next_status",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("cw_ns", "worker.py", nonStringStatus), parsers),
    undefined,
  );

  // job-202: return Handle(job_id=...) inside a nested def must NOT be attributed to outer route.
  const nestedDefReturn = [
    '@router.post("/run", status_code=202)',
    "def run():",
    "    def inner():",
    "        return Handle(job_id=job.id)",
    "    return inner",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("j_nest", "jobs.py", nestedDefReturn), parsers),
    undefined,
  );
});

test("selectFillCodeExercise infers end_line from content when omitted", () => {
  const withoutEndLine = [
    {
      id: "first",
      path: "a.py",
      start_line: 10,
      // 4 lines -> inferred end_line is 13, so focusLine 13 is inside this excerpt
      content: [
        "def total(xs):",
        "    # line 11",
        "    # line 12",
        "    return sum(xs)",
      ].join("\n"),
    },
    {
      id: "second",
      path: "a.py",
      start_line: 14,
      end_line: 14,
      content: '    return [x for x in XS if x["active"]]',
    },
  ];
  assert.equal(
    selectFillCodeExercise(withoutEndLine, parsers, "a.py", { focusLine: 13 })
      ?.evidenceId,
    "first",
  );
});

test("multi-pattern same evidence respects focusLine and declines when ambiguous", () => {
  const mixed = [
    "function normalize(label: string) {",
    "  return label.trim().toLowerCase();",
    "}",
    "function check(name: unknown, res: any) {",
    '  if (typeof name !== "string") return res.sendStatus(400);',
    "}",
  ].join("\n");
  const item = ev("mp1", "util.ts", mixed, 10, 15);

  // No focusLine -> declines conservatively.
  assert.equal(buildFillCodeExercise(item, parsers), undefined);

  // Focus on line 11 -> picks string-normalization.
  assert.equal(
    buildFillCodeExercise(item, parsers, { focusLine: 11 })?.variant,
    "string-normalization",
  );

  // Focus on line 14 -> picks type-guard-400.
  assert.equal(
    buildFillCodeExercise(item, parsers, { focusLine: 14 })?.variant,
    "type-guard-400",
  );

  // Equidistant between line 11 and line 14 -> 12.5 isn't an integer; test exact tie on lines 10 & 12:
  const tieItem = ev(
    "mp2",
    "util.ts",
    [
      "return label.trim().toLowerCase();",
      "const mid = 1;",
      'if (typeof name !== "string") return res.sendStatus(400);',
    ].join("\n"),
    10,
    12,
  );
  assert.equal(
    buildFillCodeExercise(tieItem, parsers, { focusLine: 11 }),
    undefined,
  );
});

test("rejects adversarial comment, docstring, string-literal, and inline-comment decoys", () => {
  assert.equal(
    buildFillCodeExercise(
      ev("a1", "a.py", '# return [x for x in items if x["ok"]]'),
      parsers,
    ),
    undefined,
  );
  assert.equal(
    buildFillCodeExercise(
      ev(
        "a2",
        "a.py",
        '"""\n    return [x for x in items if x["ok"]]\n    return sum(values)\n"""',
      ),
      parsers,
    ),
    undefined,
  );
  assert.equal(
    buildFillCodeExercise(
      ev("a3", "a.ts", "// return label.trim().toLowerCase();"),
      parsers,
    ),
    undefined,
  );
  assert.equal(
    buildFillCodeExercise(
      ev(
        "a5",
        "a.ts",
        "const example = 'if (typeof x !== \"string\") return res.sendStatus(400);';",
      ),
      parsers,
    ),
    undefined,
  );
  assert.equal(
    buildFillCodeExercise(
      ev(
        "a6",
        "a.ts",
        'if (typeof x !== "string") return res.sendStatus(400); // actually 401',
      ),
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

test("component resets state on exercise change and meets accessibility and safety contracts", () => {
  const tsx = readFileSync(join(appDir, "lesson-fill-code.tsx"), "utf8");
  const css = readFileSync(join(appDir, "lesson-fill-code.css"), "utf8");
  const logic = readFileSync(join(appDir, "lesson-fill-code-logic.ts"), "utf8");

  assert.match(tsx, /trackedKey !== currentKey/);
  assert.match(tsx, /setSelectedOptionId\(undefined\)/);
  assert.match(tsx, /setTextValue\(""\)/);
  assert.match(tsx, /setSubmittedEval\(undefined\)/);
  assert.match(tsx, /setShowHint\(false\)/);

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
  assert.doesNotMatch(logic, /\beval\s*\(/);
  assert.doesNotMatch(logic, /new Function/);

  assert.match(css, /:focus-visible/);
  assert.match(css, /min-block-size:\s*44px/);
});

test("job-202 rejects summary string leaking status_code=202 or 202 and blanks real status_code otherwise", () => {
  // Trailing summary string containing status_code=202 used to cause greedy regex
  // to blank inside the summary string and leak the real status_code=202.
  const trailingSummaryLeak = [
    '@router.post("/run", status_code=202, summary="status_code=202")',
    "def run():",
    "    return Handle(job_id=job.id)",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(
      ev("j_leak1", "jobs.py", trailingSummaryLeak),
      parsers,
    ),
    undefined,
  );

  // Leading summary string containing status_code=202 also leaks answer.
  const leadingSummaryLeak = [
    '@router.post("/run", summary="returns status_code=202", status_code=202)',
    "def run():",
    "    return Handle(job_id=job.id)",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(
      ev("j_leak2", "jobs.py", leadingSummaryLeak),
      parsers,
    ),
    undefined,
  );

  // Summary string mentioning 202 directly also leaks the expected answer.
  const numericSummaryLeak = [
    '@router.post("/run", status_code=202, summary="returns 202 accepted")',
    "def run():",
    "    return Handle(job_id=job.id)",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(
      ev("j_leak3", "jobs.py", numericSummaryLeak),
      parsers,
    ),
    undefined,
  );

  // Non-leaking summary string still works and blanks the real status_code= argument.
  const safeSummary = [
    '@router.post("/run", status_code=202, summary="Queue async job")',
    "def run():",
    "    return Handle(job_id=job.id)",
  ].join("\n");
  const ok = buildFillCodeExercise(
    ev("j_ok", "jobs.py", safeSummary, 10, 12),
    parsers,
  );
  assert.equal(ok?.variant, "job-202");
  assert.equal(ok?.beforeBlank, '@router.post("/run", status_code=');
  assert.equal(ok?.afterBlank, ', summary="Queue async job")');
  assert.equal(ok?.expectedValue, "202");
});

test("settings-gate rejects fetch in unrelated, nested, or catch blocks while keeping valid try fetch", () => {
  // Fetch in a separate unrelated function after the try block.
  const unrelatedFuncFetch = [
    "function checkConfig() {",
    "  const { API_KEY, API_URL } = process.env;",
    "  if (!API_KEY || !API_URL) {",
    '    return { status: "error" };',
    "  }",
    "  try {",
    "    doLocalWork();",
    "  } catch (e) {}",
    "}",
    "async function unrelated() {",
    "  await fetch('https://example.com');",
    "}",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(
      ev("sg_bad1", "send.ts", unrelatedFuncFetch),
      parsers,
    ),
    undefined,
  );

  // Fetch inside a catch block instead of the try block.
  const catchBlockFetch = [
    "const { API_KEY, API_URL } = process.env;",
    "if (!API_KEY || !API_URL) {",
    '  return { status: "error" };',
    "}",
    "try {",
    "  doLocalWork();",
    "} catch (e) {",
    "  await fetch(API_URL);",
    "}",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("sg_bad2", "send.ts", catchBlockFetch), parsers),
    undefined,
  );

  // Fetch inside a nested arrow function inside try block.
  const nestedArrowFetch = [
    "const { API_KEY, API_URL } = process.env;",
    "if (!API_KEY || !API_URL) {",
    '  return { status: "error" };',
    "}",
    "try {",
    "  const helper = async () => {",
    "    await fetch(API_URL);",
    "  };",
    "  return helper;",
    "}",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("sg_bad3", "send.ts", nestedArrowFetch), parsers),
    undefined,
  );

  // Inline single-line arrow function inside try block.
  const inlineArrowFetch = [
    "const { API_KEY, API_URL } = process.env;",
    "if (!API_KEY || !API_URL) {",
    '  return { status: "error" };',
    "}",
    "try {",
    "  const helper = async () => await fetch(API_URL);",
    "  return helper;",
    "}",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("sg_bad4", "send.ts", inlineArrowFetch), parsers),
    undefined,
  );

  // Valid try block with an intervening const declaration and nested if (not a function boundary).
  const validWithConst = [
    "const { API_KEY, API_URL } = process.env;",
    "if (!API_KEY || !API_URL) {",
    '  return { status: "error" };',
    "}",
    "const headers = { Authorization: API_KEY };",
    "try {",
    "  if (headers) {",
    "    await fetch(API_URL);",
    "  }",
    "}",
  ].join("\n");
  const ok = buildFillCodeExercise(
    ev("sg_ok", "send.ts", validWithConst, 20, 29),
    parsers,
  );
  assert.equal(ok?.variant, "settings-gate");
  assert.equal(ok?.startLine, 21);
});

test("Python f-strings with nested same-quote or nested quotes are marked ambiguous while simple f-strings work", () => {
  // PEP 701 nested same-quote double-quoted f-string leaking fake code.
  const nestedDouble = ['msg = f"hello {d["return sum(values)"]} world"'].join(
    "\n",
  );
  assert.equal(maskNonCodeLines(nestedDouble, "python").ambiguous, true);
  assert.equal(
    buildFillCodeExercise(ev("fs1", "a.py", nestedDouble), parsers),
    undefined,
  );

  // PEP 701 nested same-quote single-quoted f-string leaking fake code.
  const nestedSingle = [
    "msg = f'prefix {items['return [x for x in XS if x[\"ok\"]]']} suffix'",
  ].join("\n");
  assert.equal(maskNonCodeLines(nestedSingle, "python").ambiguous, true);
  assert.equal(
    buildFillCodeExercise(ev("fs2", "a.py", nestedSingle), parsers),
    undefined,
  );

  // Triple-quoted f-string with nested quotes.
  const nestedTriple = [
    'msg = f"""hello {d["status_code=202"]}"""',
    "def run():",
    "    return Handle(job_id=job.id)",
  ].join("\n");
  assert.equal(maskNonCodeLines(nestedTriple, "python").ambiguous, true);
  assert.equal(
    buildFillCodeExercise(ev("fs3", "jobs.py", nestedTriple), parsers),
    undefined,
  );

  // Unclosed brace inside f-string is ambiguous.
  const unclosedBrace = 'msg = f"hello {name"\n    return sum(values)';
  assert.equal(maskNonCodeLines(unclosedBrace, "python").ambiguous, true);
  assert.equal(
    buildFillCodeExercise(ev("fs4", "stats.py", unclosedBrace), parsers),
    undefined,
  );

  // Simple non-nested f-string (like a logger call) remains safe and does not break valid exercises.
  const simpleFString = [
    '@router.post("/run", status_code=202)',
    "def run():",
    '    logger.info(f"starting {job.id}")',
    "    return Handle(job_id=job.id)",
  ].join("\n");
  assert.equal(maskNonCodeLines(simpleFString, "python").ambiguous, false);
  const ok = buildFillCodeExercise(
    ev("fs5", "jobs.py", simpleFString, 1, 4),
    parsers,
  );
  assert.equal(ok?.variant, "job-202");
});

test("focusLine never falls back to unrelated evidence items or unrelated statements in content", () => {
  // Unrelated evidence item must NOT be returned when focusLine hits an item with no pattern.
  const items = [
    ev("other", "b.py", "    return sum(xs)", 10, 15),
    ev("target", "b.py", "const x = 1;\nconst y = 2;", 40, 41),
  ];
  assert.equal(
    selectFillCodeExercise(items, parsers, "b.py", { focusLine: 40 }),
    undefined,
  );

  // Single evidence item with focusLine outside its line range must return undefined.
  assert.equal(
    buildFillCodeExercise(
      ev("s1", "a.ts", "  return label.trim().toLowerCase();", 10, 10),
      parsers,
      { focusLine: 50 },
    ),
    undefined,
  );

  // Single evidence item with multi-line content where focusLine points at an unrelated statement.
  const multiLineSingle = [
    "function normalize(label: string) {",
    "  return label.trim().toLowerCase();",
    "}",
    "function unrelated() {",
    "  const count = 1;",
    "  return count;",
    "}",
  ].join("\n");
  const singleEv = ev("ml1", "util.ts", multiLineSingle, 10, 16);
  assert.equal(
    buildFillCodeExercise(singleEv, parsers, { focusLine: 11 })?.variant,
    "string-normalization",
  );
  assert.equal(
    buildFillCodeExercise(singleEv, parsers, { focusLine: 15 }),
    undefined,
  );

  // Multi-line exercise span (job-202) accepts focusLine on its decorator, def, or return line.
  const jobEv = ev(
    "jspan",
    "jobs.py",
    '@router.post("/run", status_code=202)\ndef run():\n    return Handle(job_id=job.id)\n\ndef unrelated():\n    return 1',
    10,
    15,
  );
  assert.equal(
    buildFillCodeExercise(jobEv, parsers, { focusLine: 10 })?.variant,
    "job-202",
  );
  assert.equal(
    buildFillCodeExercise(jobEv, parsers, { focusLine: 11 })?.variant,
    "job-202",
  );
  assert.equal(
    buildFillCodeExercise(jobEv, parsers, { focusLine: 12 })?.variant,
    "job-202",
  );
  assert.equal(
    buildFillCodeExercise(jobEv, parsers, { focusLine: 15 }),
    undefined,
  );
});

test("claim-work rejects reassignment, tuple unpacking, for/with/del rebinding of locked variable", () => {
  const cases = [
    // Direct reassignment
    'job = query.with_for_update().first()\njob = other_job\njob.status = "running"',
    // Conditional reassignment
    'job = query.with_for_update().first()\nif fallback:\n    job = other_job\njob.status = "running"',
    // Tuple unpacking reassignment
    'job = query.with_for_update().first()\na, job = get_pair()\njob.status = "running"',
    // Annotated reassignment
    'job = query.with_for_update().first()\njob: Job = other_job\njob.status = "running"',
    // Chained reassignment
    'job = query.with_for_update().first()\nother = job = get_next()\njob.status = "running"',
    // for loop rebinding
    'job = query.with_for_update().first()\nfor job in jobs:\n    pass\njob.status = "running"',
    // with ... as rebinding
    'job = query.with_for_update().first()\nwith get_job() as job:\n    pass\njob.status = "running"',
    // del locked variable
    'job = query.with_for_update().first()\ndel job\njob.status = "running"',
    // walrus rebinding
    'job = query.with_for_update().first()\nif (job := other_job):\n    pass\njob.status = "running"',
  ];
  for (let i = 0; i < cases.length; i++) {
    assert.equal(
      buildFillCodeExercise(
        ev(`cw_rebind_${i}`, "worker.py", cases[i]),
        parsers,
      ),
      undefined,
      `Expected case ${i} to be rejected:\n${cases[i]}`,
    );
  }

  // Non-rebinding operations (keyword arg, comparison, unrelated var, attribute write) stay allowed.
  const validClaim = [
    "job = query.with_for_update().first()",
    "if job == None:",
    "    return None",
    "logger.info(job=job)",
    "job.attempts += 1",
    'job.status = "running"',
  ].join("\n");
  const ok = buildFillCodeExercise(
    ev("cw_ok", "worker.py", validClaim, 30, 35),
    parsers,
  );
  assert.equal(ok?.variant, "claim-work");
  assert.equal(ok?.startLine, 35);
});

test("JS/TS lexer rejects ambiguous regex literals and JSX tags while allowing division", () => {
  const regexQuote = [
    "const re = /'/;",
    "return label.trim().toLowerCase();",
  ].join("\n");
  assert.equal(maskNonCodeLines(regexQuote, "typescript").ambiguous, true);
  assert.equal(
    buildFillCodeExercise(ev("rx1", "a.ts", regexQuote), parsers),
    undefined,
  );

  const regexReturn = [
    "const re = /foo/g;",
    'if (typeof name !== "string") return res.sendStatus(400);',
  ].join("\n");
  assert.equal(maskNonCodeLines(regexReturn, "typescript").ambiguous, true);
  assert.equal(
    buildFillCodeExercise(ev("rx2", "a.ts", regexReturn), parsers),
    undefined,
  );

  const jsxClosing = [
    "const el = <div>It's fine</div>;",
    "return label.trim().toLowerCase();",
  ].join("\n");
  assert.equal(maskNonCodeLines(jsxClosing, "typescript").ambiguous, true);
  assert.equal(
    buildFillCodeExercise(ev("jsx1", "a.tsx", jsxClosing), parsers),
    undefined,
  );

  const jsxSelfClosing = [
    'const el = <Input name="x" />;',
    "return label.trim().toLowerCase();",
  ].join("\n");
  assert.equal(maskNonCodeLines(jsxSelfClosing, "javascript").ambiguous, true);
  assert.equal(
    buildFillCodeExercise(ev("jsx2", "a.jsx", jsxSelfClosing), parsers),
    undefined,
  );

  // Regular division operator is NOT flagged as a regex literal.
  const division = [
    "const ratio = total / count;",
    "return label.trim().toLowerCase();",
  ].join("\n");
  assert.equal(maskNonCodeLines(division, "typescript").ambiguous, false);
  const ok = buildFillCodeExercise(
    ev("div1", "a.ts", division, 10, 11),
    parsers,
  );
  assert.equal(ok?.variant, "string-normalization");
  assert.equal(ok?.startLine, 11);
});

test("re-review regressions: f-string backslash brace, claim-work multiline/match/import, if job: count = 1, implicit arrow, if-regex, unclosed JSX, HTTP202", () => {
  // 1. Python f-string backslash before `{` must NOT swallow `{` and expose nested quoted code.
  const fstringBackslashBrace = 'msg = f"\\{d["return sum(values)"]}"';
  assert.equal(
    maskNonCodeLines(fstringBackslashBrace, "python").ambiguous,
    true,
  );
  assert.equal(
    buildFillCodeExercise(ev("rr_fs1", "a.py", fstringBackslashBrace), parsers),
    undefined,
  );
  const fstringTripleBackslash =
    'msg = f"""\\{d["status_code=202"]}"""\ndef run():\n    return Handle(job_id=job.id)';
  assert.equal(
    maskNonCodeLines(fstringTripleBackslash, "python").ambiguous,
    true,
  );
  assert.equal(
    buildFillCodeExercise(
      ev("rr_fs2", "jobs.py", fstringTripleBackslash),
      parsers,
    ),
    undefined,
  );

  // 2. claim-work rejects multiline unpacking, match/case bindings, and import rebinding.
  const rebindCases = [
    // Multiline tuple unpacking
    'job = query.with_for_update().first()\n(\n    a,\n    job,\n) = get_pair()\njob.status = "running"',
    // Backslash continuation unpacking
    'job = query.with_for_update().first()\na, \\\n    job = get_pair()\njob.status = "running"',
    // match / case simple binding
    'job = query.with_for_update().first()\nmatch state:\n    case job:\n        pass\njob.status = "running"',
    // match / case class pattern binding
    'job = query.with_for_update().first()\nmatch state:\n    case Wrapper(item=job):\n        pass\njob.status = "running"',
    // import / from import rebinding
    'job = query.with_for_update().first()\nimport job\njob.status = "running"',
    'job = query.with_for_update().first()\nfrom models import other as job\njob.status = "running"',
  ];
  for (let i = 0; i < rebindCases.length; i++) {
    assert.equal(
      buildFillCodeExercise(
        ev(`rr_cw_bad_${i}`, "worker.py", rebindCases[i]),
        parsers,
      ),
      undefined,
      `Expected claim-work case ${i} to be rejected:\n${rebindCases[i]}`,
    );
  }

  // And must NOT falsely reject `if job: count = 1`.
  const validIfJobCount = [
    "job = query.with_for_update().first()",
    "if job: count = 1",
    'job.status = "running"',
  ].join("\n");
  const okClaim = buildFillCodeExercise(
    ev("rr_cw_ok", "worker.py", validIfJobCount, 50, 52),
    parsers,
  );
  assert.equal(okClaim?.variant, "claim-work");
  assert.equal(okClaim?.startLine, 52);

  // 3. settings-gate rejects multiline implicit arrow inside try block.
  const multilineImplicitArrow = [
    "const { API_KEY, API_URL } = process.env;",
    "if (!API_KEY || !API_URL) {",
    '  return { status: "error" };',
    "}",
    "try {",
    "  const run = async () =>",
    "    await fetch(API_URL);",
    "  return run;",
    "}",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(
      ev("rr_sg1", "send.ts", multilineImplicitArrow),
      parsers,
    ),
    undefined,
  );

  // 4. JS regex literal after if-condition `)` is marked ambiguous.
  const ifRegex = [
    "if (cond) /foo/.test(x);",
    "return label.trim().toLowerCase();",
  ].join("\n");
  assert.equal(maskNonCodeLines(ifRegex, "typescript").ambiguous, true);
  assert.equal(
    buildFillCodeExercise(ev("rr_rx1", "a.ts", ifRegex), parsers),
    undefined,
  );

  // 5. Unclosed JSX open tag with paired apostrophes is marked ambiguous.
  const unclosedJsx = [
    "const el = <div title=\"a\">It's fine and don't worry",
    "return label.trim().toLowerCase();",
  ].join("\n");
  assert.equal(maskNonCodeLines(unclosedJsx, "typescript").ambiguous, true);
  assert.equal(
    buildFillCodeExercise(ev("rr_jsx1", "a.tsx", unclosedJsx), parsers),
    undefined,
  );

  // 6. job-202 summary `HTTP202` leaks answer and must be rejected.
  const http202Summary = [
    '@router.post("/run", status_code=202, summary="HTTP202")',
    "def run():",
    "    return Handle(job_id=job.id)",
  ].join("\n");
  assert.equal(
    buildFillCodeExercise(ev("rr_j1", "jobs.py", http202Summary), parsers),
    undefined,
  );
});

import assert from "node:assert/strict";
import { test } from "node:test";
import {
  buildExecutionExercise,
  executionExerciseKey,
  resolveCollectionFilter,
  resolveSettingsGate,
  selectExecutionExercise,
} from "../app/lesson-execution-logic.ts";
import {
  collectionFilter,
  filterBehavior,
  settingsGate,
  teachingObservation,
  teachingObservations,
} from "../app/source-behavior.ts";

const parsers = {
  collectionFilter,
  filterBehavior,
  settingsGate,
  teachingObservation,
  teachingObservations,
};

function ev(id, path, content, start_line = 10) {
  return { id, path, start_line, content };
}

test("exercise citations point to the matching rule within a multiline excerpt", () => {
  const cases = [
    [
      "filter.py",
      '# heading\r\ndef f():\r\n    return [x for x in XS if x["active"]]',
      12,
    ],
    ["total.py", "# heading\ndef total(xs):\n    return sum(xs)", 12],
    [
      "label.ts",
      "// heading\nfunction label(value) {\n  return value.trim().toLowerCase();\n}",
      12,
    ],
    [
      "guard.ts",
      '// heading\nfunction f() {\n  if (typeof name !== "string") return res.sendStatus(400);\n}',
      12,
    ],
    [
      "lookup.ts",
      "// heading\nfunction f() {\n  if (!item) return res.status(404).json({});\n  return res.json(item);\n}",
      12,
    ],
    [
      "jobs.py",
      '# heading\n@router.post("/run", status_code=202)\ndef run():\n    return Handle(job_id=job.id)',
      11,
    ],
    [
      "worker.py",
      '# heading\ndef claim(query):\n    job = query.with_for_update().first()\n    job.status = "running"',
      12,
    ],
    [
      "send.ts",
      '// heading\nconst { A, B } = process.env;\nif (!A || !B) {\n  return { status: "error" };\n}\ntry {\n  await fetch(url);\n}',
      12,
    ],
  ];
  for (const [path, source, expected] of cases) {
    const exercise = buildExecutionExercise(ev(path, path, source), parsers);
    assert.ok(exercise, `expected an exercise for ${path}`);
    assert.equal(exercise.startLine, expected, path);
  }
});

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
  assert.match(
    missingAll.explanation,
    /API_KEY, API_URL, API_SECRET are missing/,
  );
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
  assert.match(guard.prompt, /execution reaches this guard with name set/);
  assert.match(guard.note, /Assumes sendStatus/);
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
  assert.equal(foundScenario.correctId, "continue");
  assert.match(foundScenario.trace[1].label, /!item/);
  assert.doesNotMatch(
    foundScenario.options[1].label,
    /Returns the found JSON result/,
  );
  assert.match(foundScenario.explanation, /Later branches or errors/);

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

test("a later conditional return does not make a truthy lookup guarantee JSON", () => {
  const exercise = buildExecutionExercise(
    ev(
      "branch",
      "lookup.ts",
      [
        "function get(req, res) {",
        "  if (!item) return res.status(404).json({});",
        "  if (blocked) return res.sendStatus(403);",
        "  return res.json(item);",
        "}",
      ].join("\n"),
    ),
    parsers,
  );
  assert.equal(exercise?.variant, "not-found-404");
  const found = exercise.scenarios[1].resolution;
  assert.equal(found.correctId, "continue");
  assert.match(found.explanation, /Later branches or errors/);
  assert.ok(
    found.options.every((option) => !/follow-up JSON/i.test(option.label)),
  );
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

test("selectExecutionExercise does not fall back cross-file for explicit focusPath", () => {
  const items = [
    ev("other", "a.py", "    return sum(xs)"),
    ev("focused", "b.py", "const x = 1;"),
  ];
  assert.equal(selectExecutionExercise(items, parsers, "b.py"), undefined);
});

test("selectExecutionExercise uses focusLine to pick the matching snippet in the focused file", () => {
  const items = [
    {
      id: "top",
      path: "b.py",
      start_line: 10,
      end_line: 15,
      content: "    return sum(xs)",
    },
    {
      id: "bottom",
      path: "b.py",
      start_line: 40,
      end_line: 45,
      content: '    return [x for x in XS if x["active"]]',
    },
  ];
  const selected = selectExecutionExercise(items, parsers, "b.py", {
    focusLine: 42,
  });
  assert.equal(selected?.evidenceId, "bottom");
  assert.equal(selected?.kind, "collection-filter");
});

test("selection does not use an unrelated excerpt when the focused line is absent", () => {
  const evidence = [
    {
      id: "other-function",
      path: "b.py",
      start_line: 40,
      end_line: 45,
      content: "return sum(xs)",
    },
  ];
  assert.equal(
    selectExecutionExercise(evidence, parsers, "b.py", { focusLine: 10 }),
    undefined,
  );
  assert.equal(
    selectExecutionExercise(evidence, parsers, undefined, { focusLine: 42 }),
    undefined,
  );
});

test("selectExecutionExercise rejects non-filter exercises for comprehensions concept", () => {
  const items = [ev("sum-only", "stats.py", "    return sum(xs)")];
  assert.equal(
    selectExecutionExercise(items, parsers, undefined, {
      conceptId: "comprehensions",
    }),
    undefined,
  );
  const withFilter = [
    ...items,
    ev("filter", "items.py", '    return [x for x in XS if x["active"]]'),
  ];
  const selected = selectExecutionExercise(withFilter, parsers, undefined, {
    conceptId: "comprehensions",
  });
  assert.equal(selected?.evidenceId, "filter");
  assert.equal(selected?.kind, "collection-filter");
});

test("buildExecutionExercise avoids short-circuiting on unsupported observations", () => {
  const mixed = [
    "const res = await fetch(url);",
    "return label.trim().toLowerCase();",
  ].join("\n");
  const exercise = buildExecutionExercise(ev("m1", "api.ts", mixed), parsers);
  assert.equal(exercise?.kind, "choice-scenario");
  assert.equal(exercise.variant, "string-normalization");

  const formAndNorm = [
    "onSubmit={(e) => { const data = new FormData(e.currentTarget); await send(data); }}",
    "  return label.trim().toLowerCase();",
  ].join("\n");
  const normExercise = buildExecutionExercise(
    ev("m2", "form.tsx", formAndNorm),
    parsers,
  );
  assert.equal(normExercise?.kind, "choice-scenario");
  assert.equal(normExercise.variant, "string-normalization");

  const mismatchedLang = [
    "onSubmit={(e) => { const data = new FormData(e.currentTarget); await send(data); }}",
    "    return sum(values)",
  ].join("\n");
  assert.equal(
    buildExecutionExercise(ev("m3", "form.tsx", mismatchedLang), parsers),
    undefined,
  );
});

test("executionExerciseKey includes choice-scenario variant", () => {
  const norm = buildExecutionExercise(
    ev("same", "x.ts", "  return label.trim().toLowerCase();"),
    parsers,
  );
  const total = buildExecutionExercise(
    ev("same", "x.py", "    return sum(xs)"),
    parsers,
  );
  assert.notEqual(executionExerciseKey(norm), executionExerciseKey(total));
  assert.match(executionExerciseKey(norm), /string-normalization/);
  assert.match(executionExerciseKey(total), /number-total/);
  assert.notEqual(
    executionExerciseKey(norm),
    executionExerciseKey({ ...norm, startLine: norm.startLine + 1 }),
  );
  assert.notEqual(
    executionExerciseKey(norm),
    executionExerciseKey({
      ...norm,
      expression: "return other.trim().toLowerCase();",
    }),
  );
});

test("rejects all 16 comment, string, template-literal, docstring, and cross-function false positives", () => {
  const adversarial = [
    [
      "py-docstring-filter",
      "items.py",
      'def explain():\n    """Example:\n    return [row for row in ITEMS if row["enabled"]]\n    """\n    return []',
    ],
    [
      "py-docstring-sum",
      "stats.py",
      'def explain():\n    """\n    return sum(scores)\n    """\n    return 0',
    ],
    [
      "js-template-settings-gate",
      "mail.ts",
      'const docs = `\nconst { API_KEY, API_URL } = process.env;\nif (!API_KEY || !API_URL) {\n  return { status: "error" };\n}\ntry {\n  await fetch(API_URL);\n}\n`;',
    ],
    [
      "js-block-comment-norm",
      "label.ts",
      "/*\n  return label.trim().toLowerCase();\n*/\nexport const keep = (v: string) => v;",
    ],
    [
      "js-template-type-guard",
      "handler.ts",
      'const hint = `\n  if (typeof name !== "string") return res.sendStatus(400);\n`;',
    ],
    [
      "js-block-comment-404",
      "lookup.ts",
      '/*\n  if (!item) return res.status(404).json({ error: "missing" });\n  return res.json(item);\n*/',
    ],
    [
      "py-cross-func-job-202",
      "jobs.py",
      '@router.post("/a", status_code=202)\ndef a():\n    return {"ok": True}\n\n@router.post("/b", status_code=200)\ndef b():\n    return Handle(job_id=job.id)',
    ],
    [
      "py-cross-func-claim-work",
      "worker.py",
      'def inspect_row(query):\n    return query.with_for_update().first()\n\ndef start_fake():\n    job.status = "running"',
    ],
    [
      "js-cross-func-404",
      "routes.ts",
      'function getA(req, res) {\n  if (!item) return res.status(404).json({});\n  return res.send("ok");\n}\nfunction getB(req, res) {\n  return res.json({ health: true });\n}',
    ],
    [
      "js-settings-gate-comment-fetch",
      "send.ts",
      'const { A, B } = process.env;\nif (!A || !B) {\n  return { status: "error" };\n}\ntry {\n  // await fetch(url);\n  return { status: "skipped" };\n}',
    ],
    [
      "js-settings-gate-cross-func-fetch",
      "send.ts",
      'function check() {\n  const { A, B } = process.env;\n  if (!A || !B) {\n    return { status: "error" };\n  }\n  try {\n    return { status: "ok" };\n  } catch {}\n}\nasync function other() {\n  await fetch(url);\n}',
    ],
    [
      "js-settings-gate-string-fetch",
      "send.ts",
      'const { A, B } = process.env;\nif (!A || !B) {\n  return { status: "error" };\n}\ntry {\n  const msg = "await fetch(";\n  return msg;\n}',
    ],
    [
      "py-single-line-comment-202",
      "jobs.py",
      '# status_code=202\n@router.post("/run", status_code=200)\ndef run():\n    return Handle(job_id=job.id)',
    ],
    [
      "py-comment-claim-work",
      "worker.py",
      '# query.with_for_update()\njob.status = "running"',
    ],
    [
      "js-norm-template-literal",
      "label.ts",
      "const example = `\n  return label.trim().toLowerCase();\n`;",
    ],
    [
      "js-404-reverse-order",
      "lookup.ts",
      "function health(req, res) {\n  return res.json({ ok: true });\n}\nfunction getOne(req, res) {\n  if (!item) return res.status(404).json({});\n  return res.sendStatus(204);\n}",
    ],
  ];

  for (const [id, path, content] of adversarial) {
    assert.equal(
      buildExecutionExercise(ev(id, path, content), parsers),
      undefined,
      `expected ${id} to be rejected`,
    );
  }
});

test("fails closed for partial snippets, unclosed delimiters, and unknown extensions", () => {
  assert.equal(
    buildExecutionExercise(
      {
        id: "partial",
        path: "items.py",
        start_line: 10,
        partial: true,
        content: '    return [row for row in ITEMS if row["enabled"]]',
      },
      parsers,
    ),
    undefined,
  );
  assert.equal(
    buildExecutionExercise(
      ev(
        "unclosed-comment",
        "label.ts",
        "/* unclosed\n  return label.trim().toLowerCase();",
      ),
      parsers,
    ),
    undefined,
  );
  assert.equal(
    buildExecutionExercise(
      ev("unknown-ext", "notes.md", "    return sum(scores)"),
      parsers,
    ),
    undefined,
  );
});

test("displayed excerpts come from verified code lines, skipping commented decoy lines", () => {
  const claim = buildExecutionExercise(
    ev(
      "real-claim",
      "worker.py",
      [
        "# decoy.with_for_update()",
        "def claim(query):",
        "    job = query.with_for_update().first()",
        '    job.status = "running"',
      ].join("\n"),
    ),
    parsers,
  );
  assert.equal(claim?.kind, "choice-scenario");
  assert.equal(claim.variant, "claim-work");
  assert.doesNotMatch(claim.expression, /decoy/);
  assert.match(claim.expression, /query\.with_for_update\(\)\.first\(\)/);
  assert.match(claim.expression, /job\.status = "running"/);
});

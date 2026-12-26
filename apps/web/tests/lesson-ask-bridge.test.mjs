import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

function loadExportedHelpers(relativePath, wantedNames) {
  const source = readFileSync(new URL(relativePath, import.meta.url), "utf8");
  const sourceFile = ts.createSourceFile(
    relativePath,
    source,
    ts.ScriptTarget.ES2022,
    true,
    ts.ScriptKind.TSX,
  );
  const snippets = [];
  for (const statement of sourceFile.statements) {
    if (
      (ts.isTypeAliasDeclaration(statement) ||
        ts.isFunctionDeclaration(statement)) &&
      statement.name &&
      wantedNames.has(statement.name.text)
    ) {
      snippets.push(
        source.slice(statement.getStart(sourceFile), statement.end),
      );
    }
  }
  assert.equal(
    snippets.length,
    wantedNames.size,
    `Expected all helpers from ${relativePath}: ${[...wantedNames].join(", ")}`,
  );
  const { outputText } = ts.transpileModule(snippets.join("\n\n"), {
    compilerOptions: {
      module: ts.ModuleKind.ESNext,
      target: ts.ScriptTarget.ES2022,
    },
  });
  return `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`;
}

const { resolveLessonSource } = await import(
  loadExportedHelpers(
    "../app/workspace.tsx",
    new Set([
      "SourceLocation",
      "normalizeSourceLocation",
      "resolveLessonSource",
    ]),
  )
);

const { askableChangeEvidence } = await import(
  loadExportedHelpers(
    "../app/learning-changes.tsx",
    new Set(["askableChangeEvidence"]),
  )
);

test("change Ask selects each side only from its available snapshot", () => {
  const before = { id: "old", version_id: "v1", side: "before" };
  const after = { id: "new", version_id: "v2", side: "after" };
  assert.deepEqual(
    askableChangeEvidence([before, after], "v1", "v2", new Set(["v1", "v2"])),
    [before, after],
  );
  assert.deepEqual(
    askableChangeEvidence([before, after], "v1", "v2", new Set(["v2"])),
    [after],
  );
  assert.deepEqual(
    askableChangeEvidence([before, after], "v2", "v1", new Set(["v1", "v2"])),
    [],
  );
  assert.deepEqual(
    askableChangeEvidence([before, after], null, "v2", new Set(["v1", "v2"])),
    [after],
  );
});

const { followUpQuestions } = await import(
  loadExportedHelpers("../app/codebase-qa.tsx", new Set(["followUpQuestions"]))
);

test("follow-ups retain the original topic and newest questions within the wire limit", () => {
  const chain = followUpQuestions({
    priorQuestions: ["Where is booking?", "And the UI?", "What if it fails?"],
    question: "Then what?",
  });
  assert.deepEqual(chain, [
    "Where is booking?",
    "What if it fails?",
    "Then what?",
  ]);
  const long = "🚗".repeat(300);
  const payload = followUpQuestions({
    priorQuestions: [long, long],
    question: long,
  }).join(" → ");
  assert.equal(Array.from(payload).length, 240);
  assert.ok(!payload.includes("�"));
});

const { applyLessonQuestionToSession, buildQuestionScopePayload } =
  await import(
    loadExportedHelpers(
      "../app/codebase-qa.tsx",
      new Set([
        "PreferredSource",
        "LessonScope",
        "LessonQuestion",
        "buildQuestionScopePayload",
        "applyLessonQuestionToSession",
      ]),
    )
  );

test("resolveLessonSource prefers focus path/line and falls back to parsed question source", () => {
  const question =
    "Explain Functions in src/app.py:42 at detailed depth. How does it work in this project?";

  assert.deepEqual(
    resolveLessonSource(question, {
      id: "functions",
      path: "src/override.py",
      line: 17,
    }),
    { path: "src/override.py", line: 17 },
  );
  assert.deepEqual(
    resolveLessonSource(question, {
      id: "functions",
      path: "src/app.py",
    }),
    { path: "src/app.py", line: 42 },
  );
  assert.deepEqual(resolveLessonSource(question, { id: "functions" }), {
    path: "src/app.py",
    line: 42,
  });
  assert.deepEqual(
    resolveLessonSource(
      "Explain Functions in src/a:b/my file.ts:9 at technical depth. How does it work in this project?",
      { id: "functions" },
    ),
    { path: "src/a:b/my file.ts", line: 9 },
  );
  assert.equal(
    resolveLessonSource("Explain Functions.", { id: "functions" }),
    undefined,
  );
});

test("buildQuestionScopePayload encodes prefer and only scopes safely", () => {
  assert.deepEqual(
    buildQuestionScopePayload({ path: "src/app.py", line: 12 }, "none"),
    {},
  );
  assert.deepEqual(
    buildQuestionScopePayload({ path: "src/app.py", line: 12 }, "prefer"),
    { preferred_path: "src/app.py", preferred_line: 12 },
  );
  assert.deepEqual(
    buildQuestionScopePayload(
      { path: "src/app.py", line: 12, symbol: "filter_items" },
      "only",
    ),
    { path_prefix: "src/app.py", context: "filter_items" },
  );
  assert.deepEqual(
    buildQuestionScopePayload({ path: "a".repeat(513), line: 1 }, "prefer"),
    {},
  );
});

test("applyLessonQuestionToSession sets question, depth, and preferred source on a clean session", () => {
  const result = applyLessonQuestionToSession(
    { input: "", thread: [] },
    {
      question: "Explain Functions in src/app.py:42 at detailed depth.",
      depth: "detailed",
      source: { path: "src/app.py", line: 42 },
    },
  );

  assert.deepEqual(result.preserved, {
    draft: false,
    depth: false,
    scope: false,
  });
  assert.equal(
    result.next.input,
    "Explain Functions in src/app.py:42 at detailed depth.",
  );
  assert.equal(result.next.depth, "detailed");
  assert.deepEqual(result.next.lessonScope, {
    source: { path: "src/app.py", line: 42 },
    mode: "prefer",
  });
});

test("applyLessonQuestionToSession preserves unsent draft and existing settings", () => {
  const prev = {
    input: "How does auth work?",
    depth: "technical",
    thread: [],
    scopeChoice: { turnId: "t1", mode: "only" },
  };
  const result = applyLessonQuestionToSession(prev, {
    question: "Explain Functions in src/app.py:42 at simple depth.",
    depth: "simple",
    source: { path: "src/app.py", line: 42 },
  });

  assert.equal(result.next, prev);
  assert.deepEqual(result.preserved, {
    draft: true,
    depth: true,
    scope: true,
  });
});

test("applyLessonQuestionToSession fills empty draft without overriding explicit depth or scope", () => {
  const prev = {
    input: "",
    depth: "technical",
    thread: [
      {
        id: "t1",
        question: "q",
        response: {
          answer: "a",
          citations: [],
          insufficient_evidence: false,
          mode: "qa",
        },
      },
    ],
    scopeChoice: { turnId: "t1", mode: "only" },
  };
  const result = applyLessonQuestionToSession(prev, {
    question: "Explain Functions in src/app.py:42 at simple depth.",
    depth: "simple",
    source: { path: "src/app.py", line: 42 },
  });

  assert.equal(
    result.next.input,
    "Explain Functions in src/app.py:42 at simple depth.",
  );
  assert.equal(result.next.depth, "technical");
  assert.deepEqual(result.next.scopeChoice, { turnId: "t1", mode: "only" });
  assert.equal(result.next.lessonScope, undefined);
  assert.deepEqual(result.preserved, {
    draft: false,
    depth: true,
    scope: true,
  });
});

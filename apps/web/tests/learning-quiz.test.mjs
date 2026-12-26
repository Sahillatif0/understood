import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

const source = readFileSync(
  new URL("../app/learning-quiz.tsx", import.meta.url),
  "utf8",
);

// Transpile pure helper exports from learning-quiz.tsx for Node testing.
const { outputText } = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
    jsx: ts.JsxEmit.ReactJSX,
  },
});

const testSafeOutput = outputText
  .replace(
    'import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";',
    "const _jsx = (t, p) => ({ t, p }); const _jsxs = _jsx; const _Fragment = 'Fragment';",
  )
  .replace(
    'import { useQueryClient } from "@tanstack/react-query";',
    "const useQueryClient = () => ({ invalidateQueries: () => {} });",
  )
  .replace(
    /import\s*\{[^}]*\}\s*from\s*"react";/s,
    "const useCallback = (fn) => fn; const useEffect = () => {}; const useId = () => 'id'; const useMemo = (fn) => fn(); const useRef = (v) => ({ current: v }); const useState = (v) => [v, () => {}];",
  )
  .replace(
    'import { ApiError, api } from "./api";',
    "class ApiError extends Error { constructor(m, s) { super(m); this.status = s; } } const api = async () => null;",
  )
  .replace('import "./learning-quiz.css";', "")
  .replace(
    'import { ComparisonExplorer } from "./comparison-explorer";',
    "const ComparisonExplorer = () => null;",
  )
  .replace(
    'import { progressQueryKeysToInvalidate } from "./mastery-evidence-panel";',
    "const progressQueryKeysToInvalidate = (base) => [['practice'], ['mastery-evidence', base]];",
  );

const dataUrl = `data:text/javascript;base64,${Buffer.from(testSafeOutput).toString("base64")}`;
const {
  assessmentFingerprint,
  buildGenerationPlan,
  clampQuizCount,
  computeQuizSummary,
  createQuizResetKey,
  evidenceKey,
  isNoPatternError,
  mergeUniqueEvidence,
} = await import(dataUrl);

test("clampQuizCount bounds quiz length to 2..10 with safe fallback", () => {
  assert.equal(clampQuizCount(1), 2);
  assert.equal(clampQuizCount(4.4), 4);
  assert.equal(clampQuizCount(25), 10);
  assert.equal(clampQuizCount(Number.NaN), 3);
});

test("buildGenerationPlan rotates categories in mixed mode and repeats fixed category", () => {
  assert.deepEqual(buildGenerationPlan("mixed", 5), [
    "explain",
    "predict",
    "debug",
    "defend",
    "explain",
  ]);
  assert.deepEqual(buildGenerationPlan("debug", 3), [
    "debug",
    "debug",
    "debug",
  ]);
});

test("assessmentFingerprint normalizes span order and distinguishes categories", () => {
  const first = assessmentFingerprint({
    category: "explain",
    prompt: "  What does this return?  ",
    evidence: [
      { path: "b.py", start_line: 10, end_line: 12 },
      { path: "a.py", start_line: 1, end_line: 3 },
    ],
  });
  const second = assessmentFingerprint({
    category: "explain",
    prompt: "What does this return?",
    evidence: [
      { path: "a.py", start_line: 1, end_line: 3 },
      { path: "b.py", start_line: 10, end_line: 12 },
    ],
  });
  const differentCategory = assessmentFingerprint({
    category: "defend",
    prompt: "What does this return?",
    evidence: [
      { path: "a.py", start_line: 1, end_line: 3 },
      { path: "b.py", start_line: 10, end_line: 12 },
    ],
  });

  assert.equal(first, second);
  assert.notEqual(first, differentCategory);
});

test("mergeUniqueEvidence deduplicates overlapping source spans while keeping order", () => {
  const merged = mergeUniqueEvidence(
    [
      { path: "app.py", start_line: 10, end_line: 12 },
      { path: "util.py", start_line: 1, end_line: 5 },
    ],
    [
      { path: "app.py", start_line: 10, end_line: 12 },
      { path: "extra.py", start_line: 20, end_line: 22 },
    ],
  );
  assert.deepEqual(merged.map(evidenceKey), [
    "app.py:10:12",
    "util.py:1:5",
    "extra.py:20:22",
  ]);
});

test("isNoPatternError detects only 422 pattern-unavailable errors", () => {
  assert.equal(isNoPatternError({ status: 422, message: "none" }), true);
  assert.equal(isNoPatternError({ status: 500, message: "boom" }), false);
  assert.equal(isNoPatternError(new Error("offline")), false);
  assert.equal(isNoPatternError(null), false);
});

test("createQuizResetKey changes on snapshot, version, concept, or path changes", () => {
  const baseKey = createQuizResetKey(
    "/repos/1/versions/v1",
    "v1",
    "async",
    "a.ts",
  );
  assert.notEqual(
    baseKey,
    createQuizResetKey("/repos/1/versions/v2", "v1", "async", "a.ts"),
  );
  assert.notEqual(
    baseKey,
    createQuizResetKey("/repos/1/versions/v1", "v2", "async", "a.ts"),
  );
  assert.notEqual(
    baseKey,
    createQuizResetKey("/repos/1/versions/v1", "v1", "functions", "a.ts"),
  );
  assert.notEqual(
    baseKey,
    createQuizResetKey("/repos/1/versions/v1", "v1", "async", "b.ts"),
  );
});

test("computeQuizSummary never invents scores for unanswered questions", () => {
  const empty = computeQuizSummary([{}, {}], 3);
  assert.equal(empty.requestedCount, 3);
  assert.equal(empty.generatedCount, 2);
  assert.equal(empty.answeredCount, 0);
  assert.equal(empty.unansweredCount, 2);
  assert.equal(empty.scoreEarned, 0);
  assert.equal(empty.maxScoreForAnswered, 0);
  assert.equal(empty.accuracyPercent, null);
  assert.equal(empty.partial, true);
  assert.equal(empty.complete, false);

  const mixed = computeQuizSummary(
    [
      { evaluation: { correct: true, score: 1, hints_used: 0 } },
      { evaluation: { correct: true, score: 1, hints_used: 2 } },
      {},
    ],
    3,
  );
  assert.equal(mixed.answeredCount, 2);
  assert.equal(mixed.unansweredCount, 1);
  assert.equal(mixed.correctCount, 2);
  assert.equal(mixed.scoreEarned, 2);
  assert.equal(mixed.maxScoreForAnswered, 2);
  assert.equal(mixed.accuracyPercent, 100);
  assert.equal(mixed.independentCorrectCount, 1);
  assert.equal(mixed.hintsUsedTotal, 2);
  assert.equal(mixed.partial, false);
  assert.equal(mixed.complete, false);
});

test("component uses established assessment endpoints, invalidates progress, and resets safely", () => {
  assert.match(source, /api<QuizAssessment>\("\/assessments"/);
  assert.match(source, /\/assessments\/\$\{id\}\/hints/);
  assert.match(source, /\/assessments\/\$\{id\}\/attempts/);
  assert.match(source, /idempotency_key:\s*idempotencyKey/);
  assert.match(source, /progressQueryKeysToInvalidate\(base\)/);
  assert.match(
    source,
    /lastResetKeyRef\.current !== resetKey|lastResetKeyRef\.current === resetKey/,
  );
  assert.match(source, /aria-label="Quiz questions"/);
  assert.match(source, /aria-current=\{isCurrent \? "step" : undefined\}/);
  assert.match(source, /ArrowRight/);
  assert.match(source, /ArrowLeft/);
  assert.match(source, /Partial quiz: prepared/);
  assert.match(source, /No matching source patterns were found/);
});

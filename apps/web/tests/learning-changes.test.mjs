import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

// Transpile pure helper exports from learning-changes.tsx for Node testing.
const source = readFileSync(
  new URL("../app/learning-changes.tsx", import.meta.url),
  "utf8",
);
const { outputText } = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
    jsx: ts.JsxEmit.ReactJSX,
  },
});
// Stub browser/React/workspace imports not exercised by the pure helpers.
const testSafeOutput = outputText
  .replace(/import\s+[^;]+;\s*/g, "")
  .replace(/import\s+["'][^"']+["'];\s*/g, "");
const preamble = `
const useQuery = () => ({});
const useId = () => "id";
const useMemo = (fn) => fn();
const useState = (v) => [v, () => {}];
const api = async () => ({});
const revisionLabel = (v) => v.id;
const useDevelopment = () => ({});
const filterChange = () => undefined;
const SourcePreview = () => null;
const DepthSelect = () => null;
const FilterContrast = () => null;
const filterSummary = () => "";
const hasProgress = () => false;
const lessonFinished = () => false;
const _jsx = (t, p) => ({ t, p });
const _jsxs = _jsx;
const _Fragment = Symbol("Fragment");
`;
const dataUrl = `data:text/javascript;base64,${Buffer.from(preamble + testSafeOutput).toString("base64")}`;
const {
  citationVersionForFile,
  fileBasename,
  formatCommitDate,
  formatGenerationNote,
  groupMetadataSummary,
  groupTitle,
  matchesStudyFilter,
  resolveConceptEvidence,
  resolveEffectiveBaseline,
  resolveEffectiveStudyFilter,
} = await import(dataUrl);

test("resolveEffectiveBaseline rejects self-comparison with target snapshot", () => {
  assert.equal(resolveEffectiveBaseline("v2", "v2"), "");
  assert.equal(resolveEffectiveBaseline("", "v2"), "");
  assert.equal(resolveEffectiveBaseline("v1", "v2"), "v1");
});

test("resolveEffectiveStudyFilter falls back to all when active filter has zero matches", () => {
  const counts = { all: 3, lessons: 0, concepts: 1, behavior: 2, tests: 0 };
  assert.equal(resolveEffectiveStudyFilter("lessons", counts), "all");
  assert.equal(resolveEffectiveStudyFilter("tests", counts), "all");
  assert.equal(resolveEffectiveStudyFilter("concepts", counts), "concepts");
  assert.equal(resolveEffectiveStudyFilter("behavior", counts), "behavior");
  assert.equal(resolveEffectiveStudyFilter("all", counts), "all");
});

test("citationVersionForFile resolves removed files to baseline snapshot", () => {
  assert.equal(citationVersionForFile("removed", "v1", "v2"), "v1");
  assert.equal(citationVersionForFile("removed", null, "v2"), undefined);
  assert.equal(citationVersionForFile("removed", "", "v2"), undefined);
  assert.equal(citationVersionForFile("modified", "v1", "v2"), "v2");
  assert.equal(citationVersionForFile("added", "v1", "v2"), "v2");
});

test("resolveConceptEvidence checks local group first, then falls back across all groups", () => {
  const localEv = {
    id: "ev-local",
    side: "after",
    path: "src/a.py",
    version_id: "v2",
    start_line: 10,
    end_line: 14,
    content: "def a(): pass",
  };
  const sharedEv = {
    id: "ev-shared",
    side: "after",
    path: "src/b.py",
    version_id: "v2",
    start_line: 20,
    end_line: 25,
    content: "def b(): pass",
  };
  const groupA = { evidence: [localEv] };
  const groupB = { evidence: [sharedEv] };

  assert.equal(
    resolveConceptEvidence(groupA, { evidence_id: "ev-local" }, [
      groupA,
      groupB,
    ]),
    localEv,
  );
  assert.equal(
    resolveConceptEvidence(groupA, { evidence_id: "ev-shared" }, [
      groupA,
      groupB,
    ]),
    sharedEv,
  );
  assert.equal(
    resolveConceptEvidence(groupA, { evidence_id: "missing" }, [
      groupA,
      groupB,
    ]),
    undefined,
  );
});

test("fileBasename handles POSIX and Windows separators", () => {
  assert.equal(
    fileBasename("apps/web/app/learning-changes.tsx"),
    "learning-changes.tsx",
  );
  assert.equal(fileBasename("apps\\web\\app\\page.tsx"), "page.tsx");
  assert.equal(fileBasename("README.md"), "README.md");
});

test("groupTitle prefers behavior title and humanizes generic fallback", () => {
  const baseGroup = {
    id: "g1",
    title: "Other implementation changes",
    kind: "modified",
    paths: { "src/filter.py": "modified" },
    symbols: {},
    routes: {},
    dependency_changes: 0,
    capabilities: [],
    concepts: [],
    diffs: {},
    evidence: [],
    limitations: [],
  };
  assert.equal(groupTitle(baseGroup), "Changes in filter.py");
  assert.equal(
    groupTitle(baseGroup, {
      title: "Reversed filter predicate",
      path: "src/filter.py",
      before: "",
      after: "",
    }),
    "Reversed filter predicate",
  );
  assert.equal(
    groupTitle({
      ...baseGroup,
      paths: { "a.py": "modified", "b.py": "modified" },
    }),
    "Source changes",
  );
});

test("groupMetadataSummary avoids naming one file when multiple files changed", () => {
  const singleFile = {
    id: "g1",
    title: "Changes",
    kind: "modified",
    paths: { "src/a.py": "modified" },
    symbols: { function: [["sym1", "run"]] },
    routes: {},
    dependency_changes: 0,
    capabilities: [],
    concepts: [],
    diffs: {},
    evidence: [],
    limitations: [],
  };
  assert.equal(
    groupMetadataSummary(singleFile),
    "Function run changed in a.py.",
  );
  assert.equal(
    groupMetadataSummary({
      ...singleFile,
      paths: { "src/a.py": "modified", "src/b.py": "modified" },
    }),
    "Function run changed across 2 files.",
  );
  assert.equal(
    groupMetadataSummary({ ...singleFile, paths: {} }),
    "Function run changed in indexed source.",
  );
  assert.equal(
    groupMetadataSummary({ ...singleFile, paths: {}, symbols: {} }),
    "Indexed change group with no listed file paths.",
  );
});

test("matchesStudyFilter classifies lessons, concepts, behavior, and tests", () => {
  const group = {
    id: "g1",
    title: "T",
    kind: "modified",
    paths: {},
    symbols: {},
    routes: {},
    dependency_changes: 0,
    capabilities: [],
    concepts: [{ id: "c1", name: "Loops", evidence_id: "e1" }],
    diffs: {},
    evidence: [],
    limitations: [],
  };
  assert.equal(matchesStudyFilter(group, "all"), true);
  assert.equal(matchesStudyFilter(group, "lessons"), false);
  assert.equal(matchesStudyFilter(group, "concepts"), true);
  assert.equal(matchesStudyFilter(group, "behavior"), true);
  assert.equal(matchesStudyFilter(group, "tests"), false);
  assert.equal(matchesStudyFilter({ ...group, kind: "tests" }, "tests"), true);
});

test("formatGenerationNote handles unavailable, failed, partial, and cached states", () => {
  assert.equal(formatGenerationNote("unavailable", false)?.warn, false);
  assert.equal(formatGenerationNote("failed", false)?.warn, true);
  assert.match(
    formatGenerationNote("partial", true)?.text ?? "",
    /Saved partial/i,
  );
  assert.match(formatGenerationNote("ok", true)?.text ?? "", /Saved AI/i);
  assert.equal(formatGenerationNote("not_requested", false), null);
});

test("formatCommitDate formats valid dates in UTC and rejects invalid input", () => {
  assert.equal(formatCommitDate("2026-12-21T00:00:00Z"), "Dec 21, 2026");
  assert.equal(formatCommitDate("not-a-date"), null);
  assert.equal(formatCommitDate(null), null);
});

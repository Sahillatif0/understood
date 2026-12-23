import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

// Transpile pure helper exports from change-helpers.ts and learning-changes.tsx.
const helpersSource = readFileSync(
  new URL("../app/change-helpers.ts", import.meta.url),
  "utf8",
);
const source = readFileSync(
  new URL("../app/learning-changes.tsx", import.meta.url),
  "utf8",
);
const transpiledHelpers = ts
  .transpileModule(helpersSource, {
    compilerOptions: {
      module: ts.ModuleKind.ESNext,
      target: ts.ScriptTarget.ES2022,
    },
  })
  .outputText.replace(/import\s+[^;]+;\s*/g, "")
  .replace(/export\s+/g, "");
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
const useDepth = () => ({ depth: "simple", setDepth: () => {} });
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
${transpiledHelpers}
const detectBehavior = detectChangeBehavior;
const groupTitle = changeGroupTitle;
`;
const dataUrl = `data:text/javascript;base64,${Buffer.from(preamble + testSafeOutput).toString("base64")}`;
const {
  buildDepthDescription,
  citationVersionForFile,
  fileBasename,
  formatCitationRange,
  formatCommitDate,
  formatGenerationNote,
  formatRouteEntries,
  formatSymbolEntries,
  groupMetadataSummary,
  groupTitle,
  matchesStudyFilter,
  resolveConceptEvidence,
  resolveEffectiveBaseline,
  resolveEffectiveStudyFilter,
  resolveGroupDiffs,
  summarizeGroupAtDepth,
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

test("buildDepthDescription describes simple, detailed, and technical modes", () => {
  assert.match(buildDepthDescription("simple"), /simple summaries/i);
  assert.match(buildDepthDescription("detailed"), /detailed explanations/i);
  assert.match(buildDepthDescription("technical"), /technical detail/i);
});

test("formatCitationRange includes end line only when range spans multiple lines", () => {
  assert.equal(
    formatCitationRange({
      path: "src/service.py",
      start_line: 12,
      end_line: 18,
    }),
    "service.py:12-18",
  );
  assert.equal(
    formatCitationRange({
      path: "src/service.py",
      start_line: 12,
      end_line: 12,
    }),
    "service.py:12",
  );
});

test("formatSymbolEntries filters blank names and preserves status metadata", () => {
  const result = formatSymbolEntries({
    function: [
      ["modified", "handle_request"],
      ["", "helper"],
      ["added", "   "],
    ],
  });
  assert.equal(result.length, 2);
  assert.equal(result[0].label, "function handle_request (modified)");
  assert.equal(result[1].label, "function helper");
});

test("resolveGroupDiffs ignores empty diffs and counts lines accurately", () => {
  const diffs = resolveGroupDiffs({
    diffs: {
      "src/a.py": { text: "@@ -1 +1 @@\n-old\n+new\n", truncated: false },
      "src/empty.py": { text: "   ", truncated: false },
      "src/big.py": { text: "line1\nline2", truncated: true },
    },
  });
  assert.equal(diffs.length, 2);
  assert.equal(diffs[0].path, "src/a.py");
  assert.equal(diffs[0].lineCount, 3);
  assert.equal(diffs[0].truncated, false);
  assert.equal(diffs[1].path, "src/big.py");
  assert.equal(diffs[1].truncated, true);
  assert.equal(diffs[1].lineCount, 2);
});

test("formatRouteEntries builds consistent route labels", () => {
  const routes = formatRouteEntries({
    modified: [["src/api.py", "GET", "/items"]],
  });
  assert.deepEqual(routes, [
    {
      key: "modified:src/api.py:GET:/items",
      kind: "modified",
      path: "src/api.py",
      method: "GET",
      route: "/items",
      label: "GET /items (modified)",
    },
  ]);
});

test("summarizeGroupAtDepth progressively reveals available evidence, uncertainty, and diffs", () => {
  const group = {
    id: "g1",
    title: "Update request handler",
    kind: "modified",
    paths: { "src/api.py": "modified" },
    symbols: { function: [["modified", "get_items"]] },
    routes: { modified: [["src/api.py", "GET", "/items"]] },
    capability_changes: ["List items"],
    dependency_changes: 2,
    capabilities: [],
    concepts: [],
    diffs: {
      "src/api.py": { text: "@@ -1 +1 @@\n-a\n+b", truncated: true },
    },
    evidence: [
      {
        id: "e1",
        side: "after",
        path: "src/api.py",
        version_id: "v2",
        start_line: 10,
        end_line: 16,
        content: "def get_items(): pass",
      },
    ],
    limitations: ["Runtime callers not traced", "Runtime callers not traced"],
  };
  const annotation = {
    what_changed: "Changed item filtering.",
    before: "Returned all items.",
    after: "Returns filtered items.",
    implementation: "Added query check.",
    significance: "Clients receive fewer rows.",
    uncertainty: "Pagination edge cases unverified.",
    before_ids: [],
    after_ids: ["e1"],
  };

  const simple = summarizeGroupAtDepth(group, "simple", annotation);
  assert.equal(simple.summary, "Changed item filtering.");
  assert.equal(simple.uncertainty, "Pagination edge cases unverified.");
  assert.equal(simple.showNotesInline, false);
  assert.equal(simple.showLimitationsInline, false);
  assert.equal(simple.showDiffSection, false);
  assert.equal(simple.showLineRanges, false);
  assert.equal(simple.showFileStatuses, false);
  assert.deepEqual(simple.limitations, ["Runtime callers not traced"]);

  const detailed = summarizeGroupAtDepth(group, "detailed", annotation);
  assert.equal(detailed.showNotesInline, true);
  assert.equal(detailed.showLimitationsInline, true);
  assert.equal(detailed.showDiffSection, true);
  assert.equal(detailed.expandDiffsByDefault, false);
  assert.equal(detailed.showLineRanges, false);
  assert.equal(detailed.showFileStatuses, false);
  assert.deepEqual(detailed.capabilityChanges, ["List items"]);

  const technical = summarizeGroupAtDepth(group, "technical", annotation);
  assert.equal(technical.showNotesInline, true);
  assert.equal(technical.showLimitationsInline, true);
  assert.equal(technical.showDiffSection, true);
  assert.equal(technical.expandDiffsByDefault, true);
  assert.equal(technical.showLineRanges, true);
  assert.equal(technical.showFileStatuses, true);
});

test("summarizeGroupAtDepth flags empty extra evidence honestly without fabricating notes", () => {
  const minimalGroup = {
    id: "g2",
    title: "Small change",
    kind: "unmapped",
    paths: {},
    symbols: {},
    routes: {},
    dependency_changes: 0,
    capabilities: [],
    concepts: [],
    diffs: {},
    evidence: [],
    limitations: [],
  };
  const simple = summarizeGroupAtDepth(minimalGroup, "simple");
  const detailed = summarizeGroupAtDepth(minimalGroup, "detailed");
  const technical = summarizeGroupAtDepth(minimalGroup, "technical");

  assert.equal(simple.showEmptyDepthNote, false);
  assert.equal(detailed.showEmptyDepthNote, true);
  assert.equal(technical.showEmptyDepthNote, true);
  assert.equal(technical.hasDetails, false);
  assert.equal(technical.diffs.length, 0);
  assert.equal(technical.uncertainty, undefined);
});

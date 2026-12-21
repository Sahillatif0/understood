import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

// Extract and transpile the exported snapshot navigation helpers from workspace.tsx.
const source = readFileSync(
  new URL("../app/workspace.tsx", import.meta.url),
  "utf8",
);
const sourceFile = ts.createSourceFile(
  "workspace.tsx",
  source,
  ts.ScriptTarget.ES2022,
  true,
  ts.ScriptKind.TSX,
);
const wantedNames = new Set([
  "SourceLocation",
  "normalizeSourceLocation",
  "resolveSnapshotSourceNavigation",
]);
const helperSnippets = [];
for (const statement of sourceFile.statements) {
  if (
    (ts.isTypeAliasDeclaration(statement) ||
      ts.isFunctionDeclaration(statement)) &&
    statement.name &&
    wantedNames.has(statement.name.text)
  ) {
    helperSnippets.push(
      source.slice(statement.getStart(sourceFile), statement.end),
    );
  }
}
assert.equal(
  helperSnippets.length,
  wantedNames.size,
  "Expected all snapshot navigation helpers to be exported from workspace.tsx",
);
const { outputText } = ts.transpileModule(helperSnippets.join("\n\n"), {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
});
const dataUrl = `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`;
const { normalizeSourceLocation, resolveSnapshotSourceNavigation } =
  await import(dataUrl);

test("normalizeSourceLocation rejects empty paths and normalizes invalid line numbers", () => {
  assert.equal(normalizeSourceLocation("", 10), undefined);
  assert.equal(normalizeSourceLocation("   ", 10), undefined);
  assert.deepEqual(normalizeSourceLocation("src/app.py", 0), {
    path: "src/app.py",
    line: 1,
  });
  assert.deepEqual(normalizeSourceLocation("src/app.py", -5), {
    path: "src/app.py",
    line: 1,
  });
  assert.deepEqual(normalizeSourceLocation("src/app.py", Number.NaN), {
    path: "src/app.py",
    line: 1,
  });
  assert.deepEqual(normalizeSourceLocation("src/app.py", 14.9), {
    path: "src/app.py",
    line: 14,
  });
});

test("resolveSnapshotSourceNavigation keeps navigation on the current snapshot when omitted or matching", () => {
  const snapshots = [{ id: "v1" }, { id: "v2" }];
  assert.deepEqual(
    resolveSnapshotSourceNavigation({
      path: "src/filter.py",
      line: 22,
      currentVersionId: "v2",
      snapshots,
      latestVersionId: "v2",
    }),
    { kind: "current", source: { path: "src/filter.py", line: 22 } },
  );
  assert.deepEqual(
    resolveSnapshotSourceNavigation({
      path: "src/filter.py",
      line: 22,
      versionId: "v2",
      currentVersionId: "v2",
      snapshots,
      latestVersionId: "v2",
    }),
    { kind: "current", source: { path: "src/filter.py", line: 22 } },
  );
});

test("resolveSnapshotSourceNavigation switches to another indexed snapshot and preserves exact path and line", () => {
  const snapshots = [{ id: "v1" }, { id: "v2" }];
  assert.deepEqual(
    resolveSnapshotSourceNavigation({
      path: "src/removed.py",
      line: 8,
      versionId: "v1",
      currentVersionId: "v2",
      snapshots,
      latestVersionId: "v2",
    }),
    {
      kind: "snapshot",
      versionId: "v1",
      source: { path: "src/removed.py", line: 8 },
    },
  );
  assert.deepEqual(
    resolveSnapshotSourceNavigation({
      path: "src/latest.py",
      line: 3,
      versionId: "v2",
      currentVersionId: "v1",
      snapshots: [{ id: "v1" }],
      latestVersionId: "v2",
    }),
    {
      kind: "snapshot",
      versionId: "v2",
      source: { path: "src/latest.py", line: 3 },
    },
  );
});

test("resolveSnapshotSourceNavigation rejects unknown snapshot IDs and empty paths", () => {
  const snapshots = [{ id: "v1" }, { id: "v2" }];
  assert.equal(
    resolveSnapshotSourceNavigation({
      path: "src/old.py",
      line: 5,
      versionId: "unindexed-v0",
      currentVersionId: "v2",
      snapshots,
      latestVersionId: "v2",
    }),
    undefined,
  );
  assert.equal(
    resolveSnapshotSourceNavigation({
      path: "",
      line: 5,
      versionId: "v1",
      currentVersionId: "v2",
      snapshots,
      latestVersionId: "v2",
    }),
    undefined,
  );
});

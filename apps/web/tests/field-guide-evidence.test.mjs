import assert from "node:assert/strict";
import { test } from "node:test";
import { revisionLabel } from "../app/api.ts";
import {
  collectionFilter,
  connectedJourney,
  filterChange,
  sourceBehavior,
  teachingObservation,
} from "../app/source-behavior.ts";

test("a guided fallback retains the connected path and keeps ambiguous or unrelated hits out", () => {
  const steps = [
    ["entry", "form.tsx", "send"],
    ["action", "actions.ts", "save"],
    ["other", "preview.ts", "save"],
    ["helper", "other.ts", "format"],
  ].map(([id, path, symbol_name]) => ({
    id,
    evidence: [{ path, symbol_name }],
  }));
  const edges = [
    {
      source: "send",
      target: "save",
      path: "form.tsx",
      target_path: "actions.ts",
      kind: "calls",
      provenance: "inferred",
    },
    {
      source: "save",
      target: "send",
      path: "actions.ts",
      kind: "calls",
      provenance: "resolved",
    },
    {
      source: "save",
      target: "format",
      path: "actions.ts",
      kind: "calls",
      provenance: "unresolved",
    },
  ];
  assert.deepEqual(
    connectedJourney(steps, "send", edges).map(({ id }) => id),
    ["entry", "action"],
  );
  assert.equal(connectedJourney(steps, "save", edges), steps);
});

test("worktrees at the same HEAD retain independent labels", () => {
  const commit = {
    commit_sha: "abcdef012345",
    branch: "main",
    snapshot_hash: null,
  };
  assert.equal(revisionLabel(commit, true), "Commit abcdef0123 · main");
  const first = { ...commit, snapshot_hash: "102030405060" };
  const second = { ...commit, snapshot_hash: "a0b0c0d0e0f0", branch: null };
  assert.equal(revisionLabel(first, true), "Worktree 1020304050 · main");
  assert.equal(
    revisionLabel(second, true),
    "Worktree a0b0c0d0e0 · Detached HEAD",
  );
  assert.equal(
    revisionLabel({ ...commit, branch: null }, true),
    "Commit abcdef0123 · Detached HEAD",
  );
});

test("addition introduces a concrete total before implementation vocabulary", () => {
  const lesson = teachingObservation("    return sum(measurements)");
  assert.match(lesson.simple, /3 items and 4 items together and you have 7/);
  assert.doesNotMatch(lesson.simple, /\b(function|collection|sum|reduction)\b/);
  assert.match(lesson.detailed, /\bsum\b/);
  assert.equal(lesson.experiment, "number-total");
  assert.equal(
    teachingObservation("    return average(measurements)"),
    undefined,
  );
});

test("a settings guard is taught from its early return, with an external limit", () => {
  const check = [
    "const { A, B } = process.env;",
    "if (!A || !B) {",
    '  return { status: "error" };',
    "}",
    "const message = body;",
    "try {",
    "  const result = await fetch(url);",
    "}",
  ].join("\n");
  assert.match(teachingObservation(check).simple, /stops before contacting/);
  assert.match(
    teachingObservation(check).detailed,
    /does not establish delivery/,
  );
  assert.equal(teachingObservation("const { A, B } = process.env;"), undefined);
});

test("a returned job reference establishes acceptance without completion", () => {
  const entry =
    '@router.post("/submit", status_code=202)\ndef accept():\n    return Handle(job_id=task.id)';
  assert.match(
    teachingObservation(entry).detailed,
    /completion depends on subsequent processing/,
  );
  assert.equal(teachingObservation(entry.replace("202", "200")), undefined);
});

test("recognizes a paired truthiness reversal from literal source", () => {
  const earlier = '    return [row for row in ITEMS if row["enabled"]]';
  const current = '    return [row for row in ITEMS if not row["enabled"]]';
  assert.deepEqual(filterChange(`@@ -1 +1 @@\n-${earlier}\n+${current}`), {
    title: "Reversed the enabled filter",
    before: "Returns entries where enabled is truthy.",
    after: "Returns entries where enabled is falsy.",
  });
  assert.equal(
    sourceBehavior(current),
    "Returns entries where enabled is falsy.",
  );
  assert.equal(filterChange(`-${earlier}\n+${current}\n+    log()`), undefined);
  assert.equal(
    filterChange(`-${earlier}\n+${current.replace("ITEMS", "OTHER")}`),
    undefined,
  );
  assert.equal(
    collectionFilter(current.replace("not row", "not ROW")),
    undefined,
  );
  assert.equal(
    collectionFilter(current.replace('["enabled"]', '.get("enabled")')),
    undefined,
  );
});

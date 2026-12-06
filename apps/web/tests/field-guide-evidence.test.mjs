import assert from "node:assert/strict";
import { test } from "node:test";
import { revisionLabel } from "../app/api.ts";
import {
  collectionFilter,
  filterChange,
  sourceBehavior,
} from "../app/source-behavior.ts";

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

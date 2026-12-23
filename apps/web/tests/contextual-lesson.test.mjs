import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const source = readFileSync(
  new URL("../app/contextual-lesson.tsx", import.meta.url),
  "utf8",
);

test("selected source excerpt renders for both offline and generated lessons", () => {
  const sectionIdx = source.indexOf('aria-label="Selected source excerpt"');
  assert.ok(sectionIdx > 0, "Selected source excerpt section must exist");

  const offlineBlockStart = source.indexOf("{!detail && lesson.outline && (");
  const offlineBlockEnd = source.indexOf(
    '<p className="text-sm text-muted">{lesson.outline.limitation}</p>',
  );
  assert.ok(offlineBlockStart > 0 && offlineBlockEnd > offlineBlockStart);
  assert.ok(
    sectionIdx > offlineBlockEnd,
    "Selected source excerpt must be rendered outside the !detail offline block",
  );
  assert.match(
    source.slice(sectionIdx, sectionIdx + 500),
    /cite\(lesson\.evidence\[0\]\.id\)/,
    "Selected source excerpt should show a citation button",
  );
  assert.match(
    source,
    /item\.content && \(\s*<pre>\s*<code>\{item\.content\}<\/code>\s*<\/pre>\s*\)/,
    "Additional/all source excerpts should display excerpt content",
  );
});

test("offline outline renders why, alternatives, and cited what-if", () => {
  const offlineStart = source.indexOf("{!detail && lesson.outline && (");
  const offlineEnd = source.indexOf(
    '<p className="text-sm text-muted">{lesson.outline.limitation}</p>',
  );
  const offlineBlock = source.slice(offlineStart, offlineEnd);

  assert.match(offlineBlock, /lesson\.outline\.why/);
  assert.match(offlineBlock, /lesson\.outline\.alternatives/);
  assert.match(offlineBlock, /lesson\.outline\.what_if/);
  assert.match(
    offlineBlock,
    /lesson\.outline\.what_if[\s\S]*?cite\(lesson\.outline\.evidence_id\)/,
  );
});

test("depth and focus changes isolate hint and reset mutation errors", () => {
  assert.match(
    source,
    /useState<Partial<Record<Depth, boolean>>>\(\{\}\)/,
    "hint state must be keyed by depth",
  );
  assert.match(
    source,
    /change=\{\(next\) => \{\s*setDepth\(next\);\s*setDefaultDepth\(next\);\s*setShare\(false\);\s*generate\.reset\(\);\s*submit\.reset\(\);\s*\}\}/,
    "depth switch must reset share, generate, and submit state",
  );
  assert.match(
    source,
    /setDepth\(undefined\);\s*setHints\(\{\}\);\s*setShare\(false\);\s*resetGenerate\(\);\s*resetSubmit\(\);/,
    "focus change must reset depth, hints, share, and mutation errors",
  );
});

test("explore, reflection, and review events invalidate mastery-evidence and curriculum", () => {
  // Explore handler
  assert.match(
    source,
    /recordExplored[\s\S]*?setQueryData\(\[base, "learning-activity"\], data\);[\s\S]*?invalidateQueries\(\{\s*queryKey: \["mastery-evidence", base\],\s*\}\);[\s\S]*?invalidateQueries\(\{ queryKey: \[base, "curriculum"\] \}\);/,
  );
  // Reflection submission handler
  assert.match(
    source,
    /onSuccess: \(data, variables\) => \{[\s\S]*?invalidateQueries\(\{ queryKey: \[base, "learning-activity"\] \}\);[\s\S]*?invalidateQueries\(\{ queryKey: \["mastery-evidence", base\] \}\);[\s\S]*?invalidateQueries\(\{ queryKey: \[base, "curriculum"\] \}\);/,
  );
  // Review action handler
  assert.match(
    source,
    /export function LearningReviews[\s\S]*?setQueryData\(\[base, "learning-activity"\], data\);[\s\S]*?invalidateQueries\(\{\s*queryKey: \["mastery-evidence", base\],?\s*\}\);[\s\S]*?invalidateQueries\(\{ queryKey: \[base, "curriculum"\] \}\);/,
  );
});

test("related concepts distinguish prerequisites, recommended next, and other indexed topics without claiming mastery", () => {
  assert.match(
    source,
    /relationship\?: "prerequisite" \| "next_topic" \| "related"/,
  );
  assert.match(source, /state\?: string/);
  assert.match(
    source,
    /item\.relationship \?\?\s*\(item\.prerequisite \? "prerequisite" : "related"\)/,
  );
  assert.match(source, /title: "Prerequisites"/);
  assert.match(source, /title: "Recommended next"/);
  assert.match(source, /title: "Other indexed topics"/);
  assert.match(source, /demonstrated in prior exercise/);
  assert.doesNotMatch(source, /\bmastered\b/i);
  assert.match(source, /aria-label="Related concepts"/);
  assert.match(source, /onClick=\{\(\) => choose\(\{ id: item\.id \}\)\}/);
});

test("depth changes preserve active section, open disclosures, and reading position with reduced motion support", () => {
  assert.match(source, /onChangeCapture=\{captureDepthAnchor\}/);
  assert.match(source, /pendingDepthAnchorRef\.current\s*=\s*\{/);
  assert.match(source, /prefers-reduced-motion:\s*reduce/);
  assert.match(source, /window\.cancelAnimationFrame\(frame\)/);
  assert.match(source, /data-lesson-section="walkthrough"/);
  assert.match(source, /data-lesson-section="selected-source"/);
  assert.match(source, /data-lesson-section="concept-depth"/);
  assert.match(source, /data-lesson-section="implementation"/);
  assert.match(source, /data-lesson-section="all-excerpts"/);
  assert.match(source, /data-lesson-section="reflection"/);
  assert.match(source, /open=\{openDetails\["concept-depth"\] \?\? false\}/);
  assert.match(source, /open=\{openDetails\["all-excerpts"\] \?\? false\}/);
  assert.match(source, /setOpenDetails\(\{\}\);/);
  assert.match(source, /pendingDepthAnchorRef\.current = null;/);
});

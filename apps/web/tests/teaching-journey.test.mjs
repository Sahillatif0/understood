import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const journeySource = readFileSync(
  new URL("../app/teaching-journey.tsx", import.meta.url),
  "utf8",
);
const sceneSource = readFileSync(
  new URL("../app/teaching-scene.tsx", import.meta.url),
  "utf8",
);
const codeGuideSource = readFileSync(
  new URL("../app/code-guide.tsx", import.meta.url),
  "utf8",
);

test("objectFor maps worker, queue, credential, actor, record, storage, decision, collection, message, system, and source", () => {
  const match = sceneSource.match(
    /export function objectFor\(text: string\): SceneObject \{([\s\S]*?)\n\}/,
  );
  assert.ok(match, "objectFor function not found");
  const objectFor = new Function("text", match[1]);
  assert.equal(objectFor("Background worker runner"), "worker");
  assert.equal(objectFor("Claim queue job"), "queue");
  assert.equal(objectFor("Verify auth token"), "credential");
  assert.equal(objectFor("Update user profile"), "actor");
  assert.equal(objectFor("Save record schema"), "record");
  assert.equal(objectFor("Persist to database cache"), "storage");
  assert.equal(objectFor("Validate permission guard"), "decision");
  assert.equal(objectFor("Filter rows list"), "collection");
  assert.equal(objectFor("Handle HTTP request"), "message");
  assert.equal(objectFor("Connect parts and components"), "system");
  assert.equal(objectFor("helper_function"), "source");
});

test("GuidedJourney decouples onVisit ref, clamps restored index, shows progress, excerpt, and reset", () => {
  assert.match(journeySource, /onVisitRef = useRef\(onVisit\)/);
  assert.match(journeySource, /Math\.min\(restored, maxIndex\)/);
  assert.match(journeySource, /Stop \{cursor \+ 1\} of \{steps\.length\}/);
  assert.match(journeySource, /incompleteCount > 0/);
  assert.match(journeySource, /className="fg-journey-excerpt"/);
  assert.match(journeySource, /Reset journey/);
  assert.match(
    journeySource,
    /onDepthChange\?:\s*\(depth:\s*Depth\)\s*=>\s*void/,
  );
});

test("LessonMap supports ArrowLeft/ArrowRight navigation and respects prefers-reduced-motion", () => {
  assert.match(sceneSource, /prefers-reduced-motion: reduce/);
  assert.match(sceneSource, /!playing \|\| prefersReducedMotion/);
  assert.match(sceneSource, /allowPlayback && !prefersReducedMotion/);
  assert.match(sceneSource, /event\.key === "ArrowRight"/);
  assert.match(sceneSource, /event\.key === "ArrowLeft"/);
});

test("code-guide syncs GuidedJourney depth to PersonalTeacher and passes symbol titles and excerpt", () => {
  assert.match(codeGuideSource, /onDepthChange=\{setJourneyDepth\}/);
  assert.match(codeGuideSource, /explanation=\{selectedStop\[journeyDepth\]\}/);
  assert.match(codeGuideSource, /excerpt:\s*source\?\.content/);
  assert.match(codeGuideSource, /source\?\.symbol_name/);
  assert.match(codeGuideSource, /scrollIntoView\(\{\s*behavior:\s*"smooth"/);
});

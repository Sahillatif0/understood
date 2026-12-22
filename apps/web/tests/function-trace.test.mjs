import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const panelSource = readFileSync(
  new URL("../app/search-panel.tsx", import.meta.url),
  "utf8",
);
const traceCss = readFileSync(
  new URL("../app/function-trace.css", import.meta.url),
  "utf8",
);

test("traceStepKind classifies storage, decision, and generic steps", () => {
  const match = panelSource.match(
    /function traceStepKind\(excerpt: string\): \{[\s\S]*?\} \{([\s\S]*?)\n\}/,
  );
  assert.ok(match, "traceStepKind helper should exist in search-panel.tsx");
  const traceStepKind = new Function("excerpt", match[1]);
  assert.deepEqual(traceStepKind('db.execute("INSERT INTO post")'), {
    key: "storage",
    label: "Write",
  });
  assert.deepEqual(traceStepKind('if request.method == "POST":'), {
    key: "decision",
    label: "Check",
  });
  assert.deepEqual(traceStepKind("title = request.form['title']"), {
    key: "step",
    label: "Step",
  });
});

test("FunctionTrace uses 2-pane Step Inspector and preserves required labels", () => {
  assert.match(panelSource, /aria-label="Follow the implementation"/);
  assert.match(panelSource, /className="function-trace__progress"/);
  assert.match(panelSource, /className="function-trace__landmarks"/);
  assert.match(panelSource, /className="function-trace__stage"/);
  assert.match(panelSource, /className="function-trace__outline"/);
  assert.match(panelSource, /className="function-trace__mobile-outline"/);
  assert.match(panelSource, /Show indexed source/);
  assert.match(panelSource, /ArrowDown/);
  assert.match(panelSource, /ArrowUp/);
  assert.doesNotMatch(panelSource, /function TraceStepIcon/);
});

test("function-trace.css supports light/dark theme tokens and mobile breakpoint", () => {
  assert.match(traceCss, /\[data-theme="dark"\] \.function-trace/);
  assert.match(traceCss, /@media \(max-width: 820px\)/);
  assert.match(traceCss, /@media \(prefers-reduced-motion: reduce\)/);
  assert.doesNotMatch(traceCss, /float:\s*right/);
});

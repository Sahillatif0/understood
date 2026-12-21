import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

// Transpile learning-concept-map.tsx for Node testing with lightweight React/query stubs.
const source = readFileSync(
  new URL("../app/learning-concept-map.tsx", import.meta.url),
  "utf8",
);
const { outputText } = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
    jsx: ts.JsxEmit.ReactJSX,
  },
});

const testSafeOutput = outputText
  .replace(/import\s+[^;]+;\s*/g, "")
  .replace(/import\s+["'][^"']+["'];\s*/g, "");

const harness = `
let __queryResult = { isPending: false, error: null, data: null };
let __states = [];
let __stateIdx = 0;
let __idCounter = 0;

export function __setQueryResult(value) {
  __queryResult = value;
}
export function __resetRender(initialStates = []) {
  __states = initialStates.map((v) => v);
  __stateIdx = 0;
  __idCounter = 0;
}
export function __getStates() {
  return __states;
}

const useQuery = () => __queryResult;
const useCallback = (fn) => fn;
const useEffect = () => {};
const useId = () => \`cmap-id-\${++__idCounter}\`;
const useMemo = (fn) => fn();
const useRef = (initial) => ({ current: initial });
const useState = (initial) => {
  const idx = __stateIdx++;
  if (!(idx in __states)) {
    __states[idx] = typeof initial === "function" ? initial() : initial;
  }
  const setState = (next) => {
    __states[idx] = typeof next === "function" ? next(__states[idx]) : next;
  };
  return [__states[idx], setState];
};
const api = async () => ({ nodes: [], edges: [], related: [] });
const _jsx = (type, props) => ({ type, props: props ?? {} });
const _jsxs = _jsx;
const _Fragment = Symbol("Fragment");
`;

const dataUrl = `data:text/javascript;base64,${Buffer.from(harness + testSafeOutput).toString("base64")}`;
const {
  LearningConceptMap,
  buildConceptMapModel,
  formatDueDate,
  formatMasteryLabel,
  isConceptAvailable,
  matchesConceptFilter,
  __getStates,
  __resetRender,
  __setQueryResult,
} = await import(dataUrl);

function collectElements(node, predicate, out = []) {
  if (!node || typeof node !== "object") return out;
  if (Array.isArray(node)) {
    for (const child of node) collectElements(child, predicate, out);
    return out;
  }
  if (predicate(node)) out.push(node);
  const children = node.props?.children;
  if (children !== undefined) collectElements(children, predicate, out);
  return out;
}

function collectText(node) {
  if (node == null || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(collectText).join(" ");
  if (typeof node === "object" && node.props?.children !== undefined) {
    return collectText(node.props.children);
  }
  return "";
}

function makeNode(overrides) {
  return {
    id: overrides.id,
    name: overrides.name ?? overrides.id,
    description: overrides.description ?? "",
    category: overrides.category ?? "core",
    detected: overrides.detected ?? true,
    mastery: overrides.mastery ?? "unassessed",
    attempts: overrides.attempts ?? 0,
    due_at: overrides.due_at ?? null,
  };
}

test("formatMasteryLabel and formatDueDate handle known, unknown, and invalid values", () => {
  assert.equal(formatMasteryLabel("unassessed"), "Not practiced yet");
  assert.equal(formatMasteryLabel("learning"), "Learning");
  assert.equal(formatMasteryLabel("practicing"), "Practicing");
  assert.equal(
    formatMasteryLabel("demonstrated"),
    "Demonstrated in an exercise",
  );
  assert.equal(formatMasteryLabel("retention_review_due"), "Review due");
  assert.equal(formatMasteryLabel("custom_progress"), "custom progress");

  assert.equal(formatDueDate(null), null);
  assert.equal(formatDueDate("not-a-date"), null);
  const formatted = formatDueDate("2026-12-25T00:00:00Z");
  assert.equal(typeof formatted, "string");
  assert.ok(formatted.length > 0);
});

test("isConceptAvailable respects detected flag and optional indexedConceptIds", () => {
  assert.equal(isConceptAvailable({ id: "async", detected: true }), true);
  assert.equal(isConceptAvailable({ id: "functions", detected: false }), false);
  assert.equal(
    isConceptAvailable(
      { id: "functions", detected: false },
      new Set(["functions"]),
    ),
    false,
  );
  assert.equal(
    isConceptAvailable(
      { id: "async", detected: true },
      new Set(["decorators"]),
    ),
    false,
  );
  assert.equal(
    isConceptAvailable({ id: "async", detected: true }, new Set(["async"])),
    true,
  );
});

test("buildConceptMapModel deduplicates prerequisite and related edges and prioritizes prerequisites", () => {
  const data = {
    nodes: [
      makeNode({
        id: "async",
        name: "Async/Await",
        detected: true,
        mastery: "demonstrated",
        attempts: 2,
      }),
      makeNode({
        id: "functions",
        name: "Functions",
        detected: false,
        mastery: "unassessed",
      }),
      makeNode({
        id: "decorators",
        name: "Decorators",
        detected: true,
        mastery: "retention_review_due",
        attempts: 1,
      }),
      makeNode({ id: "generators", name: "Generators", detected: true }),
    ],
    edges: [
      { concept_id: "async", prerequisite_id: "functions" },
      { concept_id: "async", prerequisite_id: "functions" }, // duplicate
      { concept_id: "async", prerequisite_id: "async" }, // self-edge
      { concept_id: "async", prerequisite_id: "nonexistent" }, // unknown target
      { concept_id: "generators", prerequisite_id: "functions" },
    ],
    related: [
      { source: "decorators", target: "async" },
      { source: "async", target: "decorators" }, // reversed duplicate
      { source: "async", target: "functions" }, // overlaps prereq
      { source: "functions", target: "async" }, // overlaps prereq reversed
      { source: "decorators", target: "decorators" }, // self-edge
      { source: "decorators", target: "missing" }, // unknown node
    ],
  };

  const model = buildConceptMapModel(data);
  assert.equal(model.counts.total, 4);
  assert.equal(model.counts.detected, 3);
  assert.equal(model.counts.unavailable, 1);
  assert.equal(model.counts.review, 1);
  assert.equal(model.counts.prerequisiteEdges, 2);
  assert.equal(model.counts.relatedEdges, 1);

  assert.equal(model.byId.get("functions").layer, 0);
  assert.equal(model.byId.get("functions").available, false);
  assert.equal(model.byId.get("decorators").layer, 0);
  assert.equal(model.byId.get("async").layer, 1);
  assert.equal(model.byId.get("generators").layer, 1);

  assert.deepEqual(model.byId.get("async").prerequisites, ["functions"]);
  assert.deepEqual(model.byId.get("functions").dependents, [
    "async",
    "generators",
  ]);
  assert.deepEqual(model.byId.get("async").related, ["decorators"]);
  assert.deepEqual(model.byId.get("decorators").related, ["async"]);
});

test("buildConceptMapModel computes max depth for diamond prerequisite graphs", () => {
  const model = buildConceptMapModel({
    nodes: [
      makeNode({ id: "root", name: "Root" }),
      makeNode({ id: "mid", name: "Mid" }),
      makeNode({ id: "leaf", name: "Leaf" }),
    ],
    edges: [
      { concept_id: "mid", prerequisite_id: "root" },
      { concept_id: "leaf", prerequisite_id: "root" },
      { concept_id: "leaf", prerequisite_id: "mid" },
    ],
    related: [],
  });

  assert.equal(model.byId.get("root").layer, 0);
  assert.equal(model.byId.get("mid").layer, 1);
  assert.equal(model.byId.get("leaf").layer, 2);
  assert.equal(model.layers.length, 3);
});

test("buildConceptMapModel handles prerequisite cycles without throwing", () => {
  const twoCycle = buildConceptMapModel({
    nodes: [makeNode({ id: "a", name: "A" }), makeNode({ id: "b", name: "B" })],
    edges: [
      { concept_id: "a", prerequisite_id: "b" },
      { concept_id: "b", prerequisite_id: "a" },
    ],
    related: [],
  });
  assert.equal(twoCycle.nodes.length, 2);
  assert.equal(twoCycle.counts.prerequisiteEdges, 2);
  assert.ok(Number.isFinite(twoCycle.byId.get("a").layer));
  assert.ok(Number.isFinite(twoCycle.byId.get("b").layer));

  const threeCycle = buildConceptMapModel({
    nodes: [
      makeNode({ id: "a", name: "A" }),
      makeNode({ id: "b", name: "B" }),
      makeNode({ id: "c", name: "C" }),
      makeNode({ id: "d", name: "D" }),
    ],
    edges: [
      { concept_id: "b", prerequisite_id: "a" },
      { concept_id: "c", prerequisite_id: "b" },
      { concept_id: "a", prerequisite_id: "c" },
      { concept_id: "d", prerequisite_id: "a" },
    ],
    related: [],
  });
  assert.equal(threeCycle.nodes.length, 4);
  assert.equal(threeCycle.counts.prerequisiteEdges, 4);
  assert.ok(threeCycle.layers.length >= 1);
  assert.ok(threeCycle.byId.get("d").layer >= 1);
});

test("matchesConceptFilter filters detected, unavailable, and review-due concepts", () => {
  const model = buildConceptMapModel(
    {
      nodes: [
        makeNode({
          id: "det",
          name: "Detected",
          detected: true,
          mastery: "learning",
        }),
        makeNode({
          id: "unidx",
          name: "Unindexed",
          detected: true,
          mastery: "unassessed",
        }),
        makeNode({
          id: "unavail",
          name: "Unavailable",
          detected: false,
          mastery: "unassessed",
        }),
        makeNode({
          id: "rev",
          name: "Review",
          detected: true,
          mastery: "retention_review_due",
        }),
      ],
      edges: [],
      related: [],
    },
    ["det", "rev"],
  );

  assert.equal(model.counts.detected, 2);
  assert.equal(model.counts.unavailable, 2);
  assert.equal(matchesConceptFilter(model.byId.get("det"), "all"), true);
  assert.equal(matchesConceptFilter(model.byId.get("det"), "detected"), true);
  assert.equal(
    matchesConceptFilter(model.byId.get("unidx"), "unavailable"),
    true,
  );
  assert.equal(
    matchesConceptFilter(model.byId.get("unavail"), "unavailable"),
    true,
  );
  assert.equal(matchesConceptFilter(model.byId.get("rev"), "review"), true);
  assert.equal(matchesConceptFilter(model.byId.get("det"), "review"), false);
});

test("LearningConceptMap renders loading, error, and empty states accessibly", () => {
  __setQueryResult({ isPending: true, error: null, data: undefined });
  __resetRender();
  const loadingTree = LearningConceptMap({ base: "/api/v1", choose: () => {} });
  const statuses = collectElements(
    loadingTree,
    (el) => el.props?.role === "status",
  );
  assert.equal(statuses.length, 1);

  __setQueryResult({
    isPending: false,
    error: new Error("boom"),
    data: undefined,
  });
  __resetRender();
  const errorTree = LearningConceptMap({ base: "/api/v1", choose: () => {} });
  const alerts = collectElements(errorTree, (el) => el.props?.role === "alert");
  assert.equal(alerts.length, 1);
  assert.match(collectText(alerts[0]), /boom/);

  __setQueryResult({
    isPending: false,
    error: null,
    data: { nodes: [], edges: [], related: [] },
  });
  __resetRender();
  const emptyTree = LearningConceptMap({ base: "/api/v1", choose: () => {} });
  assert.match(collectText(emptyTree), /No concepts are indexed/);
});

test("LearningConceptMap distinguishes detected vs unavailable actions, non-execution copy, and keyboard navigation", () => {
  const chosen = [];
  const data = {
    nodes: [
      makeNode({ id: "functions", name: "Functions", detected: false }),
      makeNode({ id: "decorators", name: "Decorators", detected: true }),
      makeNode({ id: "async", name: "Async/Await", detected: true }),
    ],
    edges: [{ concept_id: "async", prerequisite_id: "functions" }],
    related: [{ source: "decorators", target: "async" }],
  };

  // Start with "async" selected (state indices: 0=filter, 1=selectedId, 2=svgSize, 3=connectors)
  __setQueryResult({ isPending: false, error: null, data });
  __resetRender(["all", "async", { width: 0, height: 0 }, []]);
  const tree = LearningConceptMap({
    base: "/api/v1",
    choose: (focus) => chosen.push(focus),
  });

  const text = collectText(tree);
  assert.match(text, /Inferred co-occurrence/);
  assert.match(text, /does not imply runtime execution order/i);

  const openButtons = collectElements(
    tree,
    (el) => el.type === "button" && collectText(el).trim() === "Open lesson",
  );
  assert.equal(openButtons.length, 1);
  openButtons[0].props.onClick();
  assert.deepEqual(chosen, [{ id: "async" }]);

  // Verify keyboard navigation order: layer 0 ["decorators", "functions"], layer 1 ["async"]
  const nodeButtons = collectElements(
    tree,
    (el) =>
      el.type === "button" &&
      typeof el.props?.className === "string" &&
      el.props.className.includes("learn-cmap-node"),
  );
  assert.equal(nodeButtons.length, 3);
  const asyncBtn = nodeButtons[2];
  assert.equal(asyncBtn.props.tabIndex, 0);
  assert.equal(nodeButtons[0].props.tabIndex, -1);

  const dispatchKey = (btn, key) => {
    let prevented = false;
    btn.props.onKeyDown({
      key,
      preventDefault: () => {
        prevented = true;
      },
    });
    assert.equal(prevented, true);
    return __getStates()[1];
  };

  // ArrowRight wraps from last ("async") to first ("decorators")
  assert.equal(dispatchKey(asyncBtn, "ArrowRight"), "decorators");
  // ArrowDown wraps from last ("async") to first ("decorators")
  assert.equal(dispatchKey(asyncBtn, "ArrowDown"), "decorators");
  // ArrowLeft moves from "async" to "functions"
  assert.equal(dispatchKey(asyncBtn, "ArrowLeft"), "functions");
  // ArrowUp moves from "decorators" (index 0) wrapping to "async" (last)
  assert.equal(dispatchKey(nodeButtons[0], "ArrowUp"), "async");
  // Home / End
  assert.equal(dispatchKey(asyncBtn, "Home"), "decorators");
  assert.equal(dispatchKey(nodeButtons[0], "End"), "async");
  // Escape clears selection
  assert.equal(dispatchKey(asyncBtn, "Escape"), null);

  // Unavailable prerequisite does not expose an Open lesson button
  __resetRender(["all", "functions", { width: 0, height: 0 }, []]);
  const unavailableTree = LearningConceptMap({
    base: "/api/v1",
    choose: (focus) => chosen.push(focus),
  });
  const unavailableOpenButtons = collectElements(
    unavailableTree,
    (el) => el.type === "button" && collectText(el).trim() === "Open lesson",
  );
  assert.equal(unavailableOpenButtons.length, 0);
  assert.match(
    collectText(unavailableTree),
    /snapshot-grounded lesson is unavailable/i,
  );
});

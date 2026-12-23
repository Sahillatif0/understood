import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  buildLessonEvidenceModel,
  classifyEvidenceTopic,
} from "../app/lesson-evidence-visual-logic.ts";

const componentSource = readFileSync(
  new URL("../app/lesson-evidence-visual.tsx", import.meta.url),
  "utf8",
);
const lessonSource = readFileSync(
  new URL("../app/contextual-lesson.tsx", import.meta.url),
  "utf8",
);
const stylesSource = readFileSync(
  new URL("../app/lesson-evidence-visual.css", import.meta.url),
  "utf8",
);

test("returns undefined when a lesson has no evidence", () => {
  const model = buildLessonEvidenceModel({
    conceptId: "comprehensions",
    conceptName: "Comprehensions",
    evidence: [],
    mode: "indexed",
  });
  assert.equal(model, undefined);
});

test("classifies topic-specific framing accurately with general fallback", () => {
  assert.equal(
    classifyEvidenceTopic("comprehensions", "List comprehensions"),
    "data-transform",
  );
  assert.equal(
    classifyEvidenceTopic("async-await", "Async workflows"),
    "async-io",
  );
  assert.equal(
    classifyEvidenceTopic("error-handling", "Exceptions"),
    "error-handling",
  );
  assert.equal(
    classifyEvidenceTopic("react-state", "Component state"),
    "state",
  );
  assert.equal(
    classifyEvidenceTopic("http-routes", "API endpoints"),
    "routing-api",
  );
  assert.equal(
    classifyEvidenceTopic("schemas", "TypeScript interfaces"),
    "types-schema",
  );
  assert.equal(classifyEvidenceTopic("unit-tests", "Fixtures"), "testing");
  assert.equal(
    classifyEvidenceTopic("custom-concept", "Domain abstraction"),
    "general",
  );
});

test("deduplicates evidence IDs, groups by file in appearance order, and avoids sequence claims", () => {
  const model = buildLessonEvidenceModel({
    conceptId: "http-routes",
    conceptName: "API endpoints",
    mode: "outline",
    evidence: [
      {
        id: "ev-b",
        path: "src/b.py",
        start_line: 10,
        end_line: 20,
        observation: "Second file excerpt shown first.",
        content: "def b(): pass",
      },
      {
        id: "ev-a",
        path: "src/a.py",
        start_line: 4,
        end_line: 4,
        observation: "Single-line excerpt in another file.",
        content: "x = 1",
      },
      {
        id: "ev-b",
        path: "src/b.py",
        start_line: 10,
        end_line: 20,
        observation: "Duplicate id should be ignored.",
      },
      {
        id: "ev-b2",
        path: "src/b.py",
        start_line: 30,
        end_line: 42,
        observation: "Another excerpt in b.py.",
        partial: true,
      },
    ],
  });

  assert.ok(model);
  assert.equal(model.excerptCount, 3);
  assert.equal(model.fileCount, 2);
  assert.deepEqual(
    model.fileGroups.map((group) => group.path),
    ["src/b.py", "src/a.py"],
  );
  assert.equal(model.fileGroups[0].nodes.length, 2);
  assert.equal(model.fileGroups[0].partialCount, 1);
  assert.equal(model.nodes[1].lineSpanLabel, "line 4");
  assert.equal(model.nodes[0].lineSpanLabel, "lines 10\u201320");
  assert.match(model.boundaryNote, /does not imply execution sequence/i);
});

test("uses single-excerpt boundary note when only one excerpt exists", () => {
  const model = buildLessonEvidenceModel({
    conceptId: "guards",
    conceptName: "Guard clauses",
    mode: "indexed",
    evidence: [
      {
        id: "only-1",
        path: "src/check.py",
        start_line: 5,
        end_line: 9,
        observation: "Checks precondition.",
      },
    ],
  });
  assert.ok(model);
  assert.match(model.boundaryNote, /Single source excerpt/i);
  assert.match(model.boundaryNote, /not inferred/i);
});

test("selects focus node by path and line range, falling back safely", () => {
  const evidence = [
    {
      id: "ev-1",
      path: "src/app.py",
      start_line: 1,
      end_line: 10,
      observation: "First block",
    },
    {
      id: "ev-2",
      path: "src/app.py",
      start_line: 20,
      end_line: 35,
      observation: "Second block",
    },
  ];

  const exact = buildLessonEvidenceModel({
    conceptId: "state",
    conceptName: "State",
    evidence,
    focusPath: "src/app.py",
    focusLine: 25,
    mode: "indexed",
  });
  assert.equal(exact?.defaultSelectedId, "ev-2");
  assert.equal(exact?.nodes[1].isFocus, true);
  assert.equal(exact?.nodes[0].isFocus, false);

  const fallbackSameFile = buildLessonEvidenceModel({
    conceptId: "state",
    conceptName: "State",
    evidence,
    focusPath: "src/app.py",
    focusLine: 99,
    mode: "indexed",
  });
  assert.equal(fallbackSameFile?.defaultSelectedId, "ev-1");
  assert.equal(fallbackSameFile?.nodes[0].isFocus, true);
});

test("links only real evidence IDs and tracks partial and missing citations honestly", () => {
  const model = buildLessonEvidenceModel({
    conceptId: "comprehensions",
    conceptName: "Comprehensions",
    mode: "generated",
    evidence: [
      {
        id: "ev-1",
        path: "src/filter.py",
        start_line: 12,
        end_line: 18,
        observation: "Filters active items.",
        content: "[x for x in items if x.active]",
        partial: true,
      },
      {
        id: "ev-2",
        path: "src/other.py",
        start_line: 3,
        end_line: 8,
        observation: "Not referenced by generated observations.",
        content: "def helper(): return []",
      },
    ],
    observations: [
      {
        text: "Active items are collected via a comprehension.",
        evidence_ids: ["ev-1", "missing-id", "ev-1"],
      },
      {
        text: "   ",
        evidence_ids: ["ev-2"],
      },
    ],
  });

  assert.ok(model);
  assert.equal(model.hasPartialEvidence, true);
  assert.equal(model.partialCount, 1);
  assert.equal(model.observationCount, 1);
  assert.deepEqual(model.observations[0].evidenceIds, ["ev-1"]);
  assert.deepEqual(model.observations[0].missingEvidenceIds, ["missing-id"]);
  assert.equal(model.observations[0].hasPartialEvidence, true);
  assert.deepEqual(model.nodes[0].linkedObservationIndices, [0]);
  assert.deepEqual(model.nodes[1].linkedObservationIndices, []);
  assert.deepEqual(model.unlinkedNodeIds, ["ev-2"]);
});

test("lessonKey changes when lesson, focus, mode, or evidence changes", () => {
  const base = buildLessonEvidenceModel({
    conceptId: "state",
    conceptName: "State",
    focusPath: "src/a.tsx",
    focusLine: 10,
    mode: "outline",
    evidence: [
      {
        id: "e1",
        path: "src/a.tsx",
        start_line: 1,
        end_line: 20,
        observation: "A",
      },
    ],
  });
  const otherConcept = buildLessonEvidenceModel({
    conceptId: "async",
    conceptName: "Async",
    focusPath: "src/a.tsx",
    focusLine: 10,
    mode: "outline",
    evidence: [
      {
        id: "e1",
        path: "src/a.tsx",
        start_line: 1,
        end_line: 20,
        observation: "A",
      },
    ],
  });
  const otherFocus = buildLessonEvidenceModel({
    conceptId: "state",
    conceptName: "State",
    focusPath: "src/a.tsx",
    focusLine: 12,
    mode: "outline",
    evidence: [
      {
        id: "e1",
        path: "src/a.tsx",
        start_line: 1,
        end_line: 20,
        observation: "A",
      },
    ],
  });
  const otherMode = buildLessonEvidenceModel({
    conceptId: "state",
    conceptName: "State",
    focusPath: "src/a.tsx",
    focusLine: 10,
    mode: "generated",
    evidence: [
      {
        id: "e1",
        path: "src/a.tsx",
        start_line: 1,
        end_line: 20,
        observation: "A",
      },
    ],
  });

  assert.notEqual(base?.lessonKey, otherConcept?.lessonKey);
  assert.notEqual(base?.lessonKey, otherFocus?.lessonKey);
  assert.notEqual(base?.lessonKey, otherMode?.lessonKey);
});

test("component resets selection on lesson change, keeps citations clickable, and meets accessibility basics", () => {
  assert.match(componentSource, /if \(trackedKey !== currentKey\)/);
  assert.match(
    componentSource,
    /setSelectedNodeId\(model\?\.defaultSelectedId\)/,
  );
  assert.match(componentSource, /setSelectedObservationIndex\(undefined\)/);
  assert.match(componentSource, /setFilter\("all"\)/);
  assert.match(componentSource, /aria-labelledby=\{headingId\}/);
  assert.match(componentSource, /aria-describedby=\{boundaryId\}/);
  assert.match(componentSource, /aria-pressed=\{isSelected\}/);
  assert.match(componentSource, /className="lesson-citation"/);
  assert.match(
    componentSource,
    /onOpen\(selectedNode\.path, selectedNode\.startLine\)/,
  );
  assert.match(componentSource, /Partial excerpt:/);
  assert.match(componentSource, /unavailable citation/);
  assert.match(stylesSource, /prefers-reduced-motion:\s*reduce/);
  assert.match(stylesSource, /@media \(max-width: 820px\)/);

  assert.match(
    lessonSource,
    /<LessonEvidenceVisual\s+key=\{evidenceVisualModel\.lessonKey\}\s+model=\{evidenceVisualModel\}\s+onOpen=\{open\}\s*\/>/,
  );
});

test("provides clearly labeled, concept-sensitive general examples without claiming project execution", () => {
  const topics = [
    ["comprehensions", "List comprehensions", /Sample result: \[2, 4\]/],
    ["guards", "Guard clauses", /Sample branch:/],
    ["async-await", "Async workflows", /Sample state:/],
    ["error-handling", "Exceptions", /Sample outcome:/],
    ["react-state", "Component state", /Sample view:/],
    ["http-routes", "API endpoints", /Sample response:/],
    ["schemas", "TypeScript interfaces", /Sample check:/],
    ["unit-tests", "Fixtures", /Sample result: pass/],
    ["custom-concept", "Domain abstraction", /Reading tip:/],
  ];

  for (const [id, name, outcomePattern] of topics) {
    const model = buildLessonEvidenceModel({
      conceptId: id,
      conceptName: name,
      mode: "outline",
      evidence: [
        {
          id: `ev-${id}`,
          path: "src/sample.py",
          start_line: 1,
          end_line: 5,
          observation: "Observed snippet.",
        },
      ],
    });
    assert.ok(model);
    assert.equal(model.generalExample.badge, "General example");
    assert.match(model.generalExample.disclaimer, /not executed from/i);
    assert.ok(model.generalExample.options.length >= 3);
    assert.ok(
      model.generalExample.options.some(
        (opt) => opt.id === model.generalExample.defaultOptionId,
      ),
    );
    assert.match(model.generalExample.options[0].outcome, outcomePattern);
  }

  assert.match(componentSource, /className="fg-ev-example"/);
  assert.match(
    componentSource,
    /setExampleOptionId\(model\?\.generalExample\.defaultOptionId\)/,
  );
  assert.match(componentSource, /Reset example/);
  assert.match(stylesSource, /\.fg-ev-example-options/);
});

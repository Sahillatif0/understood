import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  buildExecutionFactPractice,
  executionFactKey,
  formatExecutionFactCitation,
  parseExecutionFact,
  selectLessonExecutionFact,
} from "../app/execution-fact-logic.ts";

function makeCompFact(overrides = {}) {
  return {
    kind: "comprehension_filter",
    language: "python",
    concept_id: "comprehensions",
    path: "src/filters.py",
    start_line: 10,
    end_line: 10,
    expression: '[item for item in items if item["active"]]',
    enclosing_scope: "active_items",
    evidence_id: "ev-1",
    assumptions: [
      {
        id: "pure_iterable",
        description:
          "Assumes 'items' is an iterable producing values without side effects.",
      },
      {
        id: "no_side_effects",
        description:
          "Static AST fact only; does not execute repository code or verify runtime types or exceptions.",
      },
    ],
    data: {
      collection: "items",
      target: "item",
      output_expression: "item",
      output_access: { kind: "name" },
      predicate_expression: 'item["active"]',
      predicate_kind: "subscript",
      access: { kind: "subscript", key: "active" },
      negated: false,
      operator: null,
      literal_value: null,
    },
    ...overrides,
  };
}

function makeSumFact(overrides = {}) {
  return {
    kind: "sum_return",
    language: "python",
    concept_id: "functions",
    path: "src/totals.py",
    start_line: 4,
    end_line: 4,
    expression: "return sum(scores, 10)",
    enclosing_scope: "total_score",
    evidence_id: "ev-sum-1",
    assumptions: [
      {
        id: "builtin_sum",
        description:
          "Assumes 'sum' refers to Python's built-in sum() function.",
      },
      {
        id: "no_side_effects",
        description: "Static AST fact only; does not execute repository code.",
      },
    ],
    data: {
      function_name: "total_score",
      parameters: ["scores"],
      argument_expression: "scores",
      start_value: 10,
      iterable: "scores",
      target: null,
      value_expression: "scores",
      predicate_expression: null,
      access: { kind: "name" },
    },
    ...overrides,
  };
}

test("parses valid comprehension_filter and builds accurate truthy/negated predictions", () => {
  const positive = buildExecutionFactPractice(makeCompFact());
  assert.equal(positive?.kind, "comprehension_filter");
  assert.equal(positive.citationLabel, "src/filters.py:10");
  assert.equal(positive.scenarios.length, 2);
  assert.equal(positive.scenarios[0].correctId, "kept");
  assert.equal(positive.scenarios[1].correctId, "excluded");
  assert.match(positive.boundaryNote, /never executes repository code/i);

  const negated = buildExecutionFactPractice(
    makeCompFact({
      expression: "[u for u in users if not u.disabled]",
      data: {
        collection: "users",
        target: "u",
        output_expression: "u",
        output_access: { kind: "name" },
        predicate_expression: "not u.disabled",
        predicate_kind: "attribute",
        access: { kind: "attribute", field: "disabled" },
        negated: true,
        operator: null,
        literal_value: null,
      },
    }),
  );
  assert.equal(negated?.kind, "comprehension_filter");
  assert.equal(negated.scenarios[0].correctId, "excluded");
  assert.equal(negated.scenarios[1].correctId, "kept");
  assert.match(negated.hint, /not/i);
});

test("supports comprehension_filter comparison predicates for numeric, string, bool, and None", () => {
  const numeric = buildExecutionFactPractice(
    makeCompFact({
      expression: "[n for n in nums if n >= 5]",
      data: {
        collection: "nums",
        target: "n",
        output_expression: "n",
        output_access: { kind: "name" },
        predicate_expression: "n >= 5",
        predicate_kind: "comparison",
        access: { kind: "name" },
        negated: false,
        operator: ">=",
        literal_value: 5,
      },
    }),
  );
  assert.equal(numeric?.kind, "comprehension_filter");
  assert.deepEqual(
    numeric.scenarios.map((s) => s.correctId),
    ["excluded", "kept", "kept"],
  );

  const strEq = buildExecutionFactPractice(
    makeCompFact({
      expression: '[row for row in rows if row["status"] == "open"]',
      data: {
        collection: "rows",
        target: "row",
        output_expression: 'row["id"]',
        output_access: { kind: "subscript", key: "id" },
        predicate_expression: 'row["status"] == "open"',
        predicate_kind: "comparison",
        access: { kind: "subscript", key: "status" },
        negated: false,
        operator: "==",
        literal_value: "open",
      },
    }),
  );
  assert.equal(strEq?.kind, "comprehension_filter");
  assert.deepEqual(
    strEq.scenarios.map((s) => s.correctId),
    ["kept", "excluded"],
  );

  const noneNeq = buildExecutionFactPractice(
    makeCompFact({
      expression: "[x for x in vals if x != None]",
      data: {
        collection: "vals",
        target: "x",
        output_expression: "x",
        output_access: { kind: "name" },
        predicate_expression: "x != None",
        predicate_kind: "comparison",
        access: { kind: "name" },
        negated: false,
        operator: "!=",
        literal_value: null,
      },
    }),
  );
  assert.equal(noneNeq?.kind, "comprehension_filter");
  assert.deepEqual(
    noneNeq.scenarios.map((s) => s.correctId),
    ["excluded", "kept"],
  );
});

test("parses valid sum_return with custom start value and empty iterable case", () => {
  const model = buildExecutionFactPractice(makeSumFact());
  assert.equal(model?.kind, "sum_return");
  assert.equal(model.citationLabel, "src/totals.py:4");
  assert.equal(model.scenarios.length, 3);
  assert.equal(model.scenarios[0].correctId, "17"); // 10 + 2 + 5
  assert.equal(model.scenarios[1].correctId, "18"); // 10 + 1 + 4 + 3
  assert.equal(model.scenarios[2].correctId, "10"); // empty -> start_value
  assert.match(model.hint, /start value of 10/i);

  const attrSum = buildExecutionFactPractice(
    makeSumFact({
      expression: "return sum(x.amount for x in orders)",
      data: {
        function_name: "total_score",
        parameters: ["orders"],
        argument_expression: "x.amount for x in orders",
        start_value: 0,
        iterable: "orders",
        target: "x",
        value_expression: "x.amount",
        predicate_expression: null,
        access: { kind: "attribute", field: "amount" },
      },
    }),
  );
  assert.equal(attrSum?.kind, "sum_return");
  assert.equal(attrSum.scenarios[0].correctId, "7");
  assert.equal(attrSum.scenarios[2].correctId, "0");
  assert.match(attrSum.scenarios[0].itemsLabel, /item\(amount=2\)/);
});

test("practice avoids lossy numeric grading", () => {
  const sum = makeSumFact();
  for (const value of [0.0000001, 0.1, Number.MAX_SAFE_INTEGER, 1e100]) {
    assert.equal(
      buildExecutionFactPractice({
        ...sum,
        data: { ...sum.data, start_value: value },
      }),
      undefined,
    );
  }
  const comp = makeCompFact();
  const comparison = {
    ...comp.data,
    predicate_kind: "comparison",
    operator: ">=",
    literal_value: 0.0000001,
    predicate_expression: 'item["active"] >= 0.0000001',
  };
  const model = buildExecutionFactPractice({ ...comp, data: comparison });
  assert.equal(model?.kind, "comprehension_filter");
  assert.equal(model.samples[1].predicateValue, 0.0000001);
  assert.match(model.scenarios[1].trace[1].value, /1e-7/);
  assert.equal(
    buildExecutionFactPractice({
      ...comp,
      data: { ...comparison, literal_value: Number.MAX_SAFE_INTEGER },
    }),
    undefined,
  );
  assert.equal(
    buildExecutionFactPractice({
      ...comp,
      data: { ...comparison, literal_value: 9007199254740992 },
    }),
    undefined,
  );
});

test("fails closed for unsupported, malformed, or ungrounded execution_fact shapes", () => {
  assert.equal(parseExecutionFact(null), undefined);
  assert.equal(parseExecutionFact({}), undefined);
  assert.equal(
    parseExecutionFact(makeCompFact({ kind: "regex_match" })),
    undefined,
  );
  assert.equal(
    parseExecutionFact(makeCompFact({ language: "javascript" })),
    undefined,
  );
  assert.equal(
    parseExecutionFact(makeCompFact({ path: "src/filters.ts" })),
    undefined,
  );
  assert.equal(
    parseExecutionFact(makeCompFact({ start_line: 10, end_line: 5 })),
    undefined,
  );
  assert.equal(
    parseExecutionFact(makeCompFact({ assumptions: [] })),
    undefined,
  );
  assert.equal(
    parseExecutionFact(makeCompFact({ concept_id: "functions" })),
    undefined,
  );
  // Ordering comparison against None or bool is rejected.
  assert.equal(
    parseExecutionFact(
      makeCompFact({
        data: {
          ...makeCompFact().data,
          predicate_kind: "comparison",
          access: { kind: "name" },
          negated: false,
          operator: "<",
          literal_value: null,
        },
      }),
    ),
    undefined,
  );
  assert.equal(
    parseExecutionFact(
      makeCompFact({
        data: {
          ...makeCompFact().data,
          predicate_kind: "comparison",
          access: { kind: "name" },
          negated: false,
          operator: ">",
          literal_value: true,
        },
      }),
    ),
    undefined,
  );
  // sum_return with non-null predicate_expression lacks structured predicate fields -> reject.
  assert.equal(
    parseExecutionFact(
      makeSumFact({
        data: {
          ...makeSumFact().data,
          target: "x",
          predicate_expression: "x > 0",
        },
      }),
    ),
    undefined,
  );
  // Boolean, NaN, or Infinity start_value -> reject.
  assert.equal(
    parseExecutionFact(
      makeSumFact({ data: { ...makeSumFact().data, start_value: true } }),
    ),
    undefined,
  );
  assert.equal(
    parseExecutionFact(
      makeSumFact({ data: { ...makeSumFact().data, start_value: Number.NaN } }),
    ),
    undefined,
  );
  assert.equal(
    parseExecutionFact(
      makeSumFact({
        data: {
          ...makeSumFact().data,
          start_value: Number.POSITIVE_INFINITY,
        },
      }),
    ),
    undefined,
  );
  assert.equal(
    parseExecutionFact(
      makeSumFact({
        data: {
          ...makeSumFact().data,
          start_value: Number.NEGATIVE_INFINITY,
        },
      }),
    ),
    undefined,
  );
  // Non-finite comprehension literal_value -> reject.
  assert.equal(
    parseExecutionFact(
      makeCompFact({
        data: {
          ...makeCompFact().data,
          predicate_kind: "comparison",
          access: { kind: "name" },
          negated: false,
          operator: "<",
          literal_value: Number.POSITIVE_INFINITY,
        },
      }),
    ),
    undefined,
  );
  assert.equal(
    parseExecutionFact(
      makeCompFact({
        data: {
          ...makeCompFact().data,
          predicate_kind: "comparison",
          access: { kind: "name" },
          negated: false,
          operator: ">",
          literal_value: Number.NaN,
        },
      }),
    ),
    undefined,
  );
  // Enclosing scope mismatch for sum_return -> reject.
  assert.equal(
    parseExecutionFact(makeSumFact({ enclosing_scope: "other_fn" })),
    undefined,
  );
});

test("selectLessonExecutionFact enforces concept, focus path/line, and evidence id alignment", () => {
  const fact = makeCompFact({ start_line: 10, end_line: 12 });
  assert.ok(
    selectLessonExecutionFact(fact, {
      conceptId: "comprehensions",
      focusPath: "src/filters.py",
      focusLine: 11,
      evidenceIds: ["ev-1"],
    }),
  );
  assert.equal(
    selectLessonExecutionFact(fact, { conceptId: "functions" }),
    undefined,
  );
  assert.equal(
    selectLessonExecutionFact(fact, {
      conceptId: "comprehensions",
      focusPath: "src/other.py",
    }),
    undefined,
  );
  assert.equal(
    selectLessonExecutionFact(fact, {
      conceptId: "comprehensions",
      focusLine: 99,
    }),
    undefined,
  );
  assert.equal(
    selectLessonExecutionFact(fact, {
      conceptId: "comprehensions",
      evidenceIds: ["ev-other"],
    }),
    undefined,
  );
  assert.equal(
    formatExecutionFactCitation(parseExecutionFact(fact)),
    "src/filters.py:10-12",
  );
});

test("executionFactKey changes when fact, depth, or focus changes", () => {
  const parsed = parseExecutionFact(makeCompFact());
  const base = executionFactKey(parsed, { depth: "simple", focusLine: 10 });
  assert.notEqual(
    base,
    executionFactKey(parsed, { depth: "deep", focusLine: 10 }),
  );
  assert.notEqual(
    base,
    executionFactKey(parsed, { depth: "simple", focusLine: 11 }),
  );
  assert.notEqual(
    base,
    executionFactKey(
      parseExecutionFact(makeCompFact({ start_line: 20, end_line: 20 })),
      { depth: "simple", focusLine: 10 },
    ),
  );
});

function makeMembershipFact(overrides = {}) {
  return {
    kind: "membership_return",
    language: "python",
    concept_id: "functions",
    path: "src/roles.py",
    start_line: 4,
    end_line: 4,
    expression: 'return role in ("admin", "owner")',
    enclosing_scope: "is_privileged",
    evidence_id: "ev-mem-1",
    assumptions: [
      {
        id: "standard_equality",
        description: "Assumes standard Python equality and hashing.",
      },
    ],
    data: {
      function_name: "is_privileged",
      parameters: ["role"],
      target: "role",
      operator: "in",
      negated: false,
      container_kind: "tuple",
      values: ["admin", "owner"],
    },
    ...overrides,
  };
}

test("parses valid membership_return for in and not in with tuple/list/set", () => {
  const inModel = buildExecutionFactPractice(makeMembershipFact());
  assert.ok(inModel);
  assert.equal(inModel.kind, "membership_return");
  assert.equal(inModel.scenarios.length, 2);
  assert.equal(inModel.scenarios[0].correctId, "True");
  assert.equal(inModel.scenarios[1].correctId, "False");
  assert.equal(inModel.scenarios[0].trace[1].value, '("admin", "owner")');

  const notInModel = buildExecutionFactPractice(
    makeMembershipFact({
      expression: "return code not in (404,)",
      data: {
        ...makeMembershipFact().data,
        target: "code",
        operator: "not in",
        negated: true,
        container_kind: "tuple",
        values: [404],
      },
    }),
  );
  assert.ok(notInModel);
  assert.equal(notInModel.scenarios[0].correctId, "False");
  assert.equal(notInModel.scenarios[1].correctId, "True");
  assert.equal(notInModel.scenarios[0].trace[1].value, "(404,)");
  assert.equal(notInModel.scenarios[0].trace.length, 4);
});

test("rejects malformed membership_return facts", () => {
  // Mismatched operator and negated flag
  assert.equal(
    parseExecutionFact(
      makeMembershipFact({
        data: {
          ...makeMembershipFact().data,
          operator: "not in",
          negated: false,
        },
      }),
    ),
    undefined,
  );
  // Empty container values
  assert.equal(
    parseExecutionFact(
      makeMembershipFact({
        data: { ...makeMembershipFact().data, values: [] },
      }),
    ),
    undefined,
  );
  // Too many container values (> 12)
  assert.equal(
    parseExecutionFact(
      makeMembershipFact({
        data: {
          ...makeMembershipFact().data,
          values: Array.from({ length: 13 }, (_, i) => i),
        },
      }),
    ),
    undefined,
  );
  // Unsupported container kind
  assert.equal(
    parseExecutionFact(
      makeMembershipFact({
        data: { ...makeMembershipFact().data, container_kind: "dict" },
      }),
    ),
    undefined,
  );
  // Wrong concept_id
  assert.equal(
    parseExecutionFact(makeMembershipFact({ concept_id: "comprehensions" })),
    undefined,
  );
});

function makeTernaryFact(overrides = {}) {
  return {
    kind: "ternary_return",
    language: "python",
    concept_id: "functions",
    path: "src/flags.py",
    start_line: 3,
    end_line: 3,
    expression: 'return "on" if active else "off"',
    enclosing_scope: "status_label",
    evidence_id: "ev-tern-1",
    assumptions: [
      {
        id: "standard_truthiness",
        description: "Assumes standard Python truthiness.",
      },
    ],
    data: {
      function_name: "status_label",
      parameters: ["active"],
      condition: "active",
      negated: false,
      true_value: "on",
      false_value: "off",
    },
    ...overrides,
  };
}

test("parses valid ternary_return for positive, negated, and equal branches", () => {
  const model = buildExecutionFactPractice(makeTernaryFact());
  assert.ok(model);
  assert.equal(model.kind, "ternary_return");
  assert.equal(model.scenarios.length, 2);
  assert.equal(model.scenarios[0].correctId, '"on"');
  assert.equal(model.scenarios[1].correctId, '"off"');

  const negModel = buildExecutionFactPractice(
    makeTernaryFact({
      expression: "return 1 if not done else None",
      data: {
        ...makeTernaryFact().data,
        condition: "done",
        negated: true,
        true_value: 1,
        false_value: null,
      },
    }),
  );
  assert.ok(negModel);
  assert.equal(negModel.scenarios[0].correctId, "None");
  assert.equal(negModel.scenarios[1].correctId, "1");

  const dupModel = buildExecutionFactPractice(
    makeTernaryFact({
      data: {
        ...makeTernaryFact().data,
        true_value: 1,
        false_value: 1,
      },
    }),
  );
  assert.ok(dupModel);
  assert.equal(dupModel.scenarios[0].options.length, 1);
});

test("rejects malformed ternary_return facts", () => {
  // Wrong concept_id
  assert.equal(
    parseExecutionFact(makeTernaryFact({ concept_id: "comprehensions" })),
    undefined,
  );
  // Missing condition
  assert.equal(
    parseExecutionFact(
      makeTernaryFact({
        data: { ...makeTernaryFact().data, condition: "" },
      }),
    ),
    undefined,
  );
  // Non-boolean negated flag
  assert.equal(
    parseExecutionFact(
      makeTernaryFact({
        data: { ...makeTernaryFact().data, negated: "yes" },
      }),
    ),
    undefined,
  );
  // Unsafe non-literal branch value
  assert.equal(
    parseExecutionFact(
      makeTernaryFact({
        data: { ...makeTernaryFact().data, true_value: { nested: 1 } },
      }),
    ),
    undefined,
  );
});

function makeLenFact(overrides = {}) {
  return {
    kind: "len_return",
    language: "python",
    concept_id: "functions",
    path: "src/counts.py",
    start_line: 3,
    end_line: 3,
    expression: "return len(items)",
    enclosing_scope: "count_items",
    evidence_id: "ev-len-1",
    assumptions: [
      {
        id: "builtin_len",
        description: "Assumes 'len' refers to built-in len().",
      },
    ],
    data: {
      function_name: "count_items",
      parameters: ["items"],
      target: "items",
    },
    ...overrides,
  };
}

test("parses valid len_return and builds empty/two/three item scenarios", () => {
  const model = buildExecutionFactPractice(makeLenFact());
  assert.ok(model);
  assert.equal(model.kind, "len_return");
  assert.equal(model.scenarios.length, 3);
  assert.equal(model.scenarios[0].correctId, "0");
  assert.equal(model.scenarios[1].correctId, "2");
  assert.equal(model.scenarios[2].correctId, "3");
});

test("rejects malformed len_return facts", () => {
  assert.equal(
    parseExecutionFact(makeLenFact({ concept_id: "comprehensions" })),
    undefined,
  );
  assert.equal(
    parseExecutionFact(
      makeLenFact({ data: { ...makeLenFact().data, target: "" } }),
    ),
    undefined,
  );
  assert.equal(
    parseExecutionFact(
      makeLenFact({
        data: { ...makeLenFact().data, function_name: "other_fn" },
      }),
    ),
    undefined,
  );
});

test("contextual-lesson integrates ExecutionFactPractice without disabled regex exercise", () => {
  const lessonSource = readFileSync(
    new URL("../app/contextual-lesson.tsx", import.meta.url),
    "utf8",
  );
  assert.match(lessonSource, /ExecutionFactPractice/);
  assert.match(lessonSource, /execution_fact\?: unknown/);
  assert.doesNotMatch(lessonSource, /lesson-execution-exercise/);
  assert.doesNotMatch(lessonSource, /LessonExecutionExercise/);
  assert.match(lessonSource, /LessonEvidenceVisual/);
  assert.match(lessonSource, /LessonFillCodeExercise/);
});

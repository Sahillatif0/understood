import assert from "node:assert/strict";
import test from "node:test";
import { comparisonCases, comparisonHint } from "../app/comparison.ts";

test("each boundary includes equality only for inclusive operators", () => {
  for (const [operator, expected] of Object.entries({
    "<": [true, false, false],
    "<=": [true, true, false],
    ">": [false, false, true],
    ">=": [false, true, true],
  })) {
    const cases = comparisonCases({ operand: "n", operator, target: 0 });
    assert.deepEqual(
      cases.map(({ input }) => input),
      [-1, 0, 1],
    );
    assert.deepEqual(
      cases.map(({ result }) => result),
      expected,
    );
  }
});

test("even a literal named other gets a distinct alternative", () => {
  for (const operator of ["==", "===", "!=", "!=="]) {
    const cases = comparisonCases({
      operand: "user.role",
      operator,
      target: "other",
    });
    const equal = operator.startsWith("=");
    assert.deepEqual(
      cases.map(({ result }) => result),
      [equal, !equal],
    );
  }
});

test("feedback responds to the specific wrong answer and skips unknown choices", () => {
  const strict = { operand: "seats", operator: "<", target: 3 };
  assert.equal(comparisonHint(strict), null);
  assert.equal(comparisonHint(strict, "Unknown"), null);
  assert.match(comparisonHint(strict, "True"), /excludes the boundary 3/);
  assert.match(
    comparisonHint({ ...strict, operator: "<=" }, "False"),
    /includes the boundary/,
  );
  assert.match(
    comparisonHint(strict, "The value of the left operand"),
    /input/,
  );
  assert.match(
    comparisonHint(strict, "The comparison throws an error"),
    /same type/,
  );
  const role = { operand: "user.role", operator: "!==", target: "admin" };
  assert.match(comparisonHint(role, "True"), /differ/);
  assert.match(
    comparisonHint({ ...role, operator: "==" }, "False"),
    /checks for a match/,
  );
});

import assert from "node:assert/strict";
import test from "node:test";
import { comparisonCases } from "../app/comparison.ts";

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

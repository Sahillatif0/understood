import assert from "node:assert/strict";
import test from "node:test";
import {
  binarySizeExample,
  supportsBinarySizeExample,
} from "../app/byte-prediction-logic.ts";

test("binary size illustration is offered only with indexed concept evidence", () => {
  const source =
    'binary = True\nbase = 1024 if binary else 1000\nsuffix = "KiB"';
  assert.equal(supportsBinarySizeExample(source, ["value", "binary"]), true);
  assert.equal(supportsBinarySizeExample(source, ["value"]), false);
  assert.equal(
    supportsBinarySizeExample('base = 1024\nunit = "KiB"', ["binary"]),
    false,
  );
});

test("the bounded example uses binary threshold and tie-to-even rounding", () => {
  assert.equal(binarySizeExample(1).answer, "1 Byte");
  assert.equal(binarySizeExample(1000).answer, "1000 Bytes");
  assert.equal(binarySizeExample(1024).answer, "1.0 KiB");
  assert.equal(binarySizeExample(1280).answer, "1.2 KiB");
  assert.equal(binarySizeExample(1536).answer, "1.5 KiB");
  assert.equal(binarySizeExample(3000).answer, "2.0 KiB");
});

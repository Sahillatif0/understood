import assert from "node:assert/strict";
import { test } from "node:test";
import { sweepDiscovery } from "../app/project-sweep.ts";

const result = (
  batch,
  status = "not_requested",
  data = null,
  scope = "ui",
) => ({
  scope,
  interpretation: { status, data, coverage: { batch } },
});

test("saved suggestions reopen without analysis requests", async () => {
  const reads = [],
    saves = [],
    progress = [];
  await sweepDiscovery({
    scope: "ui",
    total: 3,
    generate: false,
    read: async (sample, fresh) => {
      reads.push([sample, fresh]);
      return result(sample, "cached", {});
    },
    analyze: async () => {
      throw new Error("must not generate");
    },
    save: (sample) => saves.push(sample),
    stopped: () => false,
    progress: (state) => progress.push(state),
  });
  assert.deepEqual(reads, [
    [0, true],
    [1, true],
    [2, true],
  ]);
  assert.deepEqual(saves, [0, 1, 2]);
  assert.equal(progress.at(-1).requests, 0);
});

test("a failed sample stops without retry or later requests", async () => {
  const attempts = [],
    progress = [];
  await sweepDiscovery({
    scope: "ui",
    total: 3,
    generate: true,
    read: async (sample) => result(sample),
    analyze: async (sample) => {
      attempts.push(sample);
      return result(sample, "failed");
    },
    save: () => {},
    stopped: () => false,
    progress: (state) => progress.push(state),
  });
  assert.deepEqual(attempts, [0]);
  assert.equal(progress.at(-1).requests, 1);
  assert.match(progress.at(-1).message, /No automatic retry/);
});

test("a mismatched area or sample never triggers generation or saves its response", async () => {
  for (const wrong of [result(0, "not_requested", null, "other"), result(1)]) {
    let analyzed = 0,
      saved = 0;
    const progress = [];
    await sweepDiscovery({
      scope: "ui",
      total: 1,
      generate: true,
      read: async () => wrong,
      analyze: async () => {
        analyzed++;
        return result(0);
      },
      save: () => {
        saved++;
      },
      stopped: () => false,
      progress: (state) => progress.push(state),
    });
    assert.equal(analyzed, 0);
    assert.equal(saved, 0);
    assert.match(progress.at(-1).message, /could not be verified/);
  }
});

test("a generated response for another sample is not published or followed by another request", async () => {
  let saved = 0;
  const attempts = [],
    progress = [];
  await sweepDiscovery({
    scope: "ui",
    total: 2,
    generate: true,
    read: async (sample) => result(sample),
    analyze: async (sample) => {
      attempts.push(sample);
      return result(1, "generated", {});
    },
    save: () => {
      saved++;
    },
    stopped: () => false,
    progress: (state) => progress.push(state),
  });
  assert.deepEqual(attempts, [0]);
  assert.equal(saved, 0);
  assert.match(progress.at(-1).message, /could not be verified/);
});

test("stopping after an in-flight sample prevents later requests", async () => {
  const attempts = [],
    progress = [];
  let stop = false;
  await sweepDiscovery({
    scope: "ui",
    total: 3,
    generate: true,
    read: async (sample) => result(sample),
    analyze: async (sample) => {
      attempts.push(sample);
      stop = true;
      return result(sample, "generated", {});
    },
    save: () => {},
    stopped: () => stop,
    progress: (state) => progress.push(state),
  });
  assert.deepEqual(attempts, [0]);
  assert.equal(progress.at(-1).completed, 1);
  assert.match(progress.at(-1).message, /Stopped/);
});

test("invalid or excessive sample counts cannot trigger requests", async () => {
  for (const total of [0, 101, -1, 1.5, Number.NaN]) {
    let calls = 0;
    await assert.rejects(
      sweepDiscovery({
        scope: "ui",
        total,
        generate: true,
        read: async () => {
          calls++;
          return result(0);
        },
        analyze: async () => {
          calls++;
          return result(0);
        },
        save: () => {},
        stopped: () => false,
        progress: () => {},
      }),
      RangeError,
    );
    assert.equal(calls, 0);
  }
});

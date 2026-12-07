import assert from "node:assert/strict";
import test from "node:test";
import {
  chooseExperience,
  experienceId,
  sceneState,
  scenes,
} from "../app/teaching-strategies.ts";

test("every teaching example follows a bounded sequence and has distinct destinations", () => {
  for (const [id, scene] of Object.entries(scenes)) {
    assert.equal(experienceId(id), id);
    assert.equal(sceneState(id, 0, 0), scene.states[0]);
    assert.equal(sceneState(id, 1, 1), scene.states[1]);
    assert.equal(sceneState(id, 0, 2), scene.states[2]);
    assert.notEqual(sceneState(id, 0, 2), sceneState(id, 1, 2));
    assert.notEqual(scene.outcome, scene.alternate);
  }
});

test("explicit teaching objectives influence selection and arbitrary outputs cannot run", () => {
  assert.equal(chooseExperience("Implementation", "authorization"), "access");
  assert.equal(chooseExperience("Background job", "worker flow"), "queue");
  assert.equal(chooseExperience("Unknown", ""), "request");
  for (const id of [
    "__proto__",
    "constructor",
    "execute",
    { experience: "queue" },
  ]) {
    assert.equal(experienceId(id), undefined);
  }
});

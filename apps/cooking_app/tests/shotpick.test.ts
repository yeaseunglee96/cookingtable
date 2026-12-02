import assert from "node:assert/strict";
import { test } from "node:test";
import { pickShot, widerTimes } from "../src/lib/shotpick";

test("-950: a step does not take the frame an earlier step took", () => {
  const a = { uri: "a", size: 900 }, b = { uri: "b", size: 700 };
  assert.equal(pickShot([b, a], new Set()), a);            // the largest when nothing is taken
  assert.equal(pickShot([a, b], new Set([900])), b);       // a was taken by the step before
  assert.equal(pickShot([a], new Set([900])), a);          // only a taken frame: a repeated photo beats none
  assert.equal(pickShot([], new Set()), null);
});

test("-950: the wider moments stay inside the step", () => {
  assert.deepEqual(widerTimes({ start: 10, end: 20 }), [12, 14, 18]);
  assert.deepEqual(widerTimes({ start: 5, end: 5 }), []);
});

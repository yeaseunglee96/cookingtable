// S15P31E109-694 (QA C-07): the wait shown while splitting has to move with the clock and include the server reading.
import assert from "node:assert/strict";
import { test } from "node:test";
import { inTurns, PATIENT_S, READ_LIMIT_S, waitLine, within } from "../src/lib/waitcore";

test("no time is promised: the same 60 s video was read in 7 s to 80 s (-740)", () => {
  assert.equal(waitLine(0), "잠시만 기다려 주세요");
  assert.equal(waitLine(8), "잠시만 기다려 주세요");
  assert.equal(waitLine(PATIENT_S - 1), "잠시만 기다려 주세요");
});

test("after 30 s it says how long it has been, so a long reading does not look stuck", () => {
  assert.equal(waitLine(PATIENT_S), "조금 더 걸리고 있어요 · 0분 30초 지났어요");
  assert.equal(waitLine(80.6), "조금 더 걸리고 있어요 · 1분 20초 지났어요");
  assert.equal(waitLine(223), "조금 더 걸리고 있어요 · 3분 43초 지났어요");
});

test("the app stops waiting after nginx would have given up", () => {
  assert.ok(READ_LIMIT_S > 300);
});

test("within: a late answer becomes a timeout, an early one passes through", async () => {
  await assert.rejects(within(new Promise(() => {}), 20), (e: any) => e.timeout === true && e.status === 0);
  assert.equal(await within(Promise.resolve(7), 20), 7);
  await assert.rejects(within(Promise.reject(new Error("429")), 20), /429/);
});

test("inTurns: never more than atOnce running, results in order (the 20 frames used to start together)", async () => {
  let running = 0, most = 0;
  const out = await inTurns([5, 1, 4, 2, 3, 6, 1, 2], 3, async (ms, i) => {
    running++; most = Math.max(most, running);
    await new Promise((r) => setTimeout(r, ms));
    running--;
    return i;
  });
  assert.deepEqual(out, [0, 1, 2, 3, 4, 5, 6, 7]);
  assert.ok(most <= 3, `ran ${most} together`);
});

test("inTurns: a frame that never answers is cut off by within and the rest still finish", async () => {
  const out = await inTurns([0, 1, 2, 3], 2, (i) => within(i === 1 ? new Promise<string>(() => {}) : Promise.resolve(`f${i}`), 30).catch(() => ""));
  assert.deepEqual(out, ["f0", "", "f2", "f3"]);
});

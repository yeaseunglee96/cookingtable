// What the video player checks around a jump (S15P31E109-743): did it land, and has the playhead left the looped step.
import assert from "node:assert/strict";
import { test } from "node:test";
import { CHECK_MS, FOLLOW_HOLD_MS, followStep, stopAtEnd, leftRange, NATURAL_RUN, rangeExit, seekMissed, stepAt, TICK_FREE, TICK_LOOP } from "../src/lib/playjump";

test("a looped step turns back at its end and when the playhead is well before its start", () => {
  const r = { start: 40, end: 75 };
  assert.equal(leftRange(40, r), false);
  assert.equal(leftRange(60.2, r), false);
  assert.equal(leftRange(74.99, r), false);
  assert.equal(leftRange(75, r), true);                  // the end belongs to the next step
  assert.equal(leftRange(311, r), true);                 // the video ran on (or finished) past the step
  assert.equal(leftRange(39.6, r), false);               // half a second of slack before the start: a seek is still settling
  assert.equal(leftRange(39.4, r), true);
  assert.equal(leftRange(0, r), true);                   // a video that started over (loop) while the last step is looped
});

test("a jump that played on a little has landed; one that stayed at the end has not", () => {
  assert.equal(seekMissed(40.0, 40, true), false);
  assert.equal(seekMissed(40.7, 40, true), false);       // moved on by the time we look
  assert.equal(seekMissed(42.4, 40, true), false);       // a slow start is allowed
  assert.equal(seekMissed(42.6, 40, true), true);
  assert.equal(seekMissed(311, 40, true), true);         // still at the end of the video: the jump was ignored
  assert.equal(seekMissed(39.6, 40, true), false);
  assert.equal(seekMissed(39.4, 40, true), true);
});

test("a jump asked to stay on its frame lands only when the playhead is on that frame", () => {
  assert.equal(seekMissed(40, 40, false), false);
  assert.equal(seekMissed(40.4, 40, false), false);
  assert.equal(seekMissed(41, 40, false), true);         // it ran on, so it was not held (or not moved)
  assert.equal(seekMissed(311, 40, false), true);
  assert.equal(seekMissed(0, 0, false), false);
});

test("a time that cannot be read is never counted as a miss", () => {
  assert.equal(seekMissed(Number.NaN, 40, true), false);
  assert.equal(seekMissed(40, Number.NaN, true), false);
  assert.equal(seekMissed(Number.POSITIVE_INFINITY, 40, false), false);
});

test("a looped step is watched more closely than a free video, and the check comes after the seek has had time", () => {
  assert.ok(TICK_LOOP < TICK_FREE);
  assert.ok(TICK_LOOP >= 0.1);                           // not a flood of events
  assert.ok(CHECK_MS > 300 && CHECK_MS < 1500);
});

// ---- S15P31E109-903: the person moves the video, the step follows ----
const steps = [{ start: 0, end: 10 }, { start: 10, end: 25 }, { start: 25, end: 40 }];

test("the step at a time is the one whose stretch [start, end) holds it", () => {
  assert.equal(stepAt(steps, 0), 0);
  assert.equal(stepAt(steps, 9.99), 0);
  assert.equal(stepAt(steps, 10), 1);                   // the end belongs to the next step
  assert.equal(stepAt(steps, 39.9), 2);
  assert.equal(stepAt(steps, 40), -1);                  // past the last step
  assert.equal(stepAt([{ start: 0, end: 5 }, { start: 8, end: 12 }], 6), -1);   // a gap between steps
  assert.equal(stepAt(steps, Number.NaN), -1);
});

test("the step looked at follows the time; nothing looked at stays nothing", () => {
  assert.deepEqual(followStep({ steps, t: 30, look: 0, hold: null, at: 0 }), { look: 2, hold: null });   // the person dragged the bar into step 3
  assert.deepEqual(followStep({ steps, t: 12, look: 1, hold: null, at: 0 }), { look: 1, hold: null });
  assert.deepEqual(followStep({ steps, t: 30, look: null, hold: null, at: 0 }), { look: null, hold: null }); // the overview marks "지금" by itself
  assert.deepEqual(followStep({ steps, t: 45, look: 1, hold: null, at: 0 }), { look: 1, hold: null });   // outside every step: kept
  assert.deepEqual(followStep({ steps, t: Number.NaN, look: 1, hold: null, at: 0 }), { look: 1, hold: null });
});

test("right after a tap an old time report does not take the step back", () => {
  const hold = { to: 2, until: 1000 + FOLLOW_HOLD_MS };
  assert.deepEqual(followStep({ steps, t: 3, look: 2, hold, at: 1100 }), { look: 2, hold });          // report from before the jump: ignored
  assert.deepEqual(followStep({ steps, t: 25.1, look: 2, hold, at: 1200 }), { look: 2, hold: null }); // the jump landed: the hold is over
  assert.deepEqual(followStep({ steps, t: 3, look: 2, hold, at: 1000 + FOLLOW_HOLD_MS }), { look: 0, hold: null }); // after the hold the time wins
});

test("a looped step turns back when playback runs past it, and lets go when the person moves the video", () => {
  const r = { start: 10, end: 25 };
  const late = CHECK_MS + 1;
  assert.equal(rangeExit({ prev: 15, t: 16, range: r, sinceJump: late }), "stay");
  assert.equal(rangeExit({ prev: 24.9, t: 25.1, range: r, sinceJump: late }), "loop");    // played on past its end
  assert.equal(rangeExit({ prev: 24.9, t: 24.9 + NATURAL_RUN + 0.1, range: r, sinceJump: late }), "free");
  assert.equal(rangeExit({ prev: 15, t: 33, range: r, sinceJump: late }), "free");        // dragged forward, past the step
  assert.equal(rangeExit({ prev: 15, t: 2, range: r, sinceJump: late }), "free");         // dragged back, before the step
  assert.equal(rangeExit({ prev: 15, t: 33, range: r, sinceJump: CHECK_MS - 1 }), "loop"); // the player has just jumped: a report may be old
  assert.equal(rangeExit({ prev: Number.NaN, t: 33, range: r, sinceJump: late }), "loop");
  assert.equal(rangeExit({ prev: 39.8, t: 0.2, range: { start: 25, end: 40 }, sinceJump: late }), "loop"); // the last step: the file started over
  assert.equal(rangeExit({ prev: 15, t: Number.NaN, range: r, sinceJump: late }), "stay");
});

test("-950: the video stops once at the end of the step looked at", () => {
  assert.equal(stopAtEnd(steps, 1, steps[1].end + 0.3, null), true);
  assert.equal(stopAtEnd(steps, 1, steps[1].end + 0.3, 1), false);   // already stopped there: play again plays on
  assert.equal(stopAtEnd(steps, 1, steps[1].end + 5, null), false);   // a jump with the bar, not natural play
  assert.equal(stopAtEnd(steps, null, 30, null), false);              // the overview never stops
  assert.equal(stopAtEnd(steps, 1, steps[1].end - 0.3, null), false);
});

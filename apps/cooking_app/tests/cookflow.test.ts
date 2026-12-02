// S15P31E109-910: the step timer of 단계별 보기 and when the steps run by themselves, as plain rules (lib/cookflow.ts). The seconds are counted by
// components/StepTimer.tsx, which keeps a countdown; app/cook/[key].tsx asks the run rules.
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  afterStepEnds, countdownResume, countdownStart, countdownTick, runState, shouldRun, STEP_MIN_S, stepSeconds, tapped,
  type Countdown, type RunInput, type Wish,
} from "../src/lib/cookflow";

test("a step's timer is as long as the step in the original video, but not under ten seconds", () => {
  assert.equal(STEP_MIN_S, 10);
  assert.equal(stepSeconds(0, 4), 10, "a step of a few seconds still gets a moment to read");
  assert.equal(stepSeconds(12, 41.9), 30, "29.9 s rounds to 30");
  assert.equal(stepSeconds(0, 107), 107);
  assert.equal(stepSeconds(5, 15), 10);
  assert.equal(stepSeconds(5, 15.4), 10, "10.4 rounds down to 10");
  assert.equal(stepSeconds(5, 15.6), 11);
  // the formula the cook screen had in it before it moved here
  for (const [a, b] of [[0, 0], [0, 9.4], [1.2, 30.7], [72.5, 83], [110.5, 120], [0, 216], [239, 258.3], [419.953, 419.953]]) {
    assert.equal(stepSeconds(a, b), Math.max(10, Math.round(b - a)), `${a}-${b}`);
  }
});

test("a countdown runs second by second and ends on the tick that takes the last second", () => {
  let c = countdownStart(3);
  assert.deepEqual(c, { left: 3, ended: false });
  c = countdownTick(c); assert.deepEqual(c, { left: 2, ended: false });
  c = countdownTick(c); assert.deepEqual(c, { left: 1, ended: false });
  c = countdownTick(c); assert.deepEqual(c, { left: 0, ended: true }, "3 seconds = 3 ticks");
});

test("an ended countdown stays as it is: a tick that comes late cannot end the step a second time", () => {
  const ended = countdownTick(countdownStart(1));
  assert.deepEqual(ended, { left: 0, ended: true });
  assert.equal(countdownTick(ended), ended, "the same object, nothing changes");
  assert.equal(countdownTick(countdownTick(ended)).ended, true);
});

test("going on after a stop keeps the time that is left; a countdown that had ended begins the step again", () => {
  const mid: Countdown = { left: 7, ended: false };
  assert.equal(countdownResume(mid, 30), mid, "7 seconds are still 7 seconds");
  assert.deepEqual(countdownResume({ left: 0, ended: true }, 30), { left: 30, ended: false });
});

test("it counts exactly as the screen's own timer did: the same left on every tick, and ended on the tick that stopped it", () => {
  // the old rule, kept here as it was: `x > 1 ? x - 1 : (stop, 0)` on every second
  const old = (x: number) => (x > 1 ? { left: x - 1, stop: false } : { left: 0, stop: true });
  for (const total of [1, 2, 3, 10, 11, 30, 107]) {
    let c = countdownStart(total), x = total, stoppedAt = -1, endedAt = -1;
    for (let tick = 1; tick <= total + 3; tick++) {
      const o = old(x); x = o.left;
      if (o.stop && stoppedAt < 0) stoppedAt = tick;
      const before = c.ended;
      c = countdownTick(c);
      if (c.ended && !before && endedAt < 0) endedAt = tick;
      if (stoppedAt < 0 || tick <= stoppedAt) assert.equal(c.left, x, `total ${total}, tick ${tick}`);
    }
    assert.equal(endedAt, stoppedAt, `total ${total}`);
    assert.equal(endedAt, total, "a timer of N seconds ends on the Nth tick");
  }
});

// ---------- when the steps run (the auto-advance of 따라 찍기 and 단계별 보기) ----------
const base: RunInput = { settled: true, following: false, recording: false, cameraDenied: false, wish: null };

test("the steps run by themselves once the screen has come in, and not before", () => {
  assert.equal(shouldRun({ ...base, settled: false }), false);
  assert.equal(runState({ ...base, settled: false }), "starting");
  assert.equal(shouldRun(base), true, "nobody pressed anything: it runs");
  assert.equal(runState(base), "running");
});

test("따라 찍기 starts together with the camera: it waits until the camera records, unless the camera is refused", () => {
  const f = { ...base, following: true };
  assert.equal(shouldRun(f), false, "the camera is getting ready");
  assert.equal(runState(f), "starting");
  assert.equal(shouldRun({ ...f, recording: true }), true, "the take and the steps start together");
  assert.equal(shouldRun({ ...f, cameraDenied: true }), true, "no camera to wait for");
  assert.equal(shouldRun({ ...f, recording: true, cameraDenied: true }), true);
});

test("the person's stop wins over everything; a go is heard while the camera is not ready, but not before the screen has come in", () => {
  for (const x of [{}, { following: true, recording: true }, { following: true, cameraDenied: true }]) {
    assert.equal(shouldRun({ ...base, ...x, wish: "stop" }), false);
    assert.equal(runState({ ...base, ...x, wish: "stop" }), "stopped");
  }
  const waiting = { ...base, following: true };
  assert.equal(shouldRun({ ...waiting, wish: "go" }), true, "a tap while the camera is not ready (or never will be) goes on without it");
  assert.equal(runState({ ...waiting, wish: "go" }), "running");
  assert.equal(shouldRun({ ...base, settled: false, wish: "go" }), false, "a tap before the screen has come in waits for it");
  assert.equal(runState({ ...base, settled: false, wish: "go" }), "starting");
});

test("a tap stops what runs and goes on with what does not: two taps end where they began", () => {
  assert.equal(tapped(true), "stop");
  assert.equal(tapped(false), "go");
  let wish: Wish = null;
  let running = shouldRun({ ...base, wish });
  assert.equal(running, true);
  wish = tapped(running); running = shouldRun({ ...base, wish }); assert.equal(running, false, "first tap: stopped");
  wish = tapped(running); running = shouldRun({ ...base, wish }); assert.equal(running, true, "second tap: goes on");
});

test("a step's time running out moves on to the next step, and the run goes on; the last step stops", () => {
  assert.deepEqual(afterStepEnds(0, 3), { step: 1, stop: false });
  assert.deepEqual(afterStepEnds(1, 3), { step: 2, stop: false });
  assert.deepEqual(afterStepEnds(2, 3), { step: 2, stop: true }, "the last step stays where it is and stops");
  assert.deepEqual(afterStepEnds(0, 1), { step: 0, stop: true }, "a card of one step");
});

test("a whole run, driven the way the screen drives these rules: every step in turn from the start, the last one stops, a tap plays it again", () => {
  const steps = [{ start: 0, end: 12 }, { start: 12, end: 14 }, { start: 14, end: 44 }];   // 12 s, 2 s (10 s at least), 30 s
  const length = (n: number) => stepSeconds(steps[n].start, steps[n].end);
  let i = 0, wish: Wish = null, clock = countdownStart(length(0));
  const endedAt: number[] = [], stepAtEnd: number[] = [];
  // one pass = one second of the real clock
  const second = (t: number) => {
    if (!shouldRun({ ...base, wish })) return;
    clock = countdownTick(clock);
    if (!clock.ended) return;
    const next = afterStepEnds(i, steps.length);
    endedAt.push(t); stepAtEnd.push(i);
    i = next.step;
    if (next.stop) wish = "stop"; else clock = countdownStart(length(i));
  };
  for (let t = 1; t <= 200; t++) second(t);
  assert.deepEqual(stepAtEnd, [0, 1, 2], "each step's time ran out once, in order, and nothing after the last");
  assert.deepEqual(endedAt, [12, 22, 52], "12 s + 10 s (a 2 s step still gets ten) + 30 s");
  assert.equal(i, 2);
  assert.equal(runState({ ...base, wish }), "stopped", "the last step stopped the run");
  // a tap goes on: the last step plays again from its top, and stops again
  wish = tapped(shouldRun({ ...base, wish }));
  assert.equal(wish, "go");
  clock = countdownResume(clock, length(i));
  assert.deepEqual(clock, { left: 30, ended: false });
  for (let t = 1; t <= 100; t++) second(300 + t);
  assert.deepEqual(stepAtEnd, [0, 1, 2, 2]);
  assert.equal(endedAt.at(-1), 330);
  assert.equal(runState({ ...base, wish }), "stopped");
  // a stop in the middle holds the time: nothing counts while stopped
  i = 0; wish = null; clock = countdownStart(length(0));
  for (let t = 1; t <= 5; t++) second(t);
  wish = "stop";
  for (let t = 1; t <= 50; t++) second(t);
  assert.equal(clock.left, 7, "stopped after 5 of 12 seconds: 7 are left, however long it stands");
  wish = tapped(false);
  for (let t = 1; t <= 6; t++) second(t);
  assert.equal(i, 0, "6 of the 7 seconds that are left: still the first step");
  second(7);
  assert.equal(i, 1, "7 more seconds finish the first step and the run moves on to the second");
  assert.deepEqual(clock, { left: 10, ended: false }, "the second step begins with its own time (a 2 s step still gets ten)");
});

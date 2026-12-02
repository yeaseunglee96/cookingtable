// S15P31E109-910: when has a screen come in? (lib/settle.ts) The video player and the camera are made then, not while the screen slides in. The navigator, the
// frame and the timer are given in, so the test fires them by hand.
import assert from "node:assert/strict";
import { test } from "node:test";
import { SETTLE_MAX_MS, whenSettled, type SettleIO } from "../src/lib/settle";

function fake(withTransition = true) {
  const waiting = { transition: [] as Array<() => void>, frames: [] as Array<() => void>, timers: [] as Array<{ ms: number; cb: () => void }> };
  const everTold: Array<() => void> = [];   // every transition callback ever given, also after it was unsubscribed: a native event can still arrive late
  const remove = <T,>(list: T[], item: T) => { const i = list.indexOf(item); if (i >= 0) list.splice(i, 1); };
  const io: SettleIO = {
    onTransitionEnd: withTransition ? (cb) => { waiting.transition.push(cb); everTold.push(cb); return () => remove(waiting.transition, cb); } : undefined,
    frame: (cb) => { waiting.frames.push(cb); return () => remove(waiting.frames, cb); },
    after: (ms, cb) => { const t = { ms, cb }; waiting.timers.push(t); return () => remove(waiting.timers, t); },
  };
  return {
    io, waiting,
    endTransition: () => [...waiting.transition].forEach((cb) => cb()),
    lateTransition: () => everTold.forEach((cb) => cb()),
    nextFrame: () => { const f = [...waiting.frames]; waiting.frames.length = 0; f.forEach((cb) => cb()); },
    timeUp: () => { const t = [...waiting.timers]; waiting.timers.length = 0; t.forEach((x) => x.cb()); },
  };
}
const counter = () => { const c = { n: 0, done: () => { c.n++; } }; return c; };

test("the screen is settled one frame after its transition ends, not at the end itself", () => {
  const f = fake(), d = counter();
  whenSettled(f.io, d.done);
  assert.equal(d.n, 0, "the screen is still sliding in");
  f.endTransition();
  assert.equal(d.n, 0, "the end is told; the frame after it is waited for");
  f.nextFrame();
  assert.equal(d.n, 1);
});

test("a navigator that never tells the end settles after SETTLE_MAX_MS, so the video is never left unmade", () => {
  const f = fake(), d = counter();
  whenSettled(f.io, d.done);
  assert.deepEqual(f.waiting.timers.map((t) => t.ms), [SETTLE_MAX_MS]);
  f.timeUp();
  assert.equal(d.n, 1);
  assert.equal(f.waiting.transition.length, 0, "nobody listens any more");
  assert.equal(f.waiting.frames.length, 0);
  assert.ok(SETTLE_MAX_MS >= 500 && SETTLE_MAX_MS <= 1000, "longer than a screen transition, short enough that a missing video is not noticed as missing");
});

test("a different longest wait can be given", () => {
  const f = fake(), d = counter();
  whenSettled(f.io, d.done, 250);
  assert.deepEqual(f.waiting.timers.map((t) => t.ms), [250]);
});

test("without a transition event (the web) it settles one frame after the call, and sets no timer", () => {
  const f = fake(false), d = counter();
  whenSettled(f.io, d.done);
  assert.equal(f.waiting.timers.length, 0);
  assert.equal(f.waiting.frames.length, 1);
  assert.equal(d.n, 0, "the first drawing is on the glass before the heavy part starts");
  f.nextFrame();
  assert.equal(d.n, 1);
});

test("it settles once: a late transition end or a second frame after the time is up does nothing", () => {
  const f = fake(), d = counter();
  whenSettled(f.io, d.done);
  f.timeUp();
  f.lateTransition();
  f.nextFrame();
  assert.equal(d.n, 1);
  // the other order: the end, its frame, then the timer
  const g = fake(), e = counter();
  whenSettled(g.io, e.done);
  g.endTransition(); g.nextFrame();
  assert.equal(e.n, 1);
  assert.equal(g.waiting.timers.length, 0, "the timer is cancelled by the end");
  g.timeUp(); g.lateTransition(); g.nextFrame();
  assert.equal(e.n, 1);
});

test("done is called once even when a timer or a frame that was already on its way arrives after the cancel (a cancel is only best effort)", () => {
  const on: Array<() => void> = [];
  const sloppy: SettleIO = {
    onTransitionEnd: (cb) => { on.push(cb); return () => {}; },
    frame: (cb) => { on.push(cb); return () => {}; },
    after: (_ms, cb) => { on.push(cb); return () => {}; },
  };
  const d = counter();
  whenSettled(sloppy, d.done);
  [...on].forEach((cb) => cb());   // the end (which asks for its frame) and the time being up, in one go
  assert.equal(d.n, 1);
  [...on].forEach((cb) => cb());   // everything that was ever handed out arrives again, the frame as well
  assert.equal(d.n, 1);
});

test("a transition end that is told twice asks for one frame only", () => {
  const f = fake(), d = counter();
  whenSettled(f.io, d.done);
  f.endTransition(); f.lateTransition();
  assert.equal(f.waiting.frames.length, 1);
  f.nextFrame();
  assert.equal(d.n, 1);
});

test("cancelling (the screen is left before it settled) takes everything back and never calls done", () => {
  const f = fake(), d = counter();
  const cancel = whenSettled(f.io, d.done);
  f.endTransition();   // a frame, the timer and the listener are all still waiting
  assert.deepEqual([f.waiting.transition.length, f.waiting.frames.length, f.waiting.timers.length], [1, 1, 1]);
  cancel();
  assert.deepEqual([f.waiting.transition.length, f.waiting.frames.length, f.waiting.timers.length], [0, 0, 0]);
  f.lateTransition(); f.nextFrame(); f.timeUp();
  assert.equal(d.n, 0);
  cancel();   // twice is harmless
  assert.equal(d.n, 0);
});

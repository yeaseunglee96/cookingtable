// The timeline bar's scale (S15P31E109-768): every step at least MIN_STEP_PX wide, long steps give up the width in proportion, and the
// finger is turned back into a time with the same map the bar is drawn with.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { moveBoundary, moveSegment } from "../src/lib/domain";
import { MIN_STEP_PX, boxOf, numberSize, timeToX, trackMap, xToTime, type Span } from "../src/lib/timelinelayout";
import type { Step } from "../src/lib/types";

const near = (a: number, b: number, eps = 1e-6) => assert.ok(Math.abs(a - b) <= eps, `${a} is not within ${eps} of ${b}`);
// steps one after another from the given lengths (seconds)
const run = (...lengths: number[]): Step[] => { let t = 0; return lengths.map((n, i) => { const s = { label: `단계 ${i + 1}`, start: t, end: t + n }; t += n; return s; }); };
// a time that falls in a stretch drawn with no width (only when more steps than fit squeeze an empty stretch away) has no way back
const squeezed = (m: ReturnType<typeof trackMap>, t: number) => m.pieces.some((p) => t >= p.t0 && t <= p.t1 && p.x1 - p.x0 < 1e-9);
const widths = (steps: readonly Span[], m: ReturnType<typeof trackMap>) => steps.map((s) => boxOf(m, s).width);

test("steps that are all wide enough keep the straight scale", () => {
  const steps = run(30, 40, 30);
  const m = trackMap(steps, 100, 300);
  const w = widths(steps, m);
  near(w[0], 90); near(w[1], 120); near(w[2], 90);
  for (const t of [0, 7.5, 30, 55, 99.9, 100]) near(timeToX(m, t), t * 3);
  for (const x of [0, 12, 90, 211.5, 300]) near(xToTime(m, x), x / 3);
});

test("a short step is widened to MIN_STEP_PX and the long ones give up that width in proportion to their length", () => {
  const steps = run(50, 46, 4);                       // 4 s of 100 s is 12 px on a 300 px bar
  const m = trackMap(steps, 100, 300);
  const w = widths(steps, m);
  near(w[2], MIN_STEP_PX);
  near(w[0], (300 - MIN_STEP_PX) * 50 / 96);          // what is left, shared by length
  near(w[1], (300 - MIN_STEP_PX) * 46 / 96);
  near(w[0] + w[1] + w[2], 300);                      // still the whole bar, 0:00 to the end
  near(boxOf(m, steps[0]).left, 0);
  for (let i = 1; i < steps.length; i++) near(boxOf(m, steps[i]).left, boxOf(m, steps[i - 1]).left + w[i - 1]);   // in order, no gap, no overlap
  near(w[0] / w[1], 50 / 46);                         // the long ones keep their proportions to each other
});

test("widening cascades: a step that was wide enough is pinned too once the others have taken their share", () => {
  const steps = run(10, 1, 89);                       // 30 px, 3 px, 267 px on a straight 3 px/s scale
  const m = trackMap(steps, 100, 300);
  const w = widths(steps, m);
  near(w[0], MIN_STEP_PX);                            // 27.5 px once the 1 s step took 28: pinned as well
  near(w[1], MIN_STEP_PX);
  near(w[2], 300 - 2 * MIN_STEP_PX);
});

test("the QA phone's sample: 7 steps in 231 s, step 6 only 5 s, drawn on the 316 px bar", () => {
  const steps = run(36, 28, 50, 40, 52, 5, 20);
  const m = trackMap(steps, 231, 316);
  const w = widths(steps, m);
  // on a straight scale step 6 was 316 * 5 / 231 = 6.8 px (no number) and step 7 was 27.4 px; now both are 28
  near(w[5], MIN_STEP_PX); near(w[6], MIN_STEP_PX);
  const perSecond = (316 - 2 * MIN_STEP_PX) / (231 - 25);
  for (let i = 0; i < 5; i++) near(w[i], (steps[i].end - steps[i].start) * perSecond);
  near(w.reduce((a, b) => a + b, 0), 316);
  w.forEach((x, i) => assert.equal(numberSize(x, i + 1), 11, `step ${i + 1} has room for its number`));
});

test("with more steps than fit, every step gets an equal share of the bar", () => {
  const steps = run(5, 40, 3, 22, 8, 15, 4, 31, 2, 12, 6, 9);   // 12 steps, 12 * 28 > 300
  const m = trackMap(steps, 157, 300);
  for (const x of widths(steps, m)) near(x, 25);
  near(boxOf(m, steps[11]).left + boxOf(m, steps[11]).width, 300);
  assert.equal(numberSize(25, 12), 11);               // two digits still fit in 25 px
});

test("a stretch no step covers keeps a proportional share and the map still tiles the bar", () => {
  const steps: Span[] = [{ start: 0, end: 40 }, { start: 40, end: 42 }, { start: 70, end: 100 }];   // 2 s step, then 28 s with no step
  const m = trackMap(steps, 100, 300);
  const perSecond = (300 - MIN_STEP_PX) / 98;
  near(boxOf(m, steps[0]).width, 40 * perSecond);
  near(boxOf(m, steps[1]).width, MIN_STEP_PX);
  near(boxOf(m, steps[2]).width, 30 * perSecond);
  near(timeToX(m, 70) - timeToX(m, 42), 28 * perSecond);   // the empty stretch
  near(timeToX(m, 100), 300);
});

test("timeToX and xToTime are inverses and never go backwards", () => {
  const cases: [Span[], number, number][] = [
    [run(30, 40, 30), 100, 300],
    [run(50, 46, 4), 100, 300],
    [run(10, 1, 89), 100, 300],
    [run(36, 28, 50, 40, 52, 5, 20), 231, 316],
    [[{ start: 0, end: 40 }, { start: 40, end: 42 }, { start: 70, end: 100 }], 100, 300],
    [run(5, 40, 3, 22, 8, 15, 4, 31, 2, 12, 6, 9), 157, 300],
  ];
  for (const [steps, d, w] of cases) {
    const m = trackMap(steps, d, w);
    let last = -1;
    for (let t = 0; t <= d; t += d / 211) {
      const x = timeToX(m, t);
      assert.ok(x >= last - 1e-9, "x never goes backwards as time goes on");
      last = x;
      near(xToTime(m, x), t, 1e-6);
    }
    for (let x = 0; x <= w; x += w / 137) near(timeToX(m, xToTime(m, x)), x, 1e-6);
  }
});

test("outside the video: before the start is 0, after the end is the full bar, and a value that is not a number is 0", () => {
  const m = trackMap(run(50, 46, 4), 100, 300);
  assert.equal(timeToX(m, -5), 0);
  assert.equal(timeToX(m, 0), 0);
  assert.equal(timeToX(m, 100), 300);
  assert.equal(timeToX(m, 1e9), 300);
  assert.equal(timeToX(m, Number.NaN), 0);
  assert.equal(xToTime(m, -3), 0);
  assert.equal(xToTime(m, 300), 100);
  assert.equal(xToTime(m, 1e9), 100);
  assert.equal(xToTime(m, Number.NaN), 0);
});

// a small seeded generator, so a failure can be replayed
function seeded(seed: number) { return () => { seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

test("for any steps: every step is at least MIN_STEP_PX (or an equal share when they do not fit), in order, tiling the bar", () => {
  const rnd = seeded(768);
  for (let k = 0; k < 400; k++) {
    const n = 1 + Math.floor(rnd() * 14);
    const steps: Span[] = [];
    let t = rnd() < 0.2 ? Math.floor(rnd() * 10) : 0;
    for (let i = 0; i < n; i++) {
      const len = 1 + Math.floor(rnd() * (rnd() < 0.4 ? 8 : 120));
      steps.push({ start: t, end: t + len });
      t += len + (rnd() < 0.25 ? 1 + Math.floor(rnd() * 15) : 0);
    }
    const d = t + (rnd() < 0.3 ? Math.floor(rnd() * 20) : 0);
    const w = 200 + Math.floor(rnd() * 300);
    const m = trackMap(steps, d, w);
    const floor = n * MIN_STEP_PX > w ? w / n : MIN_STEP_PX;
    let edge = 0;
    steps.forEach((s, i) => {
      const b = boxOf(m, s);
      assert.ok(b.width >= floor - 1e-6, `case ${k}: step ${i + 1} is ${b.width} px, wanted at least ${floor}`);
      assert.ok(b.left >= edge - 1e-6, `case ${k}: step ${i + 1} starts before the one before it ended`);
      edge = b.left + b.width;
    });
    assert.ok(edge <= w + 1e-6, `case ${k}: the steps run past the bar`);
    assert.equal(m.pieces[0].x0, 0);
    assert.equal(m.pieces[m.pieces.length - 1].x1, w);
    for (const p of m.pieces) assert.ok(Number.isFinite(p.x0) && Number.isFinite(p.x1) && p.x1 >= p.x0 - 1e-9, `case ${k}: a stretch has no sensible width`);
    for (let q = 0; q < 10; q++) { const tt = rnd() * d; if (!squeezed(m, tt)) near(xToTime(m, timeToX(m, tt)), tt, 1e-6); }
  }
});

test("a drag keeps the handle under the finger: a pinned step's pixels are worth fewer seconds than a long step's", () => {
  const steps = run(50, 46, 4);
  const m = trackMap(steps, 100, 300);
  const pxPerSecondLong = (300 - MIN_STEP_PX) / 96;
  // the boundary between steps 2 and 3 (96 s) dragged 14 px to the right: half of step 3's 28 px, so half of its 4 s
  const x0 = timeToX(m, steps[2].start);
  const t = xToTime(m, x0 + 14);
  near(t, 98);
  const moved = moveBoundary(steps, 2, t);
  assert.equal(moved[2].start, 98);
  assert.equal(moved[1].end, 98);
  near(timeToX(m, moved[2].start), x0 + 14);          // the handle is drawn where the finger is
  // on a straight scale (3 px/s) the same 14 px would have been 4.7 s and the step would have been squeezed to its 1 s minimum
  assert.equal(moveBoundary(steps, 2, steps[2].start + 14 / 3)[2].start, 99);
  // and 14 px to the left, inside the long step, is only 14 / (px per second of a long step) seconds
  near(xToTime(m, x0 - 14), 96 - 14 / pxPerSecondLong);
});

test("a dragged step: the left edge follows the finger and the neighbours' boundaries go with it", () => {
  // S15P31E109-883: a step in the middle (the first and the last step stay where the video starts and ends, so they are not dragged as a whole)
  const steps = run(50, 40, 6, 4);
  const m = trackMap(steps, 100, 300);
  const x0 = timeToX(m, steps[2].start);
  const next = moveSegment(steps, 2, xToTime(m, x0 - 10), 100);
  const want = Math.round(xToTime(m, x0 - 10) * 2) / 2;
  assert.ok(want < 90 && want > 85, `10 px to the left of the step is a little under 4 s of the long step before it (${want})`);
  assert.equal(next[2].start, want);                   // the finger's time, snapped to the 0.5 s grid
  assert.equal(next[2].end, want + 6);                 // the step keeps its 6 s
  assert.equal(next[1].end, want);                     // the joined neighbours move with it
  assert.equal(next[3].start, want + 6);
});

test("a map is kept while a step is fixed: the same map still draws the moved times, in order and without a jump", () => {
  const steps = run(50, 46, 4);
  const m = trackMap(steps, 100, 300);
  const moved = moveBoundary(steps, 2, 98);            // as a handle drag would
  const a = boxOf(m, moved[1]), b = boxOf(m, moved[2]);
  near(a.left + a.width, b.left);                      // still touching
  near(b.left + b.width, 300);
  near(b.width, 14);                                   // the 2 s that are left of the step: drawn short until the bar is laid out again
  const again = trackMap(moved, 100, 300);
  near(boxOf(again, moved[2]).width, MIN_STEP_PX);     // laid out again: back to the minimum
});

test("the number on a step: the normal size when it fits, a smaller one when it is tight, none when it cannot", () => {
  assert.equal(numberSize(28, 1), 11);
  assert.equal(numberSize(13, 1), 11);
  assert.equal(numberSize(12.9, 1), 9);
  assert.equal(numberSize(10, 1), 9);
  assert.equal(numberSize(9.9, 1), 0);
  assert.equal(numberSize(20, 12), 11);                // two digits need more room
  assert.equal(numberSize(19.9, 12), 9);
  assert.equal(numberSize(16, 12), 9);
  assert.equal(numberSize(15.9, 12), 0);
  assert.equal(numberSize(0, 1), 0);
});

test("bad input still draws a bar: no steps, no width, a step past the end, steps that overlap, times that are not numbers", () => {
  const none = trackMap([], 60, 300);
  near(timeToX(none, 30), 150);                        // one stretch, the straight scale
  const flat = trackMap(run(10, 20), 30, 0);
  for (const p of flat.pieces) { assert.equal(p.x0, 0); assert.equal(p.x1, 0); }
  near(boxOf(flat, { start: 5, end: 20 }).width, 0);
  const short = trackMap(run(10, 20), 0, 300);         // a video of no length counts as 1 s, like the straight scale did
  assert.equal(short.duration, 1);
  const past = trackMap([{ start: 0, end: 20 }, { start: 20, end: 90 }], 60, 300);
  near(timeToX(past, 60), 300);
  near(boxOf(past, { start: 20, end: 90 }).left + boxOf(past, { start: 20, end: 90 }).width, 300);
  const overlap = trackMap([{ start: 0, end: 30 }, { start: 20, end: 50 }], 50, 300);
  const a = boxOf(overlap, { start: 0, end: 30 }), b = boxOf(overlap, { start: 30, end: 50 });
  assert.ok(a.left + a.width <= b.left + 1e-9);
  const odd = trackMap([{ start: Number.NaN, end: 10 }, { start: 10, end: Number.NaN }], 40, 300);
  for (const p of odd.pieces) assert.ok(Number.isFinite(p.x0) && Number.isFinite(p.x1));
});

test("the Timeline draws and drags with the map (no straight-scale arithmetic left in the component)", () => {
  const src = readFileSync(join(__dirname, "..", "src", "components", "Timeline.tsx"), "utf8");
  assert.ok(src.includes("trackMap(steps, duration, w)"), "the bar is laid out with trackMap");
  assert.ok(src.includes("boxOf(map, x0)"), "each step is drawn from its box");
  assert.ok(src.includes("numberSize(bw, i + 1)"), "the number is shown by what fits, not by a fixed 16 px");
  assert.equal((src.match(/xToTime\(scale, x0 \+ g\.dx\)/g) ?? []).length, 3, "the handle, the step and the edge drags all turn the finger into a time with the map");
  assert.ok(!/\/ width \* d/.test(src) && !/\/ d\) \* width/.test(src) && !/Math\.max\(duration, 1\)\) \* w/.test(src), "no straight-scale arithmetic");
  assert.ok(!/bw >= 16/.test(src), "the old 16 px rule is gone");
});

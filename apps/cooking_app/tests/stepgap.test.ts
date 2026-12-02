// S15P31E109-883 (QA 11/16): "labels must never leave a gap". Dragging the end of the LAST step inward (or the start of the first step) left the end
// (or the start) of the video with no step: unlabeled time. The steps now cover the whole video one after the other and no edit leaves a stretch with
// no step: a boundary between two steps is shared and moves both (moveBoundary), the video's own start and end belong to the first and the last step
// and do not move, an edge with a gap beside it (an older draft, a split that did not reach the end) can only grow into the gap, and a step is moved as
// a whole only where the side it leaves is taken over by its joined neighbour. Pure logic: no device, no network, no model.
// S15P31E109-905 adds the one edit that still opened a hole, deleting a step: its time goes to a neighbour (the tests at the end).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { deleteSegment, edgeRoom, editStep, moveBoundary, moveEdge, moveSegment, splitAt } from "../src/lib/domain";
import { entryOf } from "../src/lib/stepHistory";
import { canNudge, canSetEdgeAt, NUDGES, nudgeEdge, pinnedEdge, setEdgeAt, WHAT } from "../src/lib/stepreview";
import type { Step } from "../src/lib/types";

const DUR = 300;
// steps from the times where they start, and where the last one ends: [0, 30, 200, 300] is 0–30, 30–200, 200–300
const joined = (...t: number[]): Step[] => t.slice(1).map((end, i) => ({ label: String.fromCharCode(97 + i), start: t[i], end }));
const spans = (steps: Step[]) => steps.map((x) => [x.start, x.end]);
const three = () => joined(0, 30, 200, 300);

const gapless = (steps: readonly Step[], duration: number) => steps.length > 0 && steps[0].start === 0 && steps[steps.length - 1].end === duration && steps.every((x, i) => i === 0 || x.start === steps[i - 1].end);
// the stretches of the video that no step covers, added up
const unlabeled = (steps: readonly Step[], duration: number) => steps.reduce((sum, x, i) => sum + Math.max(0, x.start - (i === 0 ? 0 : steps[i - 1].end)), 0) + Math.max(0, duration - (steps.length ? steps[steps.length - 1].end : 0));

// every edit the fix view has, tried at many times on every step. `each` is called with the list before and after for the ones that changed something.
function everyEdit(steps: Step[], duration: number, each: (before: Step[], after: Step[], what: string) => void) {
  const times: number[] = [-5, 0, 0.5, 1, 2.5];
  for (let t = 3; t <= duration + 6; t += 7.37) times.push(t);
  for (const st of steps) times.push(st.start, st.end, st.start + 0.5, st.end - 0.5, st.start - 1, st.end + 1);
  for (let i = 0; i < steps.length; i++) {
    for (const t of times) {
      const check = (next: Step[], what: string) => { if (next !== steps) each(steps, next, `${what} step ${i} at ${t}`); };
      check(moveBoundary(steps, i, t), "moveBoundary");
      check(moveSegment(steps, i, t, duration), "moveSegment");
      check(splitAt(steps, i, t), "splitAt");
      for (const edge of ["start", "end"] as const) {
        check(moveEdge(steps, i, edge, t, duration), `moveEdge ${edge}`);
        check(setEdgeAt(steps, i, edge, t, duration), `setEdgeAt ${edge}`);
      }
    }
    for (const d of [...NUDGES, -12, 12, -400, 400]) for (const edge of ["start", "end"] as const) { const next = nudgeEdge(steps, i, edge, d, duration); if (next !== steps) each(steps, next, `nudge ${edge} ${d} step ${i}`); }
    for (const op of ["earlier", "later", "split", "merge"] as const) { const next = editStep(steps, op, i); if (next !== steps) each(steps, next, `editStep ${op} step ${i}`); }
    const deleted = deleteSegment(steps, i);   // S15P31E109-905: the step goes and its time goes to a neighbour
    if (deleted !== steps) each(steps, deleted, `deleteSegment step ${i}`);
  }
}

// ---- the bug: the end of the last step, the start of the first ----
test("the end of the last step cannot be dragged, nudged or set inward: the end of the video keeps its step", () => {
  const steps = three();
  const last = steps.length - 1;
  for (let t = 0; t < DUR + 10; t += 0.5) {
    assert.equal(moveEdge(steps, last, "end", t, DUR), steps, `drag to ${t}`);
    assert.equal(setEdgeAt(steps, last, "end", t, DUR), steps, `scene at ${t}`);
  }
  for (const d of [...NUDGES, -60, 60]) { assert.equal(nudgeEdge(steps, last, "end", d, DUR), steps, `nudge ${d}`); assert.equal(canNudge(steps, last, "end", d, DUR), false); }
  assert.equal(canSetEdgeAt(steps, last, "end", 295, DUR), false);
  assert.equal(pinnedEdge(steps, last, "end", DUR), true);
});

test("the start of the first step stays at 0:00 in the same way", () => {
  const steps = three();
  for (let t = -5; t < 120; t += 0.5) {
    assert.equal(moveEdge(steps, 0, "start", t, DUR), steps, `drag to ${t}`);
    assert.equal(setEdgeAt(steps, 0, "start", t, DUR), steps, `scene at ${t}`);
  }
  for (const d of [...NUDGES, -60, 60]) { assert.equal(nudgeEdge(steps, 0, "start", d, DUR), steps, `nudge ${d}`); assert.equal(canNudge(steps, 0, "start", d, DUR), false); }
  assert.equal(pinnedEdge(steps, 0, "start", DUR), true);
});

test("only the video's own two edges are pinned; the boundaries between steps are not", () => {
  const steps = three();
  assert.deepEqual([0, 1, 2].map((i) => [pinnedEdge(steps, i, "start", DUR), pinnedEdge(steps, i, "end", DUR)]), [[true, false], [false, false], [false, true]]);
  assert.equal(pinnedEdge([{ label: "a", start: 0, end: DUR }], 0, "start", DUR), true, "the only step: both");
  assert.equal(pinnedEdge([{ label: "a", start: 0, end: DUR }], 0, "end", DUR), true);
  assert.equal(pinnedEdge(steps, 9, "end", DUR), false, "no such step");
  // the boundary between two steps still moves both of them
  const moved = nudgeEdge(steps, 2, "start", -5, DUR);
  assert.deepEqual(spans(moved), [[0, 30], [30, 195], [195, 300]]);
  assert.ok(gapless(moved, DUR));
});

test("a step's end that is past the video (the server's last second) is pinned as well: nothing moves it inward", () => {
  const steps = joined(0, 30, 121);
  assert.equal(pinnedEdge(steps, 1, "end", 120), true);
  assert.equal(moveEdge(steps, 1, "end", 100, 120), steps);
  assert.equal(nudgeEdge(steps, 1, "end", -1, 120), steps);
});

// ---- no edit leaves a gap ----
test("whatever edit is tried, on any step and at any time, a list that covers the video still covers it", () => {
  const lists: [Step[], number][] = [
    [three(), DUR],
    [joined(0, 10), 10],                       // one step
    [joined(0, 1, 2), 2],                      // two steps of 1 s: nothing can move
    [joined(0, 2, 5, 9, 14), 14],              // short steps
    [joined(0, 12.37, 40), 40],                // a boundary off the 0.5 s grid
    [joined(0, 30, 31, 200, 201, 300), DUR],   // 1 s steps between long ones
    [joined(0, 59.5, 120, 121), 121],
  ];
  let changed = 0;
  for (const [steps, duration] of lists) {
    assert.ok(gapless(steps, duration), "the fixture covers the video");
    everyEdit(steps, duration, (before, after, what) => {
      changed++;
      assert.ok(gapless(after, duration), `${what}: ${JSON.stringify(spans(before))} became ${JSON.stringify(spans(after))}`);
      assert.ok(after.every((x) => x.end - x.start >= 1), `${what}: a step under 1 s`);
    });
  }
  assert.ok(changed > 500, `the edits really ran (${changed} changed a list)`);
});

test("the same holds for 80 random lists that cover their video (1 to 8 steps, some boundaries off the 0.5 s grid)", () => {
  let seed = 20261116;
  const rnd = () => { seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  let changed = 0;
  for (let k = 0; k < 80; k++) {
    const n = 1 + Math.floor(rnd() * 8);
    const bounds = [0];
    for (let i = 0; i < n; i++) bounds.push(bounds[i] + 1 + (rnd() < 0.3 ? Math.round(rnd() * 100) / 100 : 0) + Math.floor(rnd() * 60));
    const steps = joined(...bounds), duration = bounds[n];
    everyEdit(steps, duration, (before, after, what) => {
      changed++;
      assert.ok(gapless(after, duration), `${what}: ${JSON.stringify(spans(before))} became ${JSON.stringify(spans(after))}`);
    });
  }
  assert.ok(changed > 1000, `${changed} edits changed a list`);
});

test("the labels, and the number of steps, are what the edit says: moving boundaries changes no name and no count", () => {
  const steps = three();
  everyEdit(steps, DUR, (before, after, what) => {
    if (/^(split|editStep (split|merge))/.test(what) || /splitAt/.test(what) || /^deleteSegment/.test(what)) return;   // a delete drops one step: its own tests are below
    assert.equal(after.length, before.length, what);
    assert.deepEqual(after.map((x) => x.label), before.map((x) => x.label), what);
  });
});

// ---- a gap that is already there (an older draft, a split that stopped short) ----
test("an edge with a gap beside it grows into the gap and so closes it, but never lets go of time", () => {
  const gap = [{ label: "a", start: 0, end: 10 }, { label: "b", start: 15, end: 30 }];
  assert.deepEqual(spans(moveEdge(gap, 1, "start", 12, 30)), [[0, 10], [12, 30]], "the start earlier: the gap shrinks");
  assert.deepEqual(spans(moveEdge(gap, 1, "start", 0, 30)), [[0, 10], [10, 30]], "…up to the neighbour, and the gap is closed");
  assert.deepEqual(spans(moveEdge(gap, 0, "end", 14, 30)), [[0, 14], [15, 30]], "the end later");
  assert.deepEqual(spans(moveEdge(gap, 0, "end", 99, 30)), [[0, 15], [15, 30]], "…up to the neighbour");
  assert.equal(moveEdge(gap, 1, "start", 17, 30), gap, "the start later would widen the gap");
  assert.equal(moveEdge(gap, 0, "end", 8, 30), gap, "the end earlier would widen it");
  assert.equal(moveEdge(gap, 1, "start", 15, 30), gap, "already there");
  assert.equal(nudgeEdge(gap, 1, "start", 1, 30), gap);
  assert.equal(canNudge(gap, 1, "start", 1, 30), false);
  assert.equal(canNudge(gap, 1, "start", -1, 30), true);
  assert.equal(edgeRoom(gap, 1, "start", 30), 5);
  assert.equal(edgeRoom(gap, 0, "end", 30), 5);
});

test("a gap at the start or the end of the video is closed from the first or the last step, by growing it out to the video's edge", () => {
  const short = [{ label: "a", start: 4, end: 20 }, { label: "b", start: 20, end: 26 }];
  assert.deepEqual(spans(moveEdge(short, 0, "start", 0, 30)), [[0, 20], [20, 26]], "the first step grows back to 0:00");
  assert.deepEqual(spans(moveEdge(short, 1, "end", 99, 30)), [[4, 20], [20, 30]], "the last step grows out to the end of the video");
  assert.equal(moveEdge(short, 0, "start", 9, 30), short, "not inwards");
  assert.equal(moveEdge(short, 1, "end", 22, 30), short, "not inwards");
  assert.equal(edgeRoom(short, 0, "start", 30), 4);
  assert.equal(edgeRoom(short, 1, "end", 30), 4);
  assert.equal(pinnedEdge(short, 0, "start", 30), false, "there is room: it is not pinned");
  assert.equal(pinnedEdge(short, 1, "end", 30), false);
});

test("edgeRoom is 0 where a joined neighbour or the edge of the video is: the timeline draws no handle there", () => {
  const steps = three();
  for (let i = 0; i < steps.length; i++) for (const edge of ["start", "end"] as const) assert.equal(edgeRoom(steps, i, edge, DUR), 0, `${i} ${edge}`);
  assert.equal(edgeRoom(steps, 7, "start", DUR), 0, "no such step");
  assert.equal(edgeRoom([{ label: "a", start: 0, end: 10 }, { label: "b", start: 9, end: 20 }], 1, "start", 20), 0, "overlapping steps have no room");
  // …and the component asks exactly this
  const timeline = readFileSync(join(__dirname, "..", "src", "components", "Timeline.tsx"), "utf8");
  assert.match(timeline, /const isolated = edgeRoom\(steps, i, edge, duration\) > 0;/);
  assert.ok(!/i === 0 \|\| steps\[i - 1\]\.end < step\.start/.test(timeline), "the old rule that gave the video's own edges a handle is gone");
});

test("with gaps in the list, no edit makes the unlabeled time longer", () => {
  let seed = 883;
  const rnd = () => { seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  let ran = 0;
  for (let k = 0; k < 60; k++) {
    const steps: Step[] = [];
    let t = rnd() < 0.4 ? Math.floor(rnd() * 8) : 0;
    const n = 1 + Math.floor(rnd() * 5);
    for (let i = 0; i < n; i++) { const len = 1 + Math.floor(rnd() * 30); steps.push({ label: `s${i}`, start: t, end: t + len }); t += len + (rnd() < 0.5 ? Math.floor(rnd() * 12) : 0); }
    const duration = t + (rnd() < 0.5 ? Math.floor(rnd() * 15) : 0);
    everyEdit(steps, duration, (before, after, what) => {
      ran++;
      if (/split|merge|earlier|later/.test(what) && !/moveSegment/.test(what)) return;   // cutting and joining move no boundary to a new place
      assert.ok(unlabeled(after, duration) <= unlabeled(before, duration) + 1e-9, `${what}: ${JSON.stringify(spans(before))} → ${JSON.stringify(spans(after))} (duration ${duration})`);
    });
  }
  assert.ok(ran > 500);
});

// ---- moving a step as a whole ----
test("a step in the middle moves as a whole, its joined neighbours follow, and nothing is left uncovered", () => {
  const steps = joined(0, 5, 10, 15);
  assert.deepEqual(spans(moveSegment(steps, 1, 7, 15)), [[0, 7], [7, 12], [12, 15]]);
  assert.deepEqual(spans(moveSegment(steps, 1, 2, 15)), [[0, 2], [2, 7], [7, 15]]);
  for (const t of [-3, 0, 1, 2, 7, 9, 10, 20]) { const next = moveSegment(steps, 1, t, 15); assert.ok(gapless(next, 15), `to ${t}`); }
});

test("the first step cannot be moved later and the last cannot be moved earlier: nothing joins them on the side they leave", () => {
  const steps = three();
  for (const t of [-20, 0, 5, 10, 29, 100, 400]) assert.equal(moveSegment(steps, 0, t, DUR), steps, `first step to ${t}`);
  for (const t of [-20, 0, 100, 199, 200, 250, 400]) assert.equal(moveSegment(steps, 2, t, DUR), steps, `last step to ${t}`);
  assert.equal(moveSegment([{ label: "a", start: 0, end: 60 }], 0, 5, 60).length, 1);
  assert.equal(moveSegment([{ label: "a", start: 0, end: 60 }], 0, 5, 60)[0].start, 0, "the only step stays");
});

test("a step with a gap beside it can move towards the gap, which closes it, and not away from it", () => {
  const gap = [{ label: "a", start: 0, end: 5 }, { label: "b", start: 10, end: 15 }, { label: "c", start: 15, end: 20 }];
  // b has a gap on its left and c joined on its right
  assert.deepEqual(spans(moveSegment(gap, 1, 7, 20)), [[0, 5], [7, 12], [12, 20]], "towards the gap: c follows, the gap is 2 s now");
  assert.deepEqual(spans(moveSegment(gap, 1, 5, 20)), [[0, 5], [5, 10], [10, 20]], "…and it can close it");
  assert.equal(moveSegment(gap, 1, 12, 20), gap, "away from the gap would widen it");
  // a step with a gap on both sides has nobody to take over what it leaves
  const floating = [{ label: "a", start: 0, end: 5 }, { label: "b", start: 8, end: 12 }, { label: "c", start: 15, end: 20 }];
  assert.equal(moveSegment(floating, 1, 7, 20), floating);
  assert.equal(moveSegment(floating, 1, 9, 20), floating);
});

test("the steps that are left are the same objects, and a changed step is marked fixed and unconfirmed, as before", () => {
  const steps = three().map((x) => ({ ...x, confirmed: true, thumb: "p" }));
  const moved = nudgeEdge(steps, 1, "end", -5, DUR);
  assert.equal(moved[0], steps[0], "a step the edit did not touch is the same object");
  assert.deepEqual(moved.map((x) => !!x.confirmed), [true, false, false]);
  assert.deepEqual(moved.map((x) => x.thumb), ["p", undefined, undefined]);
  const grown = moveEdge([{ label: "a", start: 0, end: 10, confirmed: true, thumb: "p" }, { label: "b", start: 15, end: 30, confirmed: true, thumb: "p" }], 1, "start", 12, 30);
  assert.equal(grown[0].confirmed, true);
  assert.equal(grown[1].confirmed, false);
  assert.equal(grown[1].thumb, undefined);
  assert.equal(grown[1].edited, true);
});

// ---- deleting a step (S15P31E109-905): the name goes, the time goes to a neighbour ----
// "이 단계 삭제" was the one edit left that opened a hole: the deleted step's stretch had no step any more (QA note of 883, "고치지 못한 것"). The step before
// it now takes the stretch over, or the next step when it is the first one. The server accepts that shape (ReviewApi.checkChangeKind).
test("a deleted step's time goes to the step before it, and the first step's time to the next one: the video stays covered", () => {
  const steps = three();   // a 0–30, b 30–200, c 200–300
  const mid = deleteSegment(steps, 1);
  assert.deepEqual(mid.map((x) => x.label), ["a", "c"]);
  assert.deepEqual(spans(mid), [[0, 200], [200, 300]], "a middle step: the step before it grows its end to where the deleted one ended");
  const last = deleteSegment(steps, 2);
  assert.deepEqual(last.map((x) => x.label), ["a", "b"]);
  assert.deepEqual(spans(last), [[0, 30], [30, 300]], "the last step: the step before it grows to the end of the video");
  const first = deleteSegment(steps, 0);
  assert.deepEqual(first.map((x) => x.label), ["b", "c"]);
  assert.deepEqual(spans(first), [[0, 200], [200, 300]], "the first step: the next step starts earlier, at the start of the video");
  for (const after of [mid, last, first]) assert.ok(gapless(after, DUR), JSON.stringify(spans(after)));
});

test("the step that took the time over is marked fixed and unconfirmed and loses its photo; the other steps are the same objects", () => {
  const steps = three().map((x) => ({ ...x, confirmed: true, thumb: "p" }));
  const mid = deleteSegment(steps, 1);
  assert.equal(mid[1], steps[2], "a step the delete did not touch is the same object");
  assert.deepEqual([mid[0].label, mid[0].edited, mid[0].confirmed, mid[0].thumb], ["a", true, false, undefined], "the step before grew: its photo is taken again, it is confirmed again");
  const first = deleteSegment(steps, 0);
  assert.equal(first[1], steps[2]);
  assert.deepEqual([first[0].label, first[0].edited, first[0].confirmed, first[0].thumb], ["b", true, false, undefined]);
  assert.deepEqual([steps[0].end, steps[1].thumb, steps[1].confirmed], [30, "p", true], "the list that was passed in is not changed");
});

test("the only step cannot be deleted, and a step that is not there deletes nothing: the same list comes back", () => {
  const one: Step[] = [{ label: "a", start: 0, end: 60 }];
  assert.equal(deleteSegment(one, 0), one);
  const none: Step[] = [];
  assert.equal(deleteSegment(none, 0), none);
  const steps = three();
  for (const i of [-1, 3, 7, 1.5, Number.NaN]) assert.equal(deleteSegment(steps, i), steps, `step ${i}`);
});

test("a deleted step's range is taken whole: a hole before it is closed with it, a hole after it stays, a hole at the edge of the video is not its to close", () => {
  const gap = [{ label: "a", start: 0, end: 10 }, { label: "b", start: 15, end: 30 }, { label: "c", start: 33, end: 40 }];   // holes at 10–15 and 30–33
  assert.deepEqual(spans(deleteSegment(gap, 1)), [[0, 30], [33, 40]], "b: a takes 15–30, and the hole 10–15 with it; the hole 30–33 stays");
  assert.deepEqual(spans(deleteSegment(gap, 2)), [[0, 10], [15, 40]], "c: b takes 33–40, and the hole 30–33 with it; the hole 10–15 stays");
  assert.deepEqual(spans(deleteSegment(gap, 0)), [[0, 30], [33, 40]], "a, the first: b starts back at a's start, and so closes the hole 10–15");
  const short = [{ label: "a", start: 4, end: 20 }, { label: "b", start: 20, end: 26 }];   // holes at 0–4 and 26–30 of a 30 s video
  assert.deepEqual(spans(deleteSegment(short, 0)), [[4, 26]]);
  assert.deepEqual(spans(deleteSegment(short, 1)), [[4, 26]]);
});

test("for any step of 80 random lists (some with holes): one step fewer, the neighbour's range is the union with the deleted one, nothing else changes", () => {
  let seed = 905;
  const rnd = () => { seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  let ran = 0;
  for (let k = 0; k < 80; k++) {
    const steps: Step[] = [];
    let t = rnd() < 0.4 ? Math.floor(rnd() * 8) : 0;
    const n = 2 + Math.floor(rnd() * 6);
    for (let i = 0; i < n; i++) { const len = 1 + Math.floor(rnd() * 30); steps.push({ label: `s${i}`, start: t, end: t + len }); t += len + (rnd() < 0.5 ? Math.floor(rnd() * 12) : 0); }
    const duration = t + (rnd() < 0.5 ? Math.floor(rnd() * 15) : 0);
    for (let i = 0; i < n; i++) {
      ran++;
      const after = deleteSegment(steps, i), gone = steps[i], where = `delete ${i} of ${JSON.stringify(spans(steps))}`;
      assert.equal(after.length, n - 1, where);
      assert.deepEqual(after.map((x) => x.label), steps.filter((_, j) => j !== i).map((x) => x.label), where);
      const heir = i > 0 ? i - 1 : 0;                                   // where the step that took over stands in the list that is left
      const was = steps[i > 0 ? i - 1 : 1];
      assert.deepEqual([after[heir].start, after[heir].end], i > 0 ? [was.start, gone.end] : [gone.start, was.end], where);
      after.forEach((x, j) => { if (j !== heir) assert.equal(x, steps[j < i ? j : j + 1], `${where}: step ${j} is the same object`); });
      assert.ok(after[heir].start <= gone.start && after[heir].end >= gone.end, `${where}: the deleted range is covered`);
      assert.ok(unlabeled(after, duration) <= unlabeled(steps, duration) + 1e-9, `${where}: no unlabeled time is added`);
    }
  }
  assert.ok(ran > 300, `${ran} deletes ran`);
});

// the review journal gets ONE "delete" change per deletion: the whole list before and after. The server accepts exactly this shape and still the old one, a
// delete that left the time with no step: ReviewChangeTest.acceptsADeleteThatHandsTheTimeToANeighbour in services/app-service has the same three lists.
test("the journal gets one delete change: the list before and after, with the neighbour's range grown", () => {
  const wire = (list: Step[]) => list.map((x) => ({ label: x.label, start_s: x.start, end_s: x.end }));
  const steps = joined(0, 10, 20, 30);   // a 0–10, b 10–20, c 20–30
  const cases = [
    { i: 1, after: [{ label: "a", start_s: 0, end_s: 20 }, { label: "c", start_s: 20, end_s: 30 }] },
    { i: 2, after: [{ label: "a", start_s: 0, end_s: 10 }, { label: "b", start_s: 10, end_s: 30 }] },
    { i: 0, after: [{ label: "b", start_s: 0, end_s: 20 }, { label: "c", start_s: 20, end_s: 30 }] },
  ];
  for (const { i, after } of cases) {
    const entry = entryOf(steps, deleteSegment(steps, i), "delete", WHAT.remove);
    assert.equal(entry.ops.length, 1, `delete ${i}: one change in the journal`);
    assert.equal(entry.ops[0].kind, "delete");
    assert.deepEqual(wire(entry.ops[0].before), wire(steps));
    assert.deepEqual(wire(entry.ops[0].after), after);
    assert.equal(entry.fix, true, "a delete is a fix");
  }
});

test("the confirm dialog and the fix view say the time goes to a neighbour, not that it is deleted", () => {
  const read = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8");
  const result = read("app", "result.tsx"), editor = read("components", "StepEditor.tsx");
  assert.match(result, /body: `\$\{deleteNote\(i\)\} 원본 영상은 그대로 남아요\./, "the dialog starts from the same sentence as the fix view");
  assert.match(editor, /\{deleteNote\(i\)\} 원본 영상은 그대로 남아요\./);
  assert.ok(!/단계 이름과 시간만 삭제해요/.test(result), "the old dialog said the time is deleted");
  assert.ok(!/단계만 삭제하며/.test(editor), "the old hint under the button");
});

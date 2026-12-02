// S15P31E109-799, the fix view of a step ("N단계 고치기"): the scene on screen becomes the start (여기서 시작), the end (여기서 끝) or the cut
// (여기서 나누기), and the buttons gained −5 and +5 s. Pure logic: no device, no network, no model. Every result is also checked against the
// shapes the review journal and the app service accept (ReviewApi.checkChangeKind), mirrored below, because a rejected change is a lost review.
import assert from "node:assert/strict";
import { test } from "node:test";
import { canSplitAt, editStep, fixes, splitAt } from "../src/lib/domain";
import { canNudge, canSetEdgeAt, confirmStep, edgeTime, NUDGES, nextUnconfirmed, nudgeEdge, setEdgeAt, WHAT } from "../src/lib/stepreview";
import { canRedo, canUndo, emptyHistory, entryOf, opsOf, record, redo, undo } from "../src/lib/stepHistory";
import type { Step } from "../src/lib/types";

const DUR = 300;
// three steps, 0–30, 30–200, 200–300
const three = (): Step[] => [{ label: "a", start: 0, end: 30 }, { label: "b", start: 30, end: 200 }, { label: "c", start: 200, end: 300 }];
const spans = (steps: Step[]) => steps.map((x) => [x.start, x.end]);
const edited = (steps: Step[]) => steps.map((x) => !!x.edited);
const confirmedAll = (): Step[] => three().map((x) => ({ ...x, confirmed: true, thumb: "p" }));

// ReviewApi.checkChangeKind, "boundary_move": one step with exactly one of start / end changed (an edge that moves alone), or two neighbours that
// share the moved boundary and keep their outer sides
function serverAcceptsBoundaryMove(before: Step[], after: Step[]): boolean {
  if (before.length !== after.length || !before.every((x, i) => x.label === after[i].label)) return false;
  const changed = before.map((_, i) => i).filter((i) => before[i].start !== after[i].start || before[i].end !== after[i].end);
  if (changed.length === 1) {
    const i = changed[0];
    return (before[i].start === after[i].start) !== (before[i].end === after[i].end);
  }
  if (changed.length === 2 && changed[1] === changed[0] + 1) {
    const [x, y] = [before[changed[0]], before[changed[1]]], [nx, ny] = [after[changed[0]], after[changed[1]]];
    return x.start === nx.start && y.end === ny.end && x.end === y.start && nx.end === ny.start;
  }
  return false;
}
// ReviewApi.checkChangeKind, "split": a step becomes two with its name that meet at the cut; nothing else changes
function serverAcceptsSplit(before: Step[], after: Step[]): boolean {
  if (after.length !== before.length + 1) return false;
  const same = (a: Step, b: Step) => a.label === b.label && a.start === b.start && a.end === b.end;
  return before.some((x, i) => {
    const y = after[i], z = after[i + 1];
    const collapsed = [...after.slice(0, i), x, ...after.slice(i + 2)];
    return collapsed.every((c, k) => same(c, before[k])) && x.label === y.label && x.label === z.label && x.start === y.start && y.end === z.start && z.end === x.end;
  });
}
// checkReviewSteps: in order, inside the video, every step longer than nothing (the app keeps at least 1 s)
const validList = (steps: Step[]) => steps.every((x, i) => x.end - x.start >= 1 && x.start >= (steps[i - 1]?.end ?? 0) && x.end <= DUR);

// ---- −5 and +5 s ----
test("the buttons are −5 −1 −0.5 / +0.5 +1 +5: the minus ones first, then the plus ones, each once", () => {
  assert.deepEqual([...NUDGES], [-5, -1, -0.5, 0.5, 1, 5]);
  assert.deepEqual(NUDGES.filter((d) => d < 0), [-5, -1, -0.5]);
  assert.deepEqual(NUDGES.filter((d) => d > 0), [0.5, 1, 5]);
  assert.equal(new Set(NUDGES).size, NUDGES.length);
});

test("a 5 s press moves the edge 5 s with its joined neighbour, and is clamped to the room like the other presses", () => {
  const steps = three();
  assert.deepEqual(spans(nudgeEdge(steps, 1, "start", 5, DUR)), [[0, 35], [35, 200], [200, 300]]);
  assert.deepEqual(spans(nudgeEdge(steps, 1, "end", -5, DUR)), [[0, 30], [30, 195], [195, 300]]);
  // only 29 s of room before the first step is down to the 1 s it keeps: a −5 press never refuses what it can still do
  const near = nudgeEdge([{ label: "a", start: 0, end: 3 }, { label: "b", start: 3, end: 10 }], 1, "start", -5, 10);
  assert.deepEqual(spans(near), [[0, 1], [1, 10]], "clamped to the room");
  assert.equal(canNudge(near, 1, "start", -5, 10), false, "no room left: greyed out");
  assert.equal(canNudge(near, 1, "start", 5, 10), true);
  // the video's own start and end stay where they are, for 5 s as for 1 s (S15P31E109-883: moving them inwards left the first or last seconds with no step)
  for (const d of [-5, 5]) {
    assert.equal(nudgeEdge(steps, 0, "start", d, DUR), steps);
    assert.equal(nudgeEdge(steps, 2, "end", d, DUR), steps);
  }
  // every button keeps the shape the server accepts
  for (const d of NUDGES) for (const edge of ["start", "end"] as const) for (const i of [0, 1, 2]) {
    const next = nudgeEdge(steps, i, edge, d, DUR);
    if (next !== steps) { assert.ok(serverAcceptsBoundaryMove(steps, next), `${i} ${edge} ${d}`); assert.ok(validList(next), `${i} ${edge} ${d}`); }
  }
});

// ---- 여기서 시작 / 여기서 끝 ----
test("여기서 시작: the start goes to the scene on screen, on the 0.5 s grid, and the joined neighbour's end goes with it", () => {
  const next = setEdgeAt(three(), 1, "start", 42.3, DUR);                 // 42.3 snaps to 42.5
  assert.deepEqual(spans(next), [[0, 42.5], [42.5, 200], [200, 300]]);
  assert.deepEqual(edited(next), [true, true, false]);
  assert.equal(edgeTime(next, 1, "start"), 42.5);
  assert.deepEqual(spans(setEdgeAt(three(), 1, "start", 42.2, DUR)), [[0, 42], [42, 200], [200, 300]], "42.2 snaps down");
  assert.deepEqual(spans(setEdgeAt(three(), 1, "start", 42.25, DUR)), [[0, 42.5], [42.5, 200], [200, 300]], "the tie goes up, as in moveBoundary");
  for (let i = 1; i < next.length; i++) assert.equal(next[i].start, next[i - 1].end, "still no gap or overlap");
  assert.ok(serverAcceptsBoundaryMove(three(), next));
});

test("여기서 끝: the end goes to the scene on screen and the next step's start goes with it", () => {
  const next = setEdgeAt(three(), 1, "end", 150.2, DUR);
  assert.deepEqual(spans(next), [[0, 30], [30, 150], [150, 300]]);
  assert.deepEqual(edited(next), [false, true, true]);
  assert.equal(edgeTime(next, 1, "end"), 150);
  assert.ok(serverAcceptsBoundaryMove(three(), next));
});

test("여기서 시작·끝 go outwards into the neighbour as well as inwards, up to the 1 s the neighbour keeps", () => {
  const steps = three();
  assert.deepEqual(spans(setEdgeAt(steps, 1, "start", 10, DUR)), [[0, 10], [10, 200], [200, 300]], "earlier: the previous step gets shorter");
  assert.deepEqual(spans(setEdgeAt(steps, 1, "start", 1, DUR)), [[0, 1], [1, 200], [200, 300]], "exactly 1 s is left on the previous step");
  assert.equal(setEdgeAt(steps, 1, "start", 0.5, DUR), steps, "that would leave the previous step 0.5 s");
  assert.equal(setEdgeAt(steps, 1, "start", 0, DUR), steps);
  assert.deepEqual(spans(setEdgeAt(steps, 1, "start", 199, DUR)), [[0, 199], [199, 200], [200, 300]], "later: the step keeps 1 s");
  assert.equal(setEdgeAt(steps, 1, "start", 199.5, DUR), steps, "that would leave this step 0.5 s");
  assert.equal(setEdgeAt(steps, 1, "start", 250, DUR), steps, "past the end of this step");
  assert.deepEqual(spans(setEdgeAt(steps, 1, "end", 299, DUR)), [[0, 30], [30, 299], [299, 300]]);
  assert.equal(setEdgeAt(steps, 1, "end", 299.5, DUR), steps);
  assert.equal(setEdgeAt(steps, 1, "end", 30.5, DUR), steps, "before the step's own start + 1 s");
  assert.deepEqual(spans(setEdgeAt(steps, 1, "end", 31, DUR)), [[0, 30], [30, 31], [31, 300]]);
});

test("a scene the edge cannot reach moves nothing: it never lands somewhere other than the scene (a button press is clamped, this is exact)", () => {
  const room = [{ label: "a", start: 0, end: 3 }, { label: "b", start: 3, end: 10 }];
  assert.deepEqual(spans(nudgeEdge(room, 1, "start", -5, 10)), [[0, 1], [1, 10]], "a −5 press is clamped to the room");
  assert.equal(setEdgeAt(room, 1, "start", -2, 10), room, "…but a scene at −2 s does not exist");
  assert.equal(setEdgeAt(room, 1, "start", 0.5, 10), room, "…and 0.5 s would squeeze the first step");
  assert.deepEqual(spans(setEdgeAt(room, 1, "start", 1.5, 10)), [[0, 1.5], [1.5, 10]], "1.5 s is reachable: it lands exactly there");
  // whatever the scene is: exactly on the grid, no step under 1 s, in order, inside the video, a shape the server accepts
  for (let t = -5; t <= 315; t += 0.37) for (const edge of ["start", "end"] as const) for (const i of [0, 1, 2]) {
    const steps = three();
    const next = setEdgeAt(steps, i, edge, t, DUR);
    if (next === steps) continue;
    assert.equal(edgeTime(next, i, edge), Math.round(t * 2) / 2, `${i} ${edge} ${t}`);
    assert.ok(validList(next), `${i} ${edge} ${t}`);
    assert.ok(serverAcceptsBoundaryMove(steps, next), `${i} ${edge} ${t}`);
  }
});

test("the video's own start and end stay where they are: 여기서 시작·끝 there move nothing, so no seconds are left with no step", () => {
  // S15P31E109-883 (QA 11/16): they used to trim the first or the last step inwards and leave that stretch with no step (tests/stepgap.test.ts has the rest)
  const steps = three();
  assert.equal(setEdgeAt(steps, 0, "start", 5, DUR), steps, "not inwards");
  assert.equal(setEdgeAt(steps, 2, "end", 295, DUR), steps, "not inwards");
  assert.equal(setEdgeAt(steps, 0, "start", -3, DUR), steps, "before the video");
  assert.equal(setEdgeAt(steps, 2, "end", 301, DUR), steps, "after the video");
  assert.equal(setEdgeAt(steps, 0, "start", 0, DUR), steps, "already at the video's start");
  assert.equal(setEdgeAt(steps, 2, "end", 300, DUR), steps, "already at the video's end");
  assert.equal(canSetEdgeAt(steps, 0, "start", 5, DUR), false, "so the button is greyed out");
  assert.equal(canSetEdgeAt(steps, 2, "end", 295, DUR), false);
});

test("an edge with a gap beside it moves alone into the gap, up to the neighbour and not into it, and never away from it", () => {
  const gap = [{ label: "a", start: 0, end: 10 }, { label: "b", start: 15, end: 30 }];
  assert.deepEqual(spans(setEdgeAt(gap, 1, "start", 12, 30)), [[0, 10], [12, 30]]);
  assert.deepEqual(edited(setEdgeAt(gap, 1, "start", 12, 30)), [false, true]);
  assert.deepEqual(spans(setEdgeAt(gap, 1, "start", 10, 30)), [[0, 10], [10, 30]], "up to the neighbour's end");
  assert.equal(setEdgeAt(gap, 1, "start", 9, 30), gap, "not into the neighbour");
  assert.deepEqual(spans(setEdgeAt(gap, 0, "end", 14, 30)), [[0, 14], [15, 30]]);
  assert.equal(setEdgeAt(gap, 0, "end", 16, 30), gap);
  assert.equal(setEdgeAt(gap, 1, "start", 17, 30), gap, "away from the gap would widen it (S15P31E109-883)");
  assert.equal(setEdgeAt(gap, 0, "end", 8, 30), gap);
});

test("여기서 시작·끝 unconfirm the steps they touched and clear their photos, like every other move", () => {
  const next = setEdgeAt(confirmedAll(), 1, "start", 50, DUR);
  assert.deepEqual(next.map((x) => !!x.confirmed), [false, false, true]);
  assert.deepEqual(next.map((x) => x.thumb), [undefined, undefined, "p"]);
  assert.equal(nextUnconfirmed(next, 1), 0, "…so 이어서 확인하기 goes back to them");
  assert.equal(fixes({ steps: next }), 2, "a moved boundary counts as a fix of both neighbours, as with the buttons");
});

test("the scene time is handled like a number: not a number, no such step, the grid time it already has, or a list that is not changed", () => {
  const steps = three();
  const frozen = JSON.stringify(steps);
  for (const t of [Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY]) assert.equal(setEdgeAt(steps, 1, "start", t, DUR), steps);
  assert.equal(setEdgeAt(steps, 9, "start", 50, DUR), steps, "no such step");
  assert.equal(setEdgeAt(steps, -1, "end", 50, DUR), steps);
  assert.equal(setEdgeAt(steps, 1, "start", 30, DUR), steps, "already there");
  assert.equal(setEdgeAt(steps, 1, "start", 30.2, DUR), steps, "30.2 snaps to 30: already there");
  assert.equal(setEdgeAt(steps, 1, "end", 200.1, DUR), steps);
  setEdgeAt(steps, 1, "start", 50, DUR);
  assert.equal(JSON.stringify(steps), frozen, "the list on screen is not changed");
  assert.equal(setEdgeAt([], 0, "start", 5, DUR).length, 0);
  assert.equal(canSetEdgeAt(steps, 1, "start", 50, DUR), true);
  assert.equal(canSetEdgeAt(steps, 1, "start", 30, DUR), false);
  assert.equal(canSetEdgeAt(steps, 1, "start", 0, DUR), false);
});

test("여기서 시작·끝 and the buttons agree: a press of d seconds equals the scene d seconds away, when the room is there", () => {
  for (const d of NUDGES) for (const edge of ["start", "end"] as const) {
    const steps = three();
    const pressed = nudgeEdge(steps, 1, edge, d, DUR);
    const scene = setEdgeAt(steps, 1, edge, steps[1][edge] + d, DUR);
    assert.deepEqual(spans(scene), spans(pressed), `${edge} ${d}`);
  }
});

test("a scene time next to a boundary that is off the 0.5 s grid snaps to the grid like the buttons do", () => {
  const odd = [{ label: "a", start: 0, end: 12.37 }, { label: "b", start: 12.37, end: 40 }];
  assert.deepEqual(spans(setEdgeAt(odd, 1, "start", 20.2, 40)), [[0, 20], [20, 40]]);
  assert.equal(setEdgeAt(odd, 1, "start", 12.4, 40)[1].start, 12.5, "12.4 snaps to 12.5; the boundary was 12.37");
  assert.equal(setEdgeAt(odd, 1, "start", 12.2, 40)[1].start, 12, "12.2 snaps to 12");
});

// ---- 여기서 나누기 ----
test("여기서 나누기 cuts the step at the scene on screen, on the 0.5 s grid, both halves keep the name", () => {
  const steps = three();
  const next = splitAt(steps, 1, 77.2);                                     // 77.2 snaps to 77
  assert.deepEqual(spans(next), [[0, 30], [30, 77], [77, 200], [200, 300]]);
  assert.deepEqual(next.map((x) => x.label), ["a", "b", "b", "c"]);
  assert.deepEqual(spans(splitAt(steps, 1, 77.3)), [[0, 30], [30, 77.5], [77.5, 200], [200, 300]], "77.3 snaps up to 77.5");
  assert.ok(serverAcceptsSplit(steps, next));
  assert.ok(validList(next));
});

test("여기서 나누기 marks both halves fixed and unconfirmed and clears their photos; the other steps are as they were", () => {
  const steps = confirmedAll();
  const next = splitAt(steps, 1, 100);
  assert.deepEqual(next.map((x) => !!x.edited), [false, true, true, false]);
  assert.deepEqual(next.map((x) => !!x.confirmed), [true, false, false, true]);
  assert.deepEqual(next.map((x) => x.thumb), ["p", undefined, undefined, "p"]);
  assert.equal(next[2].wrong, false);
  assert.equal(fixes({ steps: next }), 2);
});

test("여기서 나누기 needs 1 s on both sides: a scene too close to either end of the step, or outside it, cuts nothing", () => {
  const steps = three();                                                    // the middle step is 30–200
  assert.equal(splitAt(steps, 1, 30), steps, "at the start");
  assert.equal(splitAt(steps, 1, 30.5), steps, "0.5 s from the start");
  assert.equal(splitAt(steps, 1, 30.7), steps, "30.7 snaps to 30.5");
  assert.deepEqual(spans(splitAt(steps, 1, 31)), [[0, 30], [30, 31], [31, 200], [200, 300]], "exactly 1 s is fine");
  assert.equal(splitAt(steps, 1, 200), steps, "at the end");
  assert.equal(splitAt(steps, 1, 199.5), steps, "0.5 s from the end");
  assert.deepEqual(spans(splitAt(steps, 1, 199)), [[0, 30], [30, 199], [199, 200], [200, 300]]);
  assert.equal(splitAt(steps, 1, 10), steps, "before the step");
  assert.equal(splitAt(steps, 1, 250), steps, "after the step");
  assert.equal(splitAt(steps, 1, -4), steps);
  for (const t of [Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY]) assert.equal(splitAt(steps, 1, t), steps);
  assert.equal(splitAt(steps, 7, 50), steps, "no such step");
  // a step shorter than 2 s cannot be cut anywhere; a 2 s step only in the middle
  const short = [{ label: "a", start: 0, end: 1.5 }];
  for (const t of [0.5, 0.75, 1, 1.5]) assert.equal(splitAt(short, 0, t), short, `1.5 s step at ${t}`);
  const two = [{ label: "a", start: 0, end: 2 }];
  assert.deepEqual(spans(splitAt(two, 0, 1)), [[0, 1], [1, 2]]);
  assert.equal(splitAt(two, 0, 0.5), two);
  assert.equal(splitAt(two, 0, 1.5), two);
});

test("여기서 나누기 greys out exactly where it cuts nothing, and does not change the list on screen", () => {
  const steps = three();
  const frozen = JSON.stringify(steps);
  assert.equal(canSplitAt(steps, 1, 100), true);
  assert.equal(canSplitAt(steps, 1, 30.5), false);
  assert.equal(canSplitAt(steps, 1, 199.5), false);
  assert.equal(canSplitAt(steps, 0, 100), false, "100 s is not inside the first step (0–30)");
  assert.equal(canSplitAt(steps, 2, 250), true);
  splitAt(steps, 1, 100);
  assert.equal(JSON.stringify(steps), frozen);
  for (let t = -5; t <= 305; t += 0.31) for (const i of [0, 1, 2]) {
    const next = splitAt(steps, i, t);
    if (next === steps) continue;
    assert.ok(serverAcceptsSplit(steps, next) && validList(next), `${i} ${t}`);
    const at = Math.round(t * 2) / 2;
    assert.deepEqual([next[i].end, next[i + 1].start], [at, at], `${i} ${t}`);
  }
});

test("the cut in the middle (더 보기) still cuts at the whole second nearest the middle, the same way as before", () => {
  const steps = three();                                                    // 30–200: the middle is 115
  const mid = editStep(steps, "split", 1);
  assert.deepEqual(spans(mid), [[0, 30], [30, 115], [115, 200], [200, 300]]);
  assert.deepEqual(spans(editStep([{ label: "a", start: 0, end: 5 }], "split", 0)), [[0, 3], [3, 5]], "2.5 rounds up");
  assert.equal(editStep([{ label: "a", start: 0, end: 1 }], "split", 0).length, 1, "a 1 s step cannot be cut");
  assert.equal(editStep([{ label: "a", start: 0, end: 2 }], "split", 0).length, 2);
  assert.ok(serverAcceptsSplit(steps, mid));
  // the cut at the scene and the cut in the middle make the same list when the scene is the middle
  assert.deepEqual(splitAt(steps, 1, 115), mid);
});

// ---- the history and the journal the screen writes ----
test("여기서 시작·끝: rapid changes each undo once and preserve valid boundary journal operations", () => {
  const steps = three();
  const a = setEdgeAt(steps, 1, "start", 50, DUR);
  const b = setEdgeAt(a, 1, "start", 52, DUR);
  let h = record(emptyHistory(), entryOf(steps, a, "boundary_move", WHAT.start, "nudge:1:start"), 1000);
  h = record(h, entryOf(a, b, "boundary_move", WHAT.start, "nudge:1:start"), 1800);
  assert.equal(h.past.length, 2, "the same edge changed twice needs two undos");
  assert.deepEqual(opsOf(h.past).map((o) => o.kind), ["boundary_move", "boundary_move"], "both changes are in the journal, in order");
  for (const op of opsOf(h.past)) assert.ok(serverAcceptsBoundaryMove(op.before, op.after));
  const back = undo(h, b);
  assert.deepEqual(spans(back!.steps), spans(a));
  assert.ok(canRedo(back!.history) && canUndo(back!.history));
  assert.deepEqual(spans(undo(back!.history, back!.steps)!.steps), spans(steps));
  assert.deepEqual(spans(redo(back!.history, back!.steps)!.steps), spans(b));
  // the other edge is another entry
  const c = setEdgeAt(b, 1, "end", 120, DUR);
  h = record(h, entryOf(b, c, "boundary_move", WHAT.end, "nudge:1:end"), 1900);
  assert.equal(h.past.length, 3);
});

test("what the screen records for 여기서 나누기: one split change the journal accepts, undone in one step", () => {
  const steps = three();
  const next = splitAt(steps, 1, 100);
  const h = record(emptyHistory(), entryOf(steps, next, "split", WHAT.split), 1000);
  assert.equal(h.past.length, 1);
  const [op] = opsOf(h.past);
  assert.equal(op.kind, "split");
  assert.ok(serverAcceptsSplit(op.before, op.after));
  assert.deepEqual(spans(undo(h, next)!.steps), spans(steps));
  // a split that cut nothing is not recorded: the same list is never committed (the screen checks it) and an empty entry would be dropped
  assert.equal(record(emptyHistory(), entryOf(steps, steps, "split", WHAT.split), 1000).past.length, 0);
});

test("a step that was only looked at and then split or moved is counted as fixed, one that was only confirmed is not", () => {
  assert.equal(fixes({ steps: confirmStep(three(), 1) }), 0);
  assert.equal(fixes({ steps: splitAt(confirmStep(three(), 1), 1, 100) }), 2);
  assert.equal(fixes({ steps: setEdgeAt(confirmStep(three(), 1), 1, "start", 100, DUR) }), 2);
});

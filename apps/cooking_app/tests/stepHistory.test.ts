// Undo / redo of the step edits: push, undo, redo, one entry per action, full draft history, and that the marks and the fix count
// follow the list that is on screen after an undo.
import assert from "node:assert/strict";
import { test } from "node:test";
import { deleteSegment, editStep, fixes, moveBoundary } from "../src/lib/domain";
import { canRedo, canResetToFirst, canUndo, emptyHistory, entryOf, nextRedo, nextUndo, opsOf, pointOf, record, redo, sameSteps, sameWire, since, undo, undoAll, undoTo } from "../src/lib/stepHistory";
import { confirmStep, nudgeEdge } from "../src/lib/stepreview";
import type { Step } from "../src/lib/types";

const DUR = 300;
const four = (): Step[] => [
  { label: "a", start: 0, end: 30 }, { label: "b", start: 30, end: 100 }, { label: "c", start: 100, end: 200 }, { label: "d", start: 200, end: 300 },
];
const labels = (steps: Step[]) => steps.map((x) => x.label).join("");
const t0 = 1_000_000;

test("record puts an edit on the history, empties the redo side, and ignores an edit that changed nothing", () => {
  let h = emptyHistory();
  const a = four(), b = moveBoundary(a, 1, 40);
  h = record(h, entryOf(a, b, "boundary_move", "경계"), t0);
  assert.equal(h.past.length, 1);
  assert.ok(canUndo(h) && !canRedo(h));
  assert.equal(record(h, entryOf(b, b, "boundary_move", "그대로"), t0 + 5), h, "no change: the same history comes back");
  // a mark-only change is an entry with no journal op
  const c = confirmStep(b, 0);
  const h2 = record(h, entryOf(b, c, "label_change", "맞아요"), t0 + 9000);
  assert.equal(h2.past.length, 2);
  assert.deepEqual(h2.past[1].ops, []);
  assert.equal(h2.past[1].fix, false, "a plain confirmation is not a fix");
  // an undo, then a new edit: nothing left to redo
  const u = undo(h2, c)!;
  assert.ok(canRedo(u.history));
  const d = nudgeEdge(b, 2, "end", 1, DUR);
  assert.equal(record(u.history, entryOf(b, d, "boundary_move", "끝", "x"), t0 + 20000).future.length, 0);
});

test("entryOf: a journal op only when a time or a name changed; fix is false for a confirmation alone", () => {
  const a = four();
  const moved = moveBoundary(a, 1, 40);
  const e = entryOf(a, moved, "boundary_move", "경계");
  assert.equal(e.ops.length, 1);
  assert.equal(e.ops[0].kind, "boundary_move");
  assert.equal(e.fix, true);
  const confirmed = confirmStep(a, 2);
  const c = entryOf(a, confirmed, "label_change", "맞아요");
  assert.deepEqual([c.ops.length, c.fix], [0, false]);
  const wrong = a.map((x, i) => (i === 1 ? { ...x, wrong: true } : x));
  const w = entryOf(a, wrong, "label_change", "틀렸어요");
  assert.deepEqual([w.ops.length, w.fix], [0, true], "a wrong mark is a fix, but the journal has nothing for it");
});

test("undo puts back the whole list, marks included, and redo does the edit again", () => {
  let h = emptyHistory();
  // 1, 3 confirmed; moving the boundary between step 1 and 2 takes both confirmations away (the -573 rule)
  let steps = confirmStep(confirmStep(four(), 1), 2);
  const before = steps;
  steps = moveBoundary(steps, 2, 110);
  assert.equal(steps[1].confirmed, false);
  assert.equal(steps[2].confirmed, false);
  assert.equal(fixes({ steps }), 2);
  h = record(h, entryOf(before, steps, "boundary_move", "경계"), t0);
  const u = undo(h, steps)!;
  assert.equal(sameSteps(u.steps, before), true);
  assert.deepEqual(u.steps.map((x) => !!x.confirmed), [false, true, true, false], "the confirmations come back");
  assert.equal(fixes({ steps: u.steps }), 0, "the fix count follows the list: no fix any more");
  assert.equal(u.entries.length, 1);
  assert.equal(nextRedo(u.history), "경계");
  const r = redo(u.history, u.steps)!;
  assert.equal(sameSteps(r.steps, steps), true);
  assert.equal(fixes({ steps: r.steps }), 2);
  assert.equal(canUndo(r.history), true);
  assert.equal(canRedo(r.history), false);
  assert.equal(undo(emptyHistory(), steps), null);
  assert.equal(redo(emptyHistory(), steps), null);
});

test("undo keeps the list that was on screen (with its photos) for the redo", () => {
  const a = four();
  const b = moveBoundary(a, 1, 40);
  let h = record(emptyHistory(), entryOf(a, b, "boundary_move", "경계"), t0);
  const withPhotos = b.map((x, i) => ({ ...x, thumb: `p${i}` }));   // the photos came in after the edit
  const u = undo(h, withPhotos)!;
  assert.equal(u.history.future[0].after[1].thumb, "p1");
  h = u.history;
  assert.equal(redo(h, u.steps)!.steps[1].thumb, "p1");
});

test("ten rapid presses of the same control undo one by one and redo in order", () => {
  let h = emptyHistory();
  let s = four();
  const original = s;
  for (let i = 0; i < 10; i++) {
    const next = nudgeEdge(s, 1, "end", 0.5, DUR);
    h = record(h, entryOf(s, next, "boundary_move", "끝 옮기기", "nudge:1:end"), t0 + i * 100);
    s = next;
  }
  assert.equal(h.past.length, 10);
  for (let remaining = 9; remaining >= 0; remaining--) {
    const u = undo(h, s)!;
    assert.equal(u.entries.length, 1);
    assert.equal(opsOf(u.entries).length, 1, "retract only this action from the review journal");
    h = u.history; s = u.steps;
    assert.equal(s[1].end, 100 + remaining * 0.5);
  }
  assert.deepEqual(s, original);
  assert.equal(canUndo(h), false);
  for (let i = 1; i <= 10; i++) {
    const r = redo(h, s)!; h = r.history; s = r.steps;
    assert.equal(s[1].end, 100 + i * 0.5);
  }
});

test("a fresh rapid edit after undo discards redo and preserves each prior action", () => {
  let h = emptyHistory();
  const a = four();
  const b = nudgeEdge(a, 1, "end", 0.5, DUR), c = nudgeEdge(b, 1, "end", 0.5, DUR);
  h = record(h, entryOf(a, b, "boundary_move", "끝 옮기기", "k"), t0);
  h = record(h, entryOf(b, c, "boundary_move", "끝 옮기기", "k"), t0 + 1400);
  assert.equal(h.past.length, 2);
  assert.equal(h.past[1].at, t0 + 1400);
  assert.equal(h.past[0].fix, true);
  const u = undo(h, c)!;
  const d = nudgeEdge(u.steps, 1, "end", -0.5, DUR);
  h = record(u.history, entryOf(u.steps, d, "boundary_move", "끝 옮기기", "k"), t0 + 1450);
  assert.equal(h.past.length, 2);
  assert.equal(canRedo(h), false);
  assert.deepEqual(undo(h, d)!.steps, b);
});

test("all current draft edits remain reachable beyond the old fifty-entry limit", () => {
  let h = emptyHistory();
  let s = four();
  const original = s;
  for (let i = 0; i < 100; i++) {
    const next = s.map((x, j) => (j === 0 ? { ...x, label: `n${i}` } : x));
    h = record(h, entryOf(s, next, "label_change", `이름 ${i}`), t0 + i * 10_000);
    s = next;
  }
  assert.equal(h.past.length, 100);
  assert.equal(canResetToFirst(h, original), true);
  for (let i = 99; i >= 0; i--) {
    const u = undo(h, s)!; h = u.history; s = u.steps;
    assert.equal(s[0].label, i ? `n${i - 1}` : "a");
  }
  assert.deepEqual(s, original);
});

test("undoTo takes a whole session back, oldest journal op first, and each entry can be redone in order", () => {
  let h = emptyHistory();
  let s = four();
  const edit = (next: Step[], what: string, at: number) => { h = record(h, entryOf(s, next, "boundary_move", what), at); s = next; };
  edit(moveBoundary(s, 1, 40), "경계 1", t0);                // outside the session
  const mark = h.past.length;                                // the fix view opens here
  edit(moveBoundary(s, 2, 120), "경계 2", t0 + 10_000);
  edit(editStep(s, "split", 3), "나누기", t0 + 20_000);
  edit(confirmStep(s, 2), "맞아요", t0 + 30_000);
  assert.deepEqual(since(h, mark), { count: 3, fixed: true });
  const before = labels(s);
  const out = undoTo(h, mark, s)!;
  assert.equal(out.steps.length, 4, "the split is gone");
  assert.equal(out.steps[0].end, 40, "back to the list after the first edit");
  assert.deepEqual(out.entries.map((e) => e.what), ["경계 2", "나누기", "맞아요"], "chronological order, for the journal");
  assert.equal(opsOf(out.entries).length, 2);
  assert.equal(out.history.past.length, mark);
  assert.equal(nextRedo(out.history), "경계 2", "the oldest taken back comes back first");
  let cur = out.steps, hist = out.history;
  for (const what of ["경계 2", "나누기", "맞아요"]) {
    const r = redo(hist, cur)!;
    assert.equal(nextUndo(r.history), what);
    cur = r.steps; hist = r.history;
  }
  assert.equal(labels(cur), before);
  assert.equal(sameSteps(cur, s), true);
  assert.equal(undoTo(h, h.past.length, s), null, "nothing after that point");
});

test("undoAll goes back to the first list; canResetToFirst needs every edit since the AI's split to be on the history", () => {
  const first = four().map(({ label, start, end }) => ({ label, start, end }));
  let h = emptyHistory();
  let s = four();
  assert.equal(canResetToFirst(h, first), false, "nothing was edited");
  const edit = (next: Step[], what: string, at: number) => { h = record(h, entryOf(s, next, "boundary_move", what), at); s = next; };
  edit(moveBoundary(s, 1, 40), "a", t0);
  edit(editStep(s, "merge", 2), "b", t0 + 10_000);
  assert.equal(canResetToFirst(h, first), true);
  assert.equal(canResetToFirst(h, undefined), false);
  assert.equal(canResetToFirst(h, []), false);
  const out = undoAll(h, s)!;
  assert.equal(sameWire(out.steps, first as Step[]), true);
  assert.equal(out.history.past.length, 0);
  assert.equal(out.history.future.length, 2);
  assert.equal(canResetToFirst(out.history, first), false, "already there");
  // the history of a screen opened on steps that were edited before: it does not start from the AI's split
  const late = record(emptyHistory(), entryOf(s, moveBoundary(s, 2, 150), "boundary_move", "c"), t0);
  assert.equal(canResetToFirst(late, first), false);
});

test("undoing every step of a mixed session ends at the start with the original marks", () => {
  const start = confirmStep(four(), 0);
  let h = emptyHistory();
  let s = start;
  const edit = (next: Step[], kind: "boundary_move" | "label_change" | "split" | "merge" | "delete", what: string, at: number) => { h = record(h, entryOf(s, next, kind, what), at); s = next; };
  edit(moveBoundary(s, 1, 50), "boundary_move", "경계", t0);
  edit(s.map((x, i) => (i === 0 ? { ...x, label: "새 이름", edited: true, confirmed: false } : x)), "label_change", "이름", t0 + 10_000);
  edit(editStep(s, "split", 2), "split", "나누기", t0 + 20_000);
  edit(deleteSegment(s, 0), "delete", "삭제", t0 + 30_000);
  edit(s.map((x, i) => (i === 0 ? { ...x, wrong: true, confirmed: false } : x)), "label_change", "틀렸어요", t0 + 40_000);
  assert.ok(fixes({ steps: s }) >= 3);
  const out = undoAll(h, s)!;
  assert.equal(sameSteps(out.steps, start), true);
  assert.equal(fixes({ steps: out.steps }), 0);
  assert.equal(out.steps[0].confirmed, true, "the first step is confirmed again");
  assert.equal(opsOf(out.entries).length, 4, "four of the five edits are in the journal (the wrong mark is not)");
});

test("pointOf: where the video goes after an undo or a redo", () => {
  const a = four();
  assert.equal(pointOf(a, a), null);
  assert.equal(pointOf(a, moveBoundary(a, 1, 40)), 40, "a moved start: that start");
  assert.equal(pointOf(moveBoundary(a, 1, 40), a), 30, "and back");
  assert.equal(pointOf(a, nudgeEdge(a, 2, "end", -1, DUR)), 199, "a moved end: that end");
  assert.equal(pointOf(a, a.map((x, i) => (i === 2 ? { ...x, label: "x" } : x))), 100, "a name: the step's start");
  assert.equal(pointOf(a, confirmStep(a, 1)), 30, "a mark: the step's start");
  const split = editStep(a, "split", 1);
  assert.equal(pointOf(split, a), 65, "a split taken back: where the cut was");
  assert.equal(pointOf(a, split), 65, "and done again");
  const noLast = deleteSegment(a, 3);
  assert.equal(pointOf(noLast, a), 200, "a deleted last step taken back: the start of the step that came back");
  assert.equal(pointOf(a, noLast), 200, "and deleted again: where the deleted step began (the step before it took its time over, S15P31E109-905)");
  assert.equal(pointOf(deleteSegment(a, 1), a), 30, "a deleted middle step taken back: its start");
  assert.equal(pointOf([], a), 0);
});

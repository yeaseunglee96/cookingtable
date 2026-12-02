// S15P31E109-800 (제품 책임자): while a step is being fixed, a light tap on another step's bar of the timeline (or 이전 단계 / 다음 단계) finishes it the way
// 완료 does and opens the fix view of that step; a line with 되돌리기 follows. These test the pure parts (lib/stepjump.ts: tap or drag, which step, what to ask,
// what to say), how they meet the undo history (lib/stepHistory.ts) the way the screen uses it, and, from the source text as tests/reviewlayout.test.ts does
// because the screens need a device, that the timeline and the screen are wired the way the decisions say.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { canUndo, emptyHistory, entryOf, record, since, undoTo } from "../src/lib/stepHistory";
import {
  backText, EMPTY_NAME_ASK, isTap, JUMP_GUARD_MS, JUMP_NOTICE_MS, jumpedText, jumpNotice, jumpPlan, KNOB_PX, neighbourStep, TAP_MAX_MOVE, TAP_MAX_MS, throughHandle, travelled,
} from "../src/lib/stepjump";
import { confirmStep, nudgeEdge, WHAT } from "../src/lib/stepreview";
import type { Step } from "../src/lib/types";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8");
const at = (text: string, needle: string) => {
  const i = text.indexOf(needle);
  assert.ok(i >= 0, `not found: ${needle}`);
  return i;
};

// ---- a tap, not a drag ----
test("800 a tap: the finger moved less than 10 px in any direction and stayed down less than half a second", () => {
  assert.equal(TAP_MAX_MOVE, 10);
  assert.equal(TAP_MAX_MS, 500);
  assert.equal(isTap({ dx: 0, dy: 0, ms: 80 }), true, "a light touch");
  assert.equal(isTap({ dx: 3, dy: 4, ms: 120 }), true, "5 px: a finger never lands and lifts at exactly the same point");
  assert.equal(isTap({ dx: 7, dy: 7, ms: 100 }), true, "9.9 px along the diagonal is still a tap");
  assert.equal(isTap({ dx: -9, dy: 0, ms: 50 }), true, "to the left as well");
  assert.equal(isTap({ dx: 0, dy: 9.9, ms: 50 }), true, "and up or down");
});

test("800 not a tap: 10 px or more of movement, a drag, a scroll, or a long press", () => {
  assert.equal(isTap({ dx: 10, dy: 0, ms: 100 }), false, "exactly 10 px is already a move");
  assert.equal(isTap({ dx: 6, dy: 8, ms: 100 }), false, "10 px on the diagonal");
  assert.equal(isTap({ dx: -11, dy: 0, ms: 100 }), false, "to the left");
  assert.equal(isTap({ dx: 40, dy: 2, ms: 150 }), false, "a drag along the bar");
  assert.equal(isTap({ dx: 0, dy: 30, ms: 200 }), false, "the page being scrolled");
  assert.equal(isTap({ dx: 0, dy: 0, ms: 499 }), true, "just short of half a second is still a tap");
  assert.equal(isTap({ dx: 0, dy: 0, ms: 500 }), false, "half a second is a long press, as on Android and iOS");
  assert.equal(isTap({ dx: 0, dy: 0, ms: 2000 }), false);
  for (const bad of [Number.NaN, Number.POSITIVE_INFINITY]) {
    assert.equal(isTap({ dx: bad, dy: 0, ms: 50 }), false, "a number that is not a distance is no tap");
    assert.equal(isTap({ dx: 0, dy: bad, ms: 50 }), false);
    assert.equal(isTap({ dx: 0, dy: 0, ms: bad }), false);
  }
});

test("800 how far a finger went: the larger of the gesture's count and the distance between where it came down and where it was lifted", () => {
  // a browser reports no move while the finger stays within its touch slop: the gesture says 0 although the finger was lifted 12 px away
  assert.deepEqual(travelled({ dx: 0, dy: 0 }, { x: 100, y: 50 }, { x: 112, y: 50 }), { dx: 12, dy: 0 });
  assert.equal(isTap({ ...travelled({ dx: 0, dy: 0 }, { x: 100, y: 50 }, { x: 112, y: 50 }), ms: 60 }), false, "so 12 px is not a tap, as the person sees it");
  assert.equal(isTap({ ...travelled({ dx: 0, dy: 0 }, { x: 100, y: 50 }, { x: 105, y: 53 }), ms: 60 }), true, "5.8 px is");
  // moves that were reported count as before, also when the finger came back to where it started
  assert.deepEqual(travelled({ dx: 30, dy: 2 }, { x: 100, y: 50 }, { x: 101, y: 50 }), { dx: 30, dy: 2 });
  assert.deepEqual(travelled({ dx: 0, dy: 0 }, { x: 100, y: 50 }, { x: 100, y: 50 }), { dx: 0, dy: 0 });
  // no positions, or ones that are not numbers: only the gesture's own count
  assert.deepEqual(travelled({ dx: 4, dy: 1 }), { dx: 4, dy: 1 });
  assert.deepEqual(travelled({ dx: 4, dy: 1 }, { x: 0, y: 0 }), { dx: 4, dy: 1 });
  assert.deepEqual(travelled({ dx: 4, dy: 1 }, { x: Number.NaN, y: 0 }, { x: 50, y: 0 }), { dx: 4, dy: 1 });
  assert.deepEqual(travelled({ dx: 4, dy: 1 }, { x: 0, y: 0 }, { x: Number.POSITIVE_INFINITY, y: 0 }), { dx: 4, dy: 1 });
});

// ---- a tap beside a handle ----
test("800 a tap on a handle's grab area counts for the step it lands on, clear of the handle's own line", () => {
  // the handle between steps 2 and 3 (indexes): the step on its left is 2, on its right 3
  const tap = { dx: 1, dy: 0, ms: 70, left: 2, right: 3 };
  assert.equal(throughHandle({ ...tap, offset: -15, focus: 3 }), 2, "step 3 is being fixed: a tap on step 2's side goes to step 2");
  assert.equal(throughHandle({ ...tap, offset: 15, focus: 2 }), 3, "step 2 is being fixed: a tap on step 3's side goes to step 3");
  assert.equal(throughHandle({ ...tap, offset: 15, focus: 3 }), null, "a tap inside the step being fixed is nothing new");
  assert.equal(throughHandle({ ...tap, offset: -15, focus: 2 }), null);
  // the handle itself: within KNOB_PX of its line
  assert.equal(KNOB_PX, 12);
  for (const offset of [0, 5, -5, 12, -12]) assert.equal(throughHandle({ ...tap, offset, focus: 3 }), null, `offset ${offset} is the handle`);
  assert.equal(throughHandle({ ...tap, offset: -12.1, focus: 3 }), 2);
  assert.equal(throughHandle({ ...tap, offset: 22, focus: 2 }), 3, "as far out as the 44 px grab area goes");
  // a drag or a long press that started there is not a tap
  assert.equal(throughHandle({ ...tap, offset: -15, focus: 3, dx: 10 }), null);
  assert.equal(throughHandle({ ...tap, offset: -15, focus: 3, ms: 500 }), null);
  assert.equal(throughHandle({ ...tap, offset: Number.NaN, focus: 3 }), null);
  // never a step that is not there
  assert.equal(throughHandle({ ...tap, left: -1, right: 0, offset: -15, focus: 0 }), null);
});

// ---- which step ----
test("800 the step before and after: nothing past the ends", () => {
  assert.equal(neighbourStep(6, 3, -1), 2);
  assert.equal(neighbourStep(6, 3, 1), 4);
  assert.equal(neighbourStep(6, 0, -1), null, "the first step has none before it");
  assert.equal(neighbourStep(6, 0, 1), 1);
  assert.equal(neighbourStep(6, 5, 1), null, "the last step has none after it");
  assert.equal(neighbourStep(6, 5, -1), 4);
  assert.equal(neighbourStep(1, 0, 1), null, "a single step has neither");
  assert.equal(neighbourStep(1, 0, -1), null);
  assert.equal(neighbourStep(6, 9, -1), null, "a step that is not there");
  assert.equal(neighbourStep(6, -1, 1), null);
  assert.equal(neighbourStep(6, 1.5, 1), null);
  assert.equal(neighbourStep(0, 0, 1), null);
});

test("800 what a request to go to another step does: nothing, ask about an empty name, or finish and go", () => {
  const ok = { count: 6, from: 2, nameEmpty: false };
  assert.deepEqual(jumpPlan({ ...ok, to: 4 }), { kind: "go", to: 4, finish: "complete" }, "the finish of 완료, no question");
  assert.deepEqual(jumpPlan({ ...ok, to: 1 }), { kind: "go", to: 1, finish: "complete" }, "backwards as well");
  assert.deepEqual(jumpPlan({ ...ok, to: 2 }), { kind: "stay" }, "the step on screen again: nothing new");
  assert.deepEqual(jumpPlan({ ...ok, to: 6 }), { kind: "stay" }, "a step that is not there");
  assert.deepEqual(jumpPlan({ ...ok, to: -1 }), { kind: "stay" });
  assert.deepEqual(jumpPlan({ ...ok, to: 3.5 }), { kind: "stay" });
  assert.deepEqual(jumpPlan({ ...ok, to: Number.NaN }), { kind: "stay" });
  assert.deepEqual(jumpPlan({ ...ok, from: null, to: 3 }), { kind: "stay" }, "no fix view is open");
  assert.deepEqual(jumpPlan({ ...ok, from: 7, to: 3 }), { kind: "stay" }, "the step on screen is gone");
  // the one thing that is asked: an empty name (완료 would not take it)
  assert.deepEqual(jumpPlan({ ...ok, to: 3, nameEmpty: true }), { kind: "ask", to: 3 });
  assert.deepEqual(jumpPlan({ ...ok, to: 3, nameEmpty: true, asked: true }), { kind: "go", to: 3, finish: "leave" }, "yes: leave the step as it is, not confirmed");
  assert.deepEqual(jumpPlan({ ...ok, to: 2, nameEmpty: true }), { kind: "stay" }, "no question when nothing would happen");
  assert.deepEqual(jumpPlan({ ...ok, to: 3, nameEmpty: false, asked: true }), { kind: "go", to: 3, finish: "complete" }, "a name that is there needs no answer");
});

test("800 the words: the question of the empty name, the line after a move, and the line after going back", () => {
  // 제품 책임자's words: "이름이 비어 있어요. 그대로 넘어갈까요?" (the sheet has a title and a body)
  assert.equal(`${EMPTY_NAME_ASK.title}. ${EMPTY_NAME_ASK.body.split("\n")[0]}`, "이름이 비어 있어요. 그대로 넘어갈까요?");
  assert.equal(EMPTY_NAME_ASK.confirm, "그대로 넘어가기");
  assert.notEqual(EMPTY_NAME_ASK.cancel, EMPTY_NAME_ASK.confirm);
  // 제품 책임자's words: "N단계 고친 내용을 저장했어요 · 되돌리기" (the button of the line says 되돌리기)
  assert.equal(jumpedText(2, true), "3단계 고친 내용을 저장했어요");
  assert.equal(jumpedText(0, false), "1단계를 확인했어요", "when nothing was changed it does not say that something was fixed");
  assert.equal(backText(2), "3단계 고치기로 돌아왔어요");
  assert.equal(JUMP_NOTICE_MS, 3000, "about 3 s");
  assert.ok(JUMP_GUARD_MS >= 500 && JUMP_GUARD_MS <= 1000, "a double tap counts as one");
});

// ---- the history: what 되돌리기 on the line takes back ----
const run = (): Step[] => [
  { label: "재료 손질하기", start: 0, end: 8 }, { label: "양파 볶기", start: 8, end: 16 }, { label: "고기 넣고 볶기", start: 16, end: 30 }, { label: "그릇에 담기", start: 30, end: 40 },
];

test("800 a move to another step after a fix: the line says it was saved, and 되돌리기 takes back the finish and nothing before it", () => {
  const steps0 = run();
  // the fix view of step 2 (index 1) opens: the history has nothing from it yet (the screen keeps that number as sessionMark)
  let h = emptyHistory();
  const mark = h.past.length;
  // the person moves its end by 1 s: an edit that is written at once and can be undone
  const moved = nudgeEdge(steps0, 1, "end", 1, 40);
  assert.notEqual(moved, steps0);
  h = record(h, entryOf(steps0, moved, "boundary_move", WHAT.end, "nudge:1:end"), 1000);
  // then a tap on another step's bar: the finish of 완료 (the step is confirmed), the line and its number
  const lenBefore = h.past.length;
  const finished = confirmStep(moved, 1);
  h = record(h, entryOf(moved, finished, "label_change", WHAT.done), 2000);
  const notice = jumpNotice({ from: 1, lenBefore, lenAfter: h.past.length, fixed: since(h, mark).fixed });
  assert.deepEqual(notice, { text: "2단계 고친 내용을 저장했어요", mark: 1 });
  // 되돌리기: only the finish goes (one entry), the step is as it was before the tap: its end moved, not confirmed
  const back = undoTo(h, notice!.mark, finished);
  assert.ok(back);
  assert.equal(back.entries.length, 1);
  assert.equal(back.entries[0].what, WHAT.done);
  assert.deepEqual(back.steps, moved);
  assert.ok(!back.steps[1].confirmed, "not confirmed: the finish is taken back");
  assert.equal(back.steps[1].end, 17, "the 1 s the person added is still there");
  assert.equal(back.history.past.length, 1, "the nudge is still on the history, so the person can go on");
  assert.equal(canUndo(back.history), true);
  assert.equal(back.history.future.length, 1, "and the finish can be done again");
});

test("800 a move after no change at all: the line says the step was confirmed; a step that was already confirmed leaves nothing to take back, so no line", () => {
  const steps0 = run();
  // opened and looked at, nothing changed: the finish only confirms
  let h = emptyHistory();
  const finished = confirmStep(steps0, 2);
  h = record(h, entryOf(steps0, finished, "label_change", WHAT.done), 1000);
  const notice = jumpNotice({ from: 2, lenBefore: 0, lenAfter: h.past.length, fixed: since(h, 0).fixed });
  assert.deepEqual(notice, { text: "3단계를 확인했어요", mark: 0 });
  // opened again after it was confirmed, nothing changed: the finish writes nothing (the history does not take an edit that changed nothing)
  const again = record(h, entryOf(finished, finished.map((x, j) => (j === 2 ? { ...x, wrong: false, confirmed: true } : x)), "label_change", WHAT.done), 2000);   // closeEdit maps only its own step
  assert.equal(again.past.length, h.past.length);
  assert.equal(jumpNotice({ from: 2, lenBefore: h.past.length, lenAfter: again.past.length, fixed: false }), null);
});

// ---- the timeline: what is wired how ----
test("800 the timeline: another step's bar takes only a tap and lets a scroll through; the handles and the fixed step's bar drag as they did", () => {
  const t = src("components", "Timeline.tsx");
  // the tap responder: claims the touch when it starts, never a move, gives it up to a scroll, and asks lib/stepjump whether it was a tap
  const tapFn = t.slice(at(t, "function tapResponder(i: number)"), at(t, "const segmentResponders"));
  assert.match(tapFn, /onStartShouldSetPanResponder: \(\) => true/);
  assert.match(tapFn, /onMoveShouldSetPanResponder: \(\) => false/, "a finger that moves is not asked for");
  assert.match(tapFn, /onPanResponderTerminationRequest: \(\) => true/, "the page can take the touch to scroll");
  assert.match(tapFn, /isTap\(\{ \.\.\.travelled\(g, downPage, \{ x: e\.nativeEvent\.pageX, y: e\.nativeEvent\.pageY \}\), ms: Date\.now\(\) - downAt \}\)/, "the place it was lifted counts as well");
  assert.match(tapFn, /onPanResponderTerminate: \(\) => setTouched\(null\)/, "a scroll that took the touch is no tap: nothing is called");
  assert.equal([...tapFn.matchAll(/onTap\?\.\(/g)].length, 1, "called in one place: the release of a tap");
  // the three drags are untouched: they keep the touch even inside a ScrollView, and turn the finger into a time as before
  assert.equal([...t.matchAll(/onPanResponderTerminationRequest: \(\) => false/g)].length, 3);
  assert.equal([...t.matchAll(/xToTime\(scale, x0 \+ g\.dx\)/g)].length, 3);
  assert.match(t, /onMoveShouldSetPanResponder: \(_, g\) => Math\.abs\(g\.dx\) > 5/, "the bar of the step being fixed still drags after 5 px");
  // which bar gets which: the step being fixed its drag, every other one the tap (only when the screen listens: onTap), the review list its Pressable
  const bars = t.slice(at(t, "const goes = !can(i) && !!onTap;"), at(t, "{w ? steps.slice(1)"));
  assert.match(bars, /can\(i\) \? segmentResponder\(i\)\.panHandlers : goes \? tapResponder\(i\)\.panHandlers : \{\}/);
  assert.match(bars, /accessibilityRole: "button" as const/);
  assert.match(bars, /name: "activate"/, "a screen reader can do what a tap does");
  assert.match(t, /if \(!can\(i\) && onPick\) \{/, "the review list's bars are still buttons of their own");
  // the review list passes no onTap, so nothing there changes
  assert.match(src("app", "result.tsx"), /onTap=\{editing \? \(i\) => void jumpTo\(i\) : undefined\}/);
});

test("800 a tap beside a handle: only the release of a handle looks at it, and the handle's line and knob are drawn only", () => {
  const t = src("components", "Timeline.tsx");
  const handle = t.slice(at(t, "function responder(i: number)"), at(t, "function tapResponder"));
  assert.match(handle, /downAt = Date\.now\(\); downX = e\.nativeEvent\.locationX; downPage = \{ x: e\.nativeEvent\.pageX, y: e\.nativeEvent\.pageY \};/);
  assert.match(handle, /throughHandle\(\{ \.\.\.travelled\(g, downPage, \{ x: e\.nativeEvent\.pageX, y: e\.nativeEvent\.pageY \}\), ms: Date\.now\(\) - downAt, offset: downX - GRAB \/ 2, left: i - 1, right: i, focus: f \}\)/);
  assert.match(handle, /onPanResponderRelease: \(e, g\) => \{\s*const st = latest;\s*live\.current\.onCommit\(before, st, "boundary_move"\);\s*live\.current\.onSeek\(st\[i\]\.start\);\s*setDrag\(null\);/,
    "the release does what it did, then asks");
  assert.match(handle, /if \(to !== null\) tap\?\.\(to\);/, "and the step it found is the one that is gone to");
  assert.match(t, /<View pointerEvents="none" style=\{\[st\.line,/);
  assert.match(t, /<View pointerEvents="none" style=\{\[st\.knob,/);
  // the same grab area as before
  assert.match(t, /const GRAB = 44;/);
  assert.match(t, /grab: \{ position: "absolute", top: -8, width: GRAB, height: 60,/);
});

// ---- the screen: one finish, one place ----
test("800 the screen moves on with the finish of 완료: closeEdit, no second implementation", () => {
  const r = src("app", "result.tsx");
  const jump = r.slice(at(r, "const jumpTo = async (to: number)"), at(r, "const goStep ="));
  // everything that finishes a step is in closeEdit; the move only decides and calls it
  assert.match(jump, /await closeEdit\(plan\.finish === "complete", plan\.to\)/);
  assert.ok(!/commit\(|confirmStep|recordReviewChange|setDraft|putHist|label_change/.test(jump), "the move does not write anything itself");
  // the one question is asked only for an empty name, with the words of lib/stepjump
  assert.equal([...jump.matchAll(/ask\(/g)].length, 1);
  assert.match(jump, /plan\.kind === "ask"[\s\S]*ask\(\{ \.\.\.EMPTY_NAME_ASK/);
  assert.match(jump, /nameEmpty: !nameValue\.trim\(\)/);
  // no second tap too soon, none while an edit is being saved
  assert.match(jump, /busy \|\| bulk \|\| savingRef\.current \|\| Date\.now\(\) - lastJump\.current < JUMP_GUARD_MS/);
  // closeEdit: the finish is the same lines as before; only the end differs (the other step's fix view, with the video paused on its first frame)
  const close = r.slice(at(r, "async function closeEdit(confirmIt: boolean, to?: number)"), at(r, "const fixDone"));
  assert.match(close, /if \(typed && nameValue !== x\.label\) next = next\.map\(\(y, j\) => \(j === i \? \{ \.\.\.y, label: nameValue, edited: true, confirmed: false \} : y\)\);/);
  assert.match(close, /if \(confirmIt\) next = next\.map\(\(y, j\) => \(j === i \? \{ \.\.\.y, wrong: false, confirmed: true \} : y\)\);/);
  assert.match(close, /commit\(next, "label_change", confirmIt \? WHAT\.done : WHAT\.rename, \{ from: base \}\)/);
  assert.match(close, /openFix\(to, \{ still: true \}\)/);
  assert.match(close, /if \(notice\) setUndoBar\(\{ text: notice\.text, len: histRef\.current\.past\.length, step: i, back \}\)/);
  assert.match(r, /if \(o\.still\) goTo\(x\.start, false\);/, "the video goes to the first frame of the step and stays there");
  assert.match(r, /setPreviewing\(!o\.still\)/, "and is not looped");
  // the ways out of the fix view that were there are the same
  assert.match(r, /const fixDone = \(i: number\) => \{ if \(i === open\) void closeEdit\(true\); \};/);
  assert.equal([...r.matchAll(/void closeEdit\(false\)/g)].length, 2, "the list arrow and the Android back key");
});

test("800 the line after a move: about 3 s, and 되돌리기 takes back the finish only and opens the step it came from, as it was", () => {
  const r = src("app", "result.tsx");
  assert.match(r, /ms=\{undoBar\.back \? JUMP_NOTICE_MS : undefined\} onPress=\{undoBar\.back \? undoJump : undoSession\}/);
  // shown while the other step's fix view is open and nothing was edited since; the older line (after 완료) while the fix view is closed
  assert.match(r, /undoBar && hist\.past\.length === undoBar\.len && \(undoBar\.back \? open === undoBar\.back\.to : open === null\)/);
  const undoJump = r.slice(at(r, "const undoJump = () =>"), at(r, "const resetToFirst"));
  assert.match(undoJump, /undoTo\(histRef\.current, b\.mark, steps\)/, "from the number the history had before the finish");
  assert.match(undoJump, /takeBack\(/, "the existing way to take an edit back: the journal is taken back with the steps");
  assert.match(undoJump, /setOpen\(b\.from\); setLook\(b\.from\); setPreviewing\(false\);/);
  assert.match(undoJump, /setNameBaseline\(b\.baseline\); sessionMark\.current = b\.session;/);
  // takeBack tells whether it worked, so that nothing opens when the journal could not take the finish out
  assert.match(r, /async function takeBack\(plan: Moved \| null, said = "되돌렸어요", what = plan\?\.entries\.at\(-1\)\?\.what, after\?: \(moved: Moved\) => void\): Promise<boolean>/);
  assert.match(r, /showResult\(was, plan\.steps, said, what\);\s*after\?\.\(plan\);\s*return true;/);
});

// ---- the editor: the buttons ----
test("800 이전 단계 / 다음 단계 sit on top of the step card, two equal buttons, greyed out at the ends and while an edit is saved", () => {
  const e = src("components", "StepEditor.tsx");
  const card = e.slice(at(e, "{/* what this step is:"), at(e, "{/* drag the ends on the timeline"));
  const prev = at(card, 'title="이전 단계"'), next = at(card, 'title="다음 단계"'), title = at(card, "{i + 1}단계 고치기 ·");
  assert.ok(prev < next && next < title, "the two buttons, then the title of the card");
  assert.match(card, /<Button small kind="ghost" icon="chevron-back" title="이전 단계" disabled=\{busy \|\| before === null\} onPress=\{\(\) => p\.onGo\(-1\)\} style=\{\{ flex: 1 \}\}/);
  assert.match(card, /<Button small kind="ghost" icon="chevron-forward" iconEnd title="다음 단계" disabled=\{busy \|\| after === null\} onPress=\{\(\) => p\.onGo\(1\)\} style=\{\{ flex: 1 \}\}/);
  assert.match(e, /const before = neighbourStep\(steps\.length, i, -1\), after = neighbourStep\(steps\.length, i, 1\);/);
  // the name box is a new one for every step, so an open keyboard closes with the step that had it
  assert.match(e, /<TextInput key=\{i\} /);
  // the screen passes the way to go
  assert.match(src("app", "result.tsx"), /onGo=\{goStep\}/);
  assert.match(src("app", "result.tsx"), /const goStep = \(dir: -1 \| 1\) => \{ const to = open === null \? null : neighbourStep\(steps\.length, open, dir\); if \(to !== null\) void jumpTo\(to\); \};/);
  // the button that can have its icon after the words (다음 단계 ›) is a small, optional addition to the shared button
  assert.match(src("components", "ui.tsx"), /iconEnd\?: boolean/);
});

test("800 no model or server is called by the move (the screen, the timeline and the logic have no network code of their own)", () => {
  const code = src("lib", "stepjump.ts").replace(/\/\/.*$/gm, "");
  assert.ok(!/^\s*import\b/m.test(code), "lib/stepjump.ts imports nothing");
  assert.ok(!/\bfetch\b|XMLHttpRequest|appsvc|Gemini|OpenAI|Anthropic/i.test(code));
});

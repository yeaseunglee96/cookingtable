// Going from the fix view of one step straight to the fix view of another (S15P31E109-800): the parts that need no screen, so they are unit tested
// (tests/stepjump.test.ts). No React, no device APIs. The screen (app/result.tsx) does the finishing, the opening and the undo; the timeline
// (components/Timeline.tsx) asks here whether a touch was a tap.
//
// 제품 책임자 승인: while step N is being fixed, a light tap on another step's bar of the timeline, or 이전 단계 / 다음 단계, finishes step N exactly as 완료
// does (same code, so the points, the review journal and the confirm rules do not change) and opens the fix view of the other step with the video
// paused on its first frame. No question is asked, except when the name box is empty. A short line follows ("N단계 고친 내용을 저장했어요 · 되돌리기") and
// its button takes the finish back and goes back to step N.
// Dragging a handle or a bar goes on as it did: only a short touch that hardly moved counts as a tap.

// ---- a tap, not a drag ----
export const TAP_MAX_MOVE = 10;   // px: a finger that moved this far (in any direction) or more is dragging, not tapping
export const TAP_MAX_MS = 500;    // ms: held this long or longer is a press, not a tap (both Android and iOS call 500 ms a long press)
export const KNOB_PX = 12;        // px: within this distance of a handle's line a touch is on the handle itself, not on the step beside it

export type Touch = { dx: number; dy: number; ms: number };   // how far the finger moved, and how long it stayed down
export type Point = { x: number; y: number };

// How far a finger went. The gesture's own count (dx, dy) follows the move events the platform sent, and a browser sends none while the finger stays within
// its touch slop (12 to 15 px were never reported when this was tried in Edge), so a touch that wandered 12 px looked like one that had not moved. The place
// where the finger came down and the place where it was lifted tell it too: whichever shows more movement is used, so the 10 px of isTap is the 10 px a
// person sees. Missing or odd positions leave the gesture's own count as it was.
export function travelled(g: { dx: number; dy: number }, down?: Point, up?: Point): { dx: number; dy: number } {
  if (!down || !up || ![down.x, down.y, up.x, up.y].every(Number.isFinite)) return { dx: g.dx, dy: g.dy };
  const sx = up.x - down.x, sy = up.y - down.y;
  return Math.hypot(sx, sy) > Math.hypot(g.dx, g.dy) ? { dx: sx, dy: sy } : { dx: g.dx, dy: g.dy };
}

export function isTap(t: Touch): boolean {
  if (!Number.isFinite(t.dx) || !Number.isFinite(t.dy) || !Number.isFinite(t.ms)) return false;
  return Math.hypot(t.dx, t.dy) < TAP_MAX_MOVE && t.ms < TAP_MAX_MS;
}

// A tap on the invisible 44 px grab area around a handle. The area covers a good part of a narrow neighbour (a step is at least 28 px wide), and the
// neighbour is the step a person most often wants next, so a tap there that is clear of the handle's own line (`offset` px from it, negative = on the left,
// where the step `left` is) counts as a tap on the step it is on. The step being fixed (`focus`) is not a place to go to, and a tap on the handle itself
// is still only the handle. Returns the step to go to, or null.
export function throughHandle(p: Touch & { offset: number; left: number; right: number; focus: number }): number | null {
  if (!isTap(p) || !Number.isFinite(p.offset) || Math.abs(p.offset) <= KNOB_PX) return null;
  const to = p.offset < 0 ? p.left : p.right;
  return to === p.focus || to < 0 ? null : to;
}

// ---- which step ----
// the step before / after `from` (dir -1 / +1), null at the ends of the list: the buttons are greyed out there
export function neighbourStep(count: number, from: number, dir: -1 | 1): number | null {
  if (!Number.isInteger(count) || !Number.isInteger(from) || from < 0 || from >= count) return null;
  const to = from + dir;
  return to >= 0 && to < count ? to : null;
}

// What to do when the person asks to go from the fix view of step `from` to step `to`.
//   stay: nothing (no fix view is open, the same step again, a step that is not there)
//   ask:  the name box is empty, which 완료 would not accept: ask "이름이 비어 있어요. 그대로 넘어갈까요?" first
//   go:   finish = "complete": the finish of 완료 (the typed name is kept, the step is confirmed)
//         finish = "leave": the empty name was answered with "그대로 넘어가기": leave the step as it is, without confirming it (the way 목록으로 leaves
//         it: an empty box goes back to the name the step had)
export type JumpPlan =
  | { kind: "stay" }
  | { kind: "ask"; to: number }
  | { kind: "go"; to: number; finish: "complete" | "leave" };

export function jumpPlan(p: { count: number; from: number | null; to: number; nameEmpty: boolean; asked?: boolean }): JumpPlan {
  const there = (n: number) => Number.isInteger(n) && n >= 0 && n < p.count;
  if (p.from === null || !there(p.from) || !there(p.to) || p.to === p.from) return { kind: "stay" };
  if (!p.nameEmpty) return { kind: "go", to: p.to, finish: "complete" };
  return p.asked ? { kind: "go", to: p.to, finish: "leave" } : { kind: "ask", to: p.to };
}

// two requests closer together than this count as one: the second step must not be confirmed before anyone saw it
export const JUMP_GUARD_MS = 600;
// how long the line with 되돌리기 stays (제품 책임자: about 3 s)
export const JUMP_NOTICE_MS = 3000;

// the question of the one case that is asked (the name box is empty); the sheet shows the title and the body, the buttons are the two answers
export const EMPTY_NAME_ASK = {
  title: "이름이 비어 있어요",
  body: "그대로 넘어갈까요?\n이 단계는 확인하지 않고 넘어가요.",
  confirm: "그대로 넘어가기",
  cancel: "이름 쓸게요",
} as const;

// ---- what is said afterwards ----
export const jumpedText = (from: number, fixed: boolean) => (fixed ? `${from + 1}단계 고친 내용을 저장했어요` : `${from + 1}단계를 확인했어요`);
export const backText = (from: number) => `${from + 1}단계 고치기로 돌아왔어요`;

// The line after a jump, or null when the finish wrote nothing to the history (a step that was already confirmed and not touched): then there is nothing to
// take back. `fixed` = the fix view of that step changed something (times, name, a split ...), not only confirmed; the words say which. `mark` is how many
// edits the history had before the finish, so that undoTo(history, mark) takes back the finish and nothing of what was done before it.
export function jumpNotice(p: { from: number; lenBefore: number; lenAfter: number; fixed: boolean }): { text: string; mark: number } | null {
  return p.lenAfter > p.lenBefore ? { text: jumpedText(p.from, p.fixed), mark: p.lenBefore } : null;
}

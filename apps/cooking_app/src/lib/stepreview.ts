// Pure logic of the step review screen (app/result.tsx), so it is unit tested (tests/stepreview.test.ts): which step to look at
// next, the −5 s … +5 s buttons that move a step's start or end, 여기서 시작·끝 (the scene on screen becomes the start or the end,
// S15P31E109-799), and what the bottom bar offers. No React, no device APIs.
// S15P31E109-743: the screen is "look first, then decide" — tapping a step plays only that step, the two buttons under it are
// 맞아요 (confirm, then on to the next unconfirmed step) and 수정할래요 (the fix view). Moves of a step edge go through
// domain.moveBoundary (two joined steps) or domain.moveEdge (an edge with a gap beside it), so a step keeps at least 1 s, times sit on
// the 0.5 s grid, and the steps an edit touched are unconfirmed again. S15P31E109-883: no edit leaves a stretch of the video with no step,
// so the video's own start and end do not move (pinnedEdge).
// S15P31E109-760: the bar under the list is part of the page now (not pinned to the bottom), its small text links are secondary buttons,
// and the texts of the fix view (a step's time and length, the buttons' names, what an undo says) are here too.
import { moveBoundary, moveEdge } from "./domain";
import type { Step } from "./types";

// the step to look at after step `from` (-1 = from the top): the first one not confirmed yet after it, else the first one
// before it. -1 when every step is confirmed. A step marked wrong by an older draft counts as not confirmed.
export function nextUnconfirmed(steps: Step[], from: number): number {
  const after = steps.findIndex((x, i) => i > from && !x.confirmed);
  return after >= 0 ? after : steps.findIndex((x, i) => i < from && !x.confirmed);
}

// 맞아요: the person looked and agrees. Clears an older "wrong" mark; `edited` stays as it is (only a real change sets it, so a
// step that was opened and left alone is not counted as a fix). The same list comes back when nothing changes.
export function confirmStep(steps: Step[], i: number): Step[] {
  const s = steps[i];
  if (!s || (s.confirmed && !s.wrong)) return steps;
  return steps.map((x, j) => (j === i ? { ...x, wrong: false, confirmed: true } : x));
}

export type Edge = "start" | "end";
// the buttons of the fix view, in seconds: the minus ones left, the plus ones right (S15P31E109-799 added the two 5 s ones)
export const NUDGES = [-5, -1, -0.5, 0.5, 1, 5] as const;

// where a step's start or end is now (the time the video should show when it moves)
export function edgeTime(steps: Step[], i: number, edge: Edge): number {
  const s = steps[i];
  return !s ? 0 : edge === "start" ? s.start : s.end;
}

// Move a step's start or end by `delta` seconds. When the neighbour is joined to that edge, the boundary they share moves, so both
// stay joined (moveBoundary: at least 1 s stays on both sides). An edge that has a gap beside it moves alone, and only into the gap
// (moveEdge: it can grow out to the neighbour or the video's edge, which closes the gap; it cannot let go of time, which would leave
// a stretch with no step). The video's own start and end have no neighbour and no room outside the video: they stay (pinnedEdge). All
// snap to 0.5 s, mark the steps edited, unconfirm them and clear their photo. The same list comes back when nothing can move (so the
// button can be greyed out).
export function nudgeEdge(steps: Step[], i: number, edge: Edge, delta: number, duration: number): Step[] {
  const cur = steps[i];
  if (!cur || !Number.isFinite(delta)) return steps;
  return moveEdgeTo(steps, i, edge, cur[edge] + delta, duration);
}
export const canNudge = (steps: Step[], i: number, edge: Edge, delta: number, duration: number) => nudgeEdge(steps, i, edge, delta, duration) !== steps;

// The move itself, to an absolute time: a joined neighbour shares the boundary (moveBoundary), an edge with a gap beside it moves alone into the
// gap (moveEdge). Both clamp to the room there is and snap to 0.5 s. The nudge buttons and 여기서 시작·끝 both go through it.
function moveEdgeTo(steps: Step[], i: number, edge: Edge, t: number, duration: number): Step[] {
  const cur = steps[i];
  if (!cur || !Number.isFinite(t)) return steps;
  const next = edge === "start" ? steps[i - 1] : steps[i + 1];
  const joined = !!next && (edge === "start" ? next.end === cur.start : cur.end === next.start);
  return joined ? moveBoundary(steps, edge === "start" ? i : i + 1, t) : moveEdge(steps, i, edge, t, duration);
}

// 여기서 시작 / 여기서 끝 (S15P31E109-799): the step's start or end goes to the scene on screen, `t` seconds into the video. It lands on the 0.5 s
// grid and follows the rules of the −5 … +5 s buttons: a joined neighbour moves with it and keeps 1 s, the video's own start and end stay where
// they are, the steps touched are marked edited, unconfirmed and lose their photo. Unlike a button press, which is clamped to the room
// there is, this is exact or nothing: a time the edge cannot reach (it would squeeze a step below 1 s, or it is outside the room the edge has)
// moves nothing, so the edge never lands somewhere other than the scene the person is looking at. The same list comes back when nothing moves
// (also when the edge is already there), which is how the button is greyed out (canSetEdgeAt).
export function setEdgeAt(steps: Step[], i: number, edge: Edge, t: number, duration: number): Step[] {
  if (!steps[i] || !Number.isFinite(t)) return steps;
  const want = Math.round(t * 2) / 2;
  const next = moveEdgeTo(steps, i, edge, want, duration);
  return next !== steps && edgeTime(next, i, edge) === want ? next : steps;
}
export const canSetEdgeAt = (steps: Step[], i: number, edge: Edge, t: number, duration: number) => setEdgeAt(steps, i, edge, t, duration) !== steps;

// The video's own start (the first step starts at 0:00) or end (the last step ends where the video ends). S15P31E109-883: nothing moves these: no
// step is beside them to share the boundary, and letting go of them would leave the first or last seconds with no step. The fix view says so
// next to the time instead of offering buttons that do nothing.
export function pinnedEdge(steps: Step[], i: number, edge: Edge, duration: number): boolean {
  const s = steps[i];
  if (!s) return false;
  return edge === "start" ? i === 0 && s.start <= 0 : i === steps.length - 1 && s.end >= duration;
}

// the time of a step edge to a tenth of a second, "m:ss.s" (the 0.5 s buttons would not show in whole seconds)
export function clock(t: number): string {
  const tenths = Math.max(0, Math.round((Number.isFinite(t) ? t : 0) * 10));
  const s = (tenths % 600) / 10;
  return `${Math.floor(tenths / 600)}:${s < 10 ? "0" : ""}${s.toFixed(1)}`;
}

// has the person looked at the steps: at least one is confirmed, fixed or marked wrong (the rating sheet asks only after this)
export const hasLooked = (steps: readonly Step[]) => steps.some((x) => x.confirmed || x.edited || x.wrong);

// 모두 맞아요 / the "all" path: every step confirmed, an older wrong mark cleared. The same list comes back when nothing changes.
export function confirmAll(steps: Step[]): Step[] {
  return steps.every((x) => x.confirmed && !x.wrong) ? steps : steps.map((x) => (x.confirmed && !x.wrong ? x : { ...x, wrong: false, confirmed: true }));
}

// the −5 … +5 s buttons' names: nudgeText is the whole name (what a screen reader says), nudgeShort is the face of the button, without the unit, so
// six of them fit on one line at 360 px (the unit is written once beside the time, "단위: 초")
export const nudgeText = (d: number) => `${d < 0 ? "−" : "+"}${Math.abs(d)}초`;
export const nudgeShort = (d: number) => `${d < 0 ? "−" : "+"}${Math.abs(d)}`;
// "0:08.0 – 0:18.0", and how long that is: "10초", "10.5초", "1분 5초"
export const rangeText = (s: { start: number; end: number }) => `${clock(s.start)} – ${clock(s.end)}`;
export function lengthText(sec: number): string {
  const t = Math.max(0, Math.round((Number.isFinite(sec) ? sec : 0) * 10) / 10);
  const n = (x: number) => String(Number.isInteger(x) ? x : x.toFixed(1));
  return t < 60 ? `${n(t)}초` : `${Math.floor(t / 60)}분${t % 60 ? ` ${n(Math.round((t % 60) * 10) / 10)}초` : ""}`;
}
// what the undo / redo button and the line after it say (history.what)
export const WHAT = {
  start: "시작 옮기기", end: "끝 옮기기", handle: "손잡이로 옮기기", shift: "통째로 옮기기", rename: "이름 바꾸기", renameBack: "이름 되돌리기",
  split: "나누기", merge: "합치기", remove: "단계 삭제", wrong: "틀렸어요 표시", wrongOff: "틀렸어요 표시 지우기", confirm: "맞아요", confirmAll: "모두 맞아요", done: "완료",
} as const;
export const fixedText = (i: number) => `${i + 1}단계를 고쳤어요`;
// what 단계 삭제 says about its time (S15P31E109-905, domain.deleteSegment): the name goes, the stretch stays with a neighbour: the step before it,
// or the next step when it is the first one
export const deleteNote = (i: number) => `단계 이름만 지우고, 그 시간은 ${i === 0 ? "다음" : "앞"} 단계가 이어받아요.`;

// What the action block under the timeline offers (it scrolls with the page; before S15P31E109-760 it was a bar pinned to the bottom).
// `looking` = a step is picked, `editing` = its fix view is open, `reviewable` = the steps were read by the server, so the person's
// review is sent with "모두 맞아요" / "수정한 내용이 좋아요" (accept; S15P31E109-573). The big button is `primary`; `links` are the secondary
// (outlined) buttons under it, in order. They used to be small underlined texts (제품 책임자 11-13: "확인 없이 모두 맞아요도 이상하다").
//   primary: start  = "한 단계씩 확인하기" (nothing checked yet)   resume = "이어서 확인하기"   make = "레시피 카드 만들기"
//            accept = send the review (reviewable, every step confirmed)   done = "완료" (the fix view's way out)
//   links:   all  = "모두 맞아요" (confirmMode all; only before any step was looked at, and not while one is picked: once the person is going
//                   step by step, "all" would say the opposite of what they are doing, and "rest" is the way to stop early)
//            none = "확인하지 않고 계속"
//            rest = "나머지는 그대로 두고 카드 만들기"   accept = send the review without the guided steps   skip = "카드 만들기로 건너뛰기"
// While a step is picked its own two buttons lead the way, so the big start/resume button waits. Once every step is confirmed
// the card button (or, for a reviewable draft, the accept button) is the one big button.
export type Primary = "start" | "resume" | "make" | "accept" | "done";
export type Link = "all" | "none" | "rest" | "accept" | "skip";
export type BarPlan = { primary: Primary | null; links: Link[] };
export function barPlan(steps: Step[], looking: boolean, editing: boolean, reviewable = false): BarPlan {
  if (editing) return { primary: "done", links: [] };
  const all = steps.every((x) => x.confirmed);
  const touched = steps.some((x) => x.confirmed || x.edited || x.wrong);
  const lead = looking ? null : touched ? "resume" : "start";
  if (reviewable) return all ? { primary: "accept", links: ["skip"] } : { primary: lead, links: ["accept", "skip"] };
  if (all) return { primary: "make", links: [] };
  // "모두 맞아요" is not shown while a step is picked: next to that step's own "맞아요" it would be two nearly equal buttons
  return touched ? { primary: lead, links: ["rest"] } : { primary: lead, links: looking ? ["none"] : ["all", "none"] };
}

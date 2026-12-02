// Pure checks behind the video player (components/Player.tsx), so they are unit tested (tests/playjump.test.ts): has the
// playhead left the step that is being looped, and did a jump to a time really land? No React, no device APIs.
// S15P31E109-743: on the result screen a tap on a step did nothing once the video had played to its end, and expo-video has
// no "ended" status to ask about, so the player looks at where the video really is a moment after every jump.

export type Span = { start: number; end: number };

// how often the player reports the time. A looped step is watched more closely so it turns back at its own end instead of
// running up to half a second into the next step (which looks like the boundary is wrong).
export const TICK_FREE = 0.5;
export const TICK_LOOP = 0.2;
// how long after a jump the player looks whether the jump landed (ms)
export const CHECK_MS = 700;

// the playhead is outside the looped step: at or past its end, or more than half a second before its start
export const leftRange = (t: number, r: Span) => t >= r.end || t < r.start - 0.5;

// Did the jump to `want` land? Looked at CHECK_MS later. A video told to play has moved on a little (up to 2.5 s is allowed for
// a slow start), a paused one stays where it was put. A time that cannot be read is not counted as a miss, so nothing is
// redone on a guess.
export function seekMissed(at: number, want: number, play: boolean): boolean {
  if (!Number.isFinite(at) || !Number.isFinite(want)) return false;
  const d = at - want;
  return play ? d < -0.5 || d > 2.5 : Math.abs(d) > 0.5;
}

// ---- S15P31E109-903: the person moves the video; the step follows ----
// Before, a tapped step (and the fix view's preview) was a lock: the player pulled every time outside the step back to its start, so a person who
// dragged the video's own bar to another place could not get past the step. Now the list of 결과 확인 has no lock at all (the step whose stretch holds
// the time becomes the step looked at, app/result.tsx), and the fix view's preview stops looping when the person moves away (components/Player.tsx).

// how far playback itself can move between two time reports (s). A larger move is a seek, not playback running on.
export const NATURAL_RUN = 1.5;

// What the player does with a time report while a step is looped:
//   stay: the playhead is inside the step
//   loop: it ran past the step's end, the file started over, or the player itself has just jumped (a report may still be old): back to the start
//   free: the person moved the video somewhere else: let it go (the screen stops looping)
export function rangeExit(p: { prev: number; t: number; range: Span; sinceJump: number }): "stay" | "loop" | "free" {
  const { prev, t, range: r } = p;
  if (!Number.isFinite(t) || !leftRange(t, r)) return "stay";
  if (!(p.sinceJump >= CHECK_MS) || !Number.isFinite(prev)) return "loop";
  const inside = prev >= r.start - 0.5 && prev < r.end;
  if (inside && t >= r.end && t - prev <= NATURAL_RUN) return "loop";       // played on past its end
  if (prev >= r.end - NATURAL_RUN && t <= NATURAL_RUN) return "loop";        // the file ended and started over (the last step)
  return "free";
}

// the step whose stretch [start, end) holds t; -1 for none (a gap between steps, before the first, after the last)
export function stepAt(steps: readonly Span[], t: number): number {
  if (!Number.isFinite(t)) return -1;
  return steps.findIndex((x) => t >= x.start && t < x.end);
}

// After a tap on a step the video is sent to its start, but a time report from before the jump can still come in. For this long (ms), or until the
// time is inside the tapped step, reports do not move the step looked at, so it does not spring back to the step the video came from.
export const FOLLOW_HOLD_MS = 1500;
export type Hold = { to: number; until: number } | null;

// The step looked at, after a time report t (at = Date.now()). Only a step that is already looked at follows (look null = the overview, where the
// list marks the step playing now by itself). A time outside every step keeps the step as it is. Changing it never moves the video.
export function followStep(p: { steps: readonly Span[]; t: number; look: number | null; hold: Hold; at: number }): { look: number | null; hold: Hold } {
  const { look, hold } = p;
  if (look === null || !Number.isFinite(p.t)) return { look, hold };
  const i = stepAt(p.steps, p.t);
  if (hold && p.at < hold.until && i !== hold.to) return { look, hold };
  return { look: i < 0 ? look : i, hold: null };
}

// ---- S15P31E109-950 (QA 11/18): 맞아요 ran away from the finger ----
// While a step was looked at, the video played on into the next step and the step looked at (with its 맞아요 / 수정할래요 buttons) followed it, so
// the buttons jumped to the next row as the finger came down; a 7-second step was nearly impossible to confirm. Now the video stops at the end of
// the step looked at, once: a report just past its end (natural play, not a jump with the bar) asks to stop there. `stopped` is the step it already
// stopped for, so pressing play again plays on and follows as before.
export const END_STOP_WINDOW = 1.5;
export function stopAtEnd(steps: readonly Span[], look: number | null, t: number, stopped: number | null): boolean {
  if (look === null || look === stopped || !Number.isFinite(t)) return false;
  const x = steps[look];
  return !!x && t >= x.end && t < x.end + END_STOP_WINDOW;
}

// ---- S15P31E109-910: the step 영상 보기 highlights ----
// The player reports the time twice a second. 영상 보기 keeps only which step the time is in (a state set to the value it already has draws nothing), so a report
// inside the same step leaves the screen alone. `prev` is what is kept: null = nothing reported yet, which is the step at time 0 (the first step). Answers `prev`
// itself when the report does not change which step is highlighted.
export function lookAfterReport(prev: number | null, steps: readonly Span[], t: number): number | null {
  const next = stepAt(steps, t);
  return next === (prev ?? stepAt(steps, 0)) ? prev : next;
}

// ---- S15P31E109-938 (QA 11/17): the cover until the first frame ----
// 영상 보기 opened on a black box: the video had not drawn anything yet. The card's cover (the 둘러보기 photo, or my record's cover) is shown over
// the box until the video has drawn its first frame (expo-video's onFirstFrameRender) or its clock has moved past 0 (that event can be missed when the
// view is attached late). No cover: nothing is drawn over the video.
export const posterShown = (hasPoster: boolean, drawn: boolean, t: number) => hasPoster && !drawn && !(Number.isFinite(t) && t > 0);

// Where each step sits on the timeline bar, and the way back from a finger to a time (S15P31E109-768).
//
// The bar used to be a straight scale: a step was as wide as its share of the video. A 5 s step in a 4 minute video is 2 % of the bar,
// about 7 px on a phone: too narrow to show its number (hidden under 16 px) or to tap. Now every step is at least MIN_STEP_PX wide. The
// short steps are widened and the long ones give up that width in proportion to their length, so the order stays, nothing overlaps and
// the bar still runs from 0:00 to the end of the video. The stretches no step covers keep their proportional share (they can be squeezed
// to nothing, a step cannot).
//
// A TrackMap is a piecewise straight line from time to position. The screen draws a step from timeToX(start) to timeToX(end) and turns a
// finger position back into a time with xToTime (the handles, the edges, a dragged step), so what is drawn and what is dragged are the
// same scale. Both directions are pure functions of the map, which is why tests/timelinelayout.test.ts can check them without a screen.
//
// A map is made from the steps as they are when the bar is laid out. Moving a boundary afterwards does not make a new map (the Timeline
// keeps it while a step is being fixed): the same map still answers for the new times, so a handle stays under the finger and nothing
// jumps while it is dragged. A step that is dragged short then draws short until the bar is laid out again.
export const MIN_STEP_PX = 28;

export type Span = { start: number; end: number };
// one stretch of the video and where it is drawn; step = the step's index, -1 = a stretch no step covers
export type Piece = { t0: number; t1: number; x0: number; x1: number; step: number };
export type TrackMap = { width: number; duration: number; pieces: Piece[] };

const finite = (n: number, otherwise: number) => (Number.isFinite(n) ? n : otherwise);
const clamp = (n: number, low: number, high: number) => Math.min(Math.max(n, low), high);

// Steps are expected in order and apart. Anything else (an overlap, a step past the end of the video, a time that is not a number)
// is pulled into place instead of throwing, so a bad record still draws a bar.
export function trackMap(steps: readonly Span[], duration: number, width: number, minPx = MIN_STEP_PX): TrackMap {
  const total = Math.max(finite(duration, 1), 1);
  const wide = Math.max(finite(width, 0), 0);
  // the video cut into stretches: each step, and what lies between them
  const cuts: { t0: number; t1: number; step: number }[] = [];
  let at = 0;
  steps.forEach((s, i) => {
    const a = clamp(finite(s.start, at), at, total);
    const b = clamp(finite(s.end, a), a, total);
    if (a > at) cuts.push({ t0: at, t1: a, step: -1 });
    cuts.push({ t0: a, t1: b, step: i });
    at = b;
  });
  if (at < total) cuts.push({ t0: at, t1: total, step: -1 });

  // what every step gets at least; with more steps than fit, they share the bar equally and nothing else is left over
  const n = steps.length;
  const floorPx = n > 0 && n * minPx > wide ? wide / n : minPx;
  const floors = cuts.map((c) => (c.step >= 0 ? floorPx : 0));
  // the free stretches share what the pinned ones leave, by length; a stretch that would come out under its floor is pinned to it,
  // which lowers the share of the rest, so go again until none more is pinned (each pass pins at least one, so it ends)
  const pinned = cuts.map(() => false);
  let perSecond = wide / total;
  for (let pass = 0; pass <= cuts.length; pass++) {
    let room = wide, free = 0;
    cuts.forEach((c, k) => { if (pinned[k]) room -= floors[k]; else free += c.t1 - c.t0; });
    perSecond = free > 0 ? Math.max(room, 0) / free : 0;
    let more = false;
    cuts.forEach((c, k) => { if (!pinned[k] && perSecond * (c.t1 - c.t0) < floors[k]) { pinned[k] = true; more = true; } });
    if (!more) break;
  }
  let x = 0;
  const pieces = cuts.map((c, k): Piece => {
    const px = pinned[k] ? floors[k] : perSecond * (c.t1 - c.t0);
    const piece = { t0: c.t0, t1: c.t1, x0: x, x1: k === cuts.length - 1 ? wide : x + px, step: c.step };
    x = piece.x1;
    return piece;
  });
  return { width: wide, duration: total, pieces };
}

// time (seconds) -> position (px from the left of the bar); before the start is 0 and after the end is the full width
export function timeToX(map: TrackMap, t: number): number {
  if (!(t > 0)) return 0;
  if (t >= map.duration) return map.width;
  for (const p of map.pieces) {
    if (t <= p.t1) return p.t1 > p.t0 ? p.x0 + ((t - p.t0) / (p.t1 - p.t0)) * (p.x1 - p.x0) : p.x0;
  }
  return map.width;
}

// position -> time; the inverse of timeToX wherever the bar has width
export function xToTime(map: TrackMap, x: number): number {
  if (!(x > 0)) return 0;
  if (x >= map.width) return map.duration;
  for (const p of map.pieces) {
    if (x <= p.x1) return p.x1 > p.x0 ? p.t0 + ((x - p.x0) / (p.x1 - p.x0)) * (p.t1 - p.t0) : p.t1;
  }
  return map.duration;
}

// where a step is drawn: its left edge and width
export function boxOf(map: TrackMap, s: Span): { left: number; width: number } {
  const left = timeToX(map, s.start);
  return { left, width: Math.max(0, timeToX(map, s.end) - left) };
}

// The number on a step: 0 = it does not fit in a box this wide, else the font size that does (11 normally, 9 when tight). Two digits
// need more room than one. With MIN_STEP_PX every step is wide enough for 11; the smaller sizes are for a bar with more steps than fit
// and for a step dragged short.
export function numberSize(boxWidth: number, no: number): 0 | 9 | 11 {
  const digits = String(Math.max(1, Math.floor(no))).length;
  return boxWidth >= digits * 7 + 6 ? 11 : boxWidth >= digits * 6 + 4 ? 9 : 0;
}

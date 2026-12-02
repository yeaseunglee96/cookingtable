// Where the big progress ring's arc starts and how long it is (S15P31E109-843, QA: "the ring starts at 11 o'clock").
// The arc always starts at 12 o'clock and grows clockwise. A round line end reaches half the line width past each end of the
// dash, so the dash starts that much after 12 and is that much shorter at both ends: the visible stroke then starts exactly
// at 12 and ends exactly at the fraction. Kept free of React Native so it can be tested on its own (tests/ringArc.test.ts).

export type RingGeometry = { r: number; len: number; cap: number; startDeg: number };

/** A dash this short still draws its two round ends: a dot at 12 for a small number (Android draws nothing for a dash of 0). */
export const MIN_DASH = 0.01;

/** size: the ring's box in px; stroke: the line width. startDeg is the SVG rotation that puts the dash start just after 12. */
export function ringGeometry(size: number, stroke: number): RingGeometry {
  const r = (size - stroke) / 2, len = 2 * Math.PI * r, cap = stroke / 2;
  return { r, len, cap, startDeg: -90 + (cap / r) * (180 / Math.PI) };
}

/** Length of the dash that shows fraction f (0..1) of the ring, round ends included. 0 shows nothing; a full ring is drawn
 *  closed (a dash of the whole length), so its round ends do not meet in a notch at 12. */
export function arcDash(g: RingGeometry, f: number): number {
  const x = Math.max(0, Math.min(1, Number.isFinite(f) ? f : 0));
  if (x <= 0) return 0;
  if (x >= 1) return g.len;
  return Math.max(MIN_DASH, g.len * x - 2 * g.cap);
}

/** strokeDashoffset for strokeDasharray `${len} ${len}`: the dash then runs from the path start for arcDash(g, f). */
export const arcOffset = (g: RingGeometry, f: number) => g.len - arcDash(g, f);

/** The same as arcOffset as an Animated interpolation over the filled fraction (StageRing's moving arc). */
export function arcOffsetRange(g: RingGeometry): { inputRange: number[]; outputRange: number[] } {
  // arcOffset is straight between these points: nothing at 0, the dot up to the round ends' length, then a steady line, then closed
  const tiny = 1e-4, inputRange = [0, tiny, (2 * g.cap + MIN_DASH) / g.len, 1 - tiny, 1];
  return { inputRange, outputRange: inputRange.map((v) => arcOffset(g, v)) };
}

/** Where the visible stroke begins, in degrees clockwise from 12 o'clock (0 means exactly 12). */
export const visibleStartDeg = (g: RingGeometry) => g.startDeg + 90 - (g.cap / g.r) * (180 / Math.PI);

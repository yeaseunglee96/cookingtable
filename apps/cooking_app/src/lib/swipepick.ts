// S15P31E109-977: the style row as an app switcher — one big card in the middle, its neighbours peeking smaller at the sides. Where a swipe
// comes to rest decides the style. Pure, so it is unit tested (tests/swipepick.test.ts).

/** the card that sits in the middle once the row stopped at `x` (each card takes `step` = width + gap), kept inside 0..count-1 */
export function cardAt(x: number, step: number, count: number): number {
  if (!(step > 0) || count <= 0) return 0;
  return Math.min(count - 1, Math.max(0, Math.round(x / step)));
}

/** the row offset that puts card `i` in the middle */
export const offsetOf = (i: number, step: number) => Math.max(0, i) * step;

/** the side padding that lets the first and the last card sit in the middle of a row `width` wide */
export const sidePad = (width: number, card: number) => Math.max(0, (width - card) / 2);

// "Has the screen come in yet?" for work that is too heavy to do while the screen is still sliding in (S15P31E109-910).
// The native video player (and the camera) is made on the phone's main thread. Made in the first drawing of a screen it lands in the middle of the opening
// animation: a Galaxy S22 measured 8.9% slow frames (99th percentile 57 ms) while opening the video screens, against 1-4% on the other screens. A screen now draws
// its box at once and makes the heavy part when this says it has come in.
// No React and no device APIs here, so it is unit tested (tests/settle.test.ts); lib/usesettled.ts hands it the real navigator, frame and timer.

/** the longest a screen waits for its transition to end (ms). A navigator that never says it, or an animation that is switched off, must not leave the video unmade. */
export const SETTLE_MAX_MS = 700;

export type SettleIO = {
  /** the navigator's "the screen has come in" (transitionEnd with closing = false); left out where there is no such event (the web) */
  onTransitionEnd?: (cb: () => void) => () => void;
  /** the next animation frame; answers a function that cancels it */
  frame: (cb: () => void) => () => void;
  /** a timer; answers a function that cancels it */
  after: (ms: number, cb: () => void) => () => void;
};

/**
 * Calls `done` once: one frame after the transition has ended, or `maxMs` after this call, whichever comes first. Without a transition event (the web) it is one
 * frame after this call, so the first drawing of the screen is on the glass before the heavy part starts. The answer cancels whatever still waits (`done` is
 * then never called).
 */
export function whenSettled(io: SettleIO, done: () => void, maxMs: number = SETTLE_MAX_MS): () => void {
  let over = false;
  let framed = false;
  const cancels: Array<() => void> = [];
  const stop = () => { over = true; while (cancels.length) cancels.pop()?.(); };
  const finish = () => { if (over) return; stop(); done(); };
  if (io.onTransitionEnd) {
    cancels.push(io.onTransitionEnd(() => {
      if (over || framed) return;   // the one frame after the end is asked for once, however many times the end is told
      framed = true;
      cancels.push(io.frame(finish));
    }));
    cancels.push(io.after(maxMs, finish));
  } else {
    cancels.push(io.frame(finish));
  }
  return stop;
}

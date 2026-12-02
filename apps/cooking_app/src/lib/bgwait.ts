// S15P31E109-938 (QA 4회차 11/17: "영상을 올리는 중 화면을 끄거나 다른 앱에 갔다 오니 멈춰 있었다"). Waits that keep counting while the app is in the background.
//
// Why: on Android React Native runs setTimeout on the screen's frames, and with the screen off or the app behind another one there are no frames, so a timer
// does not fire until the person comes back. The foreground service (bgSplit.ts) keeps the process and the network going, but the upload's own waits did not:
// after one dropped piece the loop waited "1 s" before trying again (chunkcore.uploadResumable), and that second never ended while the screen was off. A piece
// that hung had no time limit either, since the limit was such a timer. The upload stood still until the app was opened again, and then every waiting timer
// fired at once. The keep-alive module already answers waits from Android's own message queue (SplitKeepAliveModule.waitForUpdate) for the server polling;
// bgSplit.startKeepAlive hands it to this file, so the upload uses the same clock. On the web, iOS, in tests or in a build without the module: plain setTimeout.
//
// No React Native import here: it is pure, so it is unit tested (tests/bgwait.test.ts).
export type Wait = (ms: number) => Promise<void>;

/** the native wait takes at most this long in one call (SplitKeepAliveModule coerces to 50..60000 ms); longer waits are a few calls in a row */
export const STEP_MS = 60_000;

const plain: Wait = (ms) => new Promise<void>((r) => setTimeout(r, Math.max(0, ms)));
let native: Wait | null = null;

/** bgSplit.startKeepAlive, once, on Android when the keep-alive module is there */
export function setBackgroundWait(w: Wait | null) { native = w; }

/** waits `ms`, also while the screen is off (when the native wait is set); a native wait that fails falls back to setTimeout */
export const bgWait: Wait = (ms) => {
  const w = native;
  if (!w) return plain(ms);
  return w(ms).catch(() => plain(ms));
};

/**
 * Calls `fire` once `ms` have passed on the wall clock (`now`), counted in steps of at most STEP_MS through `wait`. Returns a function that cancels it.
 * The wall clock decides, not the sum of the waits: a phone that slept in between fires as soon as it wakes instead of waiting the whole time again.
 */
export function bgTimer(ms: number, fire: () => void, wait: Wait = bgWait, now: () => number = Date.now): () => void {
  // no native wait (web, iOS, tests): a plain timer, which can really be cleared, so a cancelled one does not stay pending for a minute
  if (wait === bgWait && !native) { const t = setTimeout(fire, Math.max(0, ms)); return () => clearTimeout(t); }
  let live = true;
  const end = now() + ms;
  void (async () => {
    for (;;) {
      const left = end - now();
      if (left <= 0) break;
      await wait(Math.min(left, STEP_MS)).catch(() => {});
      if (!live) return;
    }
    if (!live) return;
    live = false;
    fire();
  })();
  return () => { live = false; };
}

// What the step split says while it runs (S15P31E109-694, -740 · QA C-07, C-08). Kept free of React Native so the test can run it.
// -694 counted down from a fixed guess of the server reading (60 s). The same 60 s video then took about 1 minute, 80 s, 15 s and
// 7 s, so "약 1분" was often far off (-740). The reading time cannot be guessed well, so the screen asks to wait, and after a while
// says how long it has been, so a long reading does not look stuck.

/** nginx waits 300 s for /read/steps (k15e109-api.conf); past that no answer is coming, so the app stops waiting a little later */
export const READ_LIMIT_S = 320;
/** until this many seconds, just "잠시만 기다려 주세요"; after it, the time so far */
export const PATIENT_S = 30;

const mmss = (sec: number) => `${Math.floor(sec / 60)}분 ${String(sec % 60).padStart(2, "0")}초`;

/** the line under "단계를 나누고 있어요" */
export function waitLine(elapsedS: number): string {
  const elapsed = Math.max(0, Math.floor(elapsedS));
  return elapsed < PATIENT_S ? "잠시만 기다려 주세요" : `조금 더 걸리고 있어요 · ${mmss(elapsed)} 지났어요`;
}

/** rejects with {status: 0, timeout: true} when p has not settled in ms. The work behind p is not stopped, only no longer awaited */
export function within<T>(p: Promise<T>, ms: number): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const t = setTimeout(() => reject(Object.assign(new Error("timeout"), { status: 0, timeout: true })), ms);
    p.then((v) => { clearTimeout(t); resolve(v); }, (e) => { clearTimeout(t); reject(e); });
  });
}

/** runs fn over items with at most atOnce running together; results keep the items' order.
 *  -694: the frames for a reading were all asked at once (20 for a 60 s video), one video decoder each; on the emulator
 *  some never came back and the split waited forever. */
export async function inTurns<T, R>(items: readonly T[], atOnce: number, fn: (item: T, index: number) => Promise<R>): Promise<R[]> {
  const out = new Array<R>(items.length);
  let next = 0;
  const worker = async () => {
    while (next < items.length) {
      const i = next++;
      out[i] = await fn(items[i], i);
    }
  };
  await Promise.all(Array.from({ length: Math.max(1, Math.min(atOnce, items.length)) }, worker));
  return out;
}
/** frames taken together, and how long one frame may take before it counts as missing (the reading needs half of them) */
export const FRAMES_AT_ONCE = 4;
export const FRAME_LIMIT_MS = 15000;

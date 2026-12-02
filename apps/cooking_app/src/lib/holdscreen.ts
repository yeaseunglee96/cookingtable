// S15P31E109-975: an iPhone that locks its screen (or a Safari sent to the back) while a video goes up cuts the piece being sent, and the server
// answers that broken piece with an empty 400 (11/20: 4 of 4 such answers were iPhone Safari on 1.2-1.4GB videos). While on, the web page
// asks the browser to keep the screen awake (Screen Wake Lock, Safari 16.4+) and asks again each time the page is shown, since the browser
// lets the lock go whenever the page is hidden. A browser without it does nothing; the screen then shows its warning only.
// Pure apart from the `env` it is given, so it is unit tested (tests/holdscreen.test.ts).

export type Lock = { release: () => Promise<void> };
export type ScreenEnv = {
  request: (() => Promise<Lock>) | null;           // navigator.wakeLock.request("screen"), or null where there is none
  visible: () => boolean;                          // document.visibilityState === "visible"
  onShow: (f: () => void) => () => void;           // listen to visibilitychange; returns the unlisten
};

/** holds the screen awake until the returned stop is called */
export function holdScreen(env: ScreenEnv): () => void {
  const request = env.request;
  if (!request) return () => {};
  let lock: Lock | null = null, stopped = false, asking = false;
  const ask = async () => {
    if (stopped || asking || lock || !env.visible()) return;
    asking = true;
    try {
      const l = await request();
      if (stopped) { void l.release().catch(() => {}); return; }
      lock = l;
      // the browser lets go by itself when the page is hidden: forget it so the next show asks again
      (l as Lock & { addEventListener?: (t: string, f: () => void) => void }).addEventListener?.("release", () => { if (lock === l) lock = null; });
    } catch { /* refused (low battery, not shown): the warning still says it */ }
    finally { asking = false; }
  };
  const unlisten = env.onShow(() => { if (env.visible()) void ask(); });
  void ask();
  return () => {
    stopped = true; unlisten();
    const l = lock; lock = null;
    if (l) void l.release().catch(() => {});
  };
}

/** the real browser's env, or null outside a browser page */
export function browserEnv(): ScreenEnv | null {
  const g = globalThis as { navigator?: { wakeLock?: { request: (t: "screen") => Promise<Lock> } }; document?: Document };
  const doc = g.document;
  if (!doc) return null;
  const wl = g.navigator?.wakeLock;
  return {
    request: wl ? () => wl.request("screen") : null,
    visible: () => doc.visibilityState === "visible",
    onShow: (f) => { doc.addEventListener("visibilitychange", f); return () => doc.removeEventListener("visibilitychange", f); },
  };
}

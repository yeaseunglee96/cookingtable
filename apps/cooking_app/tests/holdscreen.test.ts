import assert from "node:assert/strict";
import { test } from "node:test";
import { holdScreen, type Lock, type ScreenEnv } from "../src/lib/holdscreen";

// S15P31E109-975: the web page keeps the screen awake while a video goes up, and asks again when it is shown after being hidden
function fake(withLock = true) {
  let shown = true, listener: (() => void) | null = null;
  const locks: { released: boolean; drop?: () => void }[] = [];
  const env: ScreenEnv = {
    request: withLock ? async () => {
      const rec: { released: boolean; drop?: () => void } = { released: false };
      locks.push(rec);
      const l: Lock & { addEventListener: (t: string, f: () => void) => void } = {
        release: async () => { rec.released = true; },
        addEventListener: (_t, f) => { rec.drop = f; },
      };
      return l;
    } : null,
    visible: () => shown,
    onShow: (f) => { listener = f; return () => { listener = null; }; },
  };
  return { env, locks, hide: () => { shown = false; locks.at(-1)?.drop?.(); listener?.(); }, show: () => { shown = true; listener?.(); }, listening: () => listener !== null };
}
const tick = () => new Promise((r) => setTimeout(r, 0));

test("holds the screen while on and lets go at stop", async () => {
  const f = fake();
  const stop = holdScreen(f.env);
  await tick();
  assert.equal(f.locks.length, 1);
  stop();
  await tick();
  assert.equal(f.locks[0].released, true);
  assert.equal(f.listening(), false);
});

test("asks again when the page is shown after being hidden", async () => {
  const f = fake();
  const stop = holdScreen(f.env);
  await tick();
  f.hide(); await tick();
  assert.equal(f.locks.length, 1, "no ask while hidden");
  f.show(); await tick();
  assert.equal(f.locks.length, 2);
  stop();
});

test("a browser without wake lock does nothing", () => {
  const f = fake(false);
  const stop = holdScreen(f.env);
  assert.equal(f.listening(), false);
  stop();
});

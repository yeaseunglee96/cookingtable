// S15P31E109-938: the waits of the upload keep counting while the screen is off (bgwait.ts), and one piece is given up only when it stands still (pieceput.ts).
import assert from "node:assert/strict";
import { test } from "node:test";
import { bgTimer, bgWait, setBackgroundWait, STEP_MS } from "../src/lib/bgwait";
import { FIRST_MS, MAX_MS, putPiece, runtimeXhr, STALL_MS } from "../src/lib/pieceput";

// a clock that only moves when a wait is asked for: each wait moves it by the time asked
function fakeClock() {
  let t = 0;
  const asked: number[] = [];
  return { now: () => t, asked, wait: async (ms: number) => { asked.push(ms); t += ms; await Promise.resolve(); }, move: (ms: number) => { t += ms; } };
}
const flush = async (n = 50) => { for (let i = 0; i < n; i++) await Promise.resolve(); };

test("a long timer is counted in steps the native wait can take, and fires once at its end", async () => {
  const c = fakeClock();
  let fired = 0;
  bgTimer(150_000, () => fired++, c.wait, c.now);
  await flush();
  assert.deepEqual(c.asked, [STEP_MS, STEP_MS, 30_000]);
  assert.equal(fired, 1);
});

test("a cancelled timer never fires", async () => {
  const c = fakeClock();
  let fired = 0;
  const cancel = bgTimer(150_000, () => fired++, c.wait, c.now);
  cancel();
  await flush();
  assert.equal(fired, 0);
});

test("the wall clock decides: a phone that slept through the time fires at the next look instead of waiting the whole time again", async () => {
  let t = 0, release!: () => void;
  const wait = (ms: number) => new Promise<void>((r) => { release = () => { t += ms; r(); }; });
  let fired = 0;
  bgTimer(120_000, () => fired++, wait, () => t);
  await flush();
  t += 200_000;   // asleep: the clock moved on while the first wait was pending
  release();
  await flush();
  assert.equal(fired, 1);
});

test("bgWait uses the native wait once it is set, and setTimeout when that fails", async () => {
  const asked: number[] = [];
  setBackgroundWait(async (ms) => { asked.push(ms); });
  try {
    await bgWait(1234);
    assert.deepEqual(asked, [1234]);
    setBackgroundWait(async () => { throw new Error("module gone"); });
    const t0 = Date.now();
    await bgWait(5);
    assert.ok(Date.now() - t0 >= 4, "fell back to a plain timer");
  } finally { setBackgroundWait(null); }
});

// ---------- one piece ----------
type FakeXhr = ReturnType<typeof fakeXhr>;
function fakeXhr() {
  const x = {
    status: 0, responseText: "", sent: null as unknown, headers: {} as Record<string, string>, method: "", url: "", aborted: false,
    onload: null as null | (() => void), onerror: null as null | (() => void), ontimeout: null as null | (() => void), onabort: null as null | (() => void),
    upload: { onprogress: null as null | ((e: { loaded?: number }) => void) },
    open(m: string, u: string) { x.method = m; x.url = u; },
    setRequestHeader(k: string, v: string) { x.headers[k] = v; },
    send(b: unknown) { x.sent = b; },
    abort() { x.aborted = true; x.onabort?.(); },
    answer(status: number, body: unknown) { x.status = status; x.responseText = JSON.stringify(body); x.onload?.(); },
  };
  return x;
}

// a clock whose waits end only when the test says so (tick), so progress and looks happen in a known order
function steppedClock() {
  let t = 0;
  const pending: Array<{ ms: number; go: () => void }> = [];
  return {
    now: () => t,
    wait: (ms: number) => new Promise<void>((r) => { pending.push({ ms, go: r }); }),
    tick: async () => { const w = pending.shift(); if (!w) return false; t += w.ms; w.go(); await flush(); return true; },
  };
}

test("a piece that keeps moving is not cut off, however long it takes, and its answer reads like a fetch answer", async () => {
  const c = steppedClock(), x = fakeXhr();
  const p = putPiece(() => x, "https://h/api/v1/uploads/u/parts/0", { "X-Part-Sha256": "abc" }, new Uint8Array([1, 2]), { wait: c.wait, now: c.now, lookMs: 10_000 });
  // 10 minutes of a slow connection: a few bytes more at every look (the old limit cut the piece off at 3 minutes)
  for (let i = 1; i <= 60; i++) { x.upload.onprogress?.({ loaded: i * 1000 }); assert.ok(await c.tick()); }
  assert.ok(c.now() >= 10 * 60_000);
  assert.equal(x.aborted, false);
  x.answer(201, { index: 0 });
  const r = await p;
  assert.deepEqual([r.ok, r.status, await r.json()], [true, 201, { index: 0 }]);
  assert.deepEqual([x.method, x.url, x.headers["X-Part-Sha256"]], ["PUT", "https://h/api/v1/uploads/u/parts/0", "abc"]);
  assert.deepEqual(x.sent, new Uint8Array([1, 2]));
});

test("a piece that stops moving is given up after the stall time, and the request is aborted", async () => {
  const c = fakeClock(), x: FakeXhr = fakeXhr();
  const p = putPiece(() => x, "u", {}, new Uint8Array(1), { wait: c.wait, now: c.now, lookMs: 5_000 });
  x.upload.onprogress?.({ loaded: 10 });
  const e: any = await p.catch((err) => err);
  assert.equal(e.stalled, "stalled");
  assert.ok(e instanceof Error);
  assert.ok(c.now() >= STALL_MS && c.now() < STALL_MS + 10_000);
  assert.equal(x.aborted, true);
});

test("a report of the same byte count is not movement", async () => {
  const c = fakeClock(), x: FakeXhr = fakeXhr();
  const p = putPiece(() => x, "u", {}, new Uint8Array(1), { wait: c.wait, now: c.now, lookMs: 5_000 });
  x.upload.onprogress?.({ loaded: 10 });
  const stop = setInterval(() => x.upload.onprogress?.({ loaded: 10 }), 0);
  try { assert.equal((await p.catch((err: any) => err)).stalled, "stalled"); } finally { clearInterval(stop); }
});

test("a piece with no progress report at all keeps the old 3-minute limit, and nothing goes past the whole limit", async () => {
  const c = fakeClock(), x: FakeXhr = fakeXhr();
  const e: any = await putPiece(() => x, "u", {}, new Uint8Array(1), { wait: c.wait, now: c.now, lookMs: 5_000 }).catch((err) => err);
  assert.equal(e.stalled, "no_start");
  assert.ok(c.now() >= FIRST_MS && c.now() < FIRST_MS + 10_000);
  const c2 = fakeClock(), y: FakeXhr = fakeXhr();
  let n = 0;
  const p = putPiece(() => y, "u", {}, new Uint8Array(1), { wait: async (ms) => { await c2.wait(ms); y.upload.onprogress?.({ loaded: ++n }); }, now: c2.now, lookMs: 60_000 });
  assert.equal((await p.catch((err) => err)).stalled, "too_long");
  assert.ok(c2.now() >= MAX_MS);
});

test("a connection error ends the piece at once, and Node (the tests) has no XMLHttpRequest, so fetch is used there as before", async () => {
  const c = fakeClock(), x: FakeXhr = fakeXhr();
  const p = putPiece(() => x, "u", {}, new Uint8Array(1), { wait: c.wait, now: c.now });
  x.onerror?.();
  assert.match((await p.catch((err) => err)).message, /연결할 수 없어요/);
  assert.equal(runtimeXhr(), null);
});

// 알림 스위치가 끊기던 문제 (S15P31E109-909, 팀원 QA 11/17). The switch used to show its new value only after the permission question, the scheduling and the save
// of all the app's data had finished (it flipped, snapped back and flipped again). lib/remindflow.ts shows the choice at once, starts the work once the thread is
// idle, runs one piece of work at a time with the last choice winning, and saves a time after its last press. Everything here runs on stand-ins: no phone.
import assert from "node:assert/strict";
import { test } from "node:test";
import { REMIND_DENIED, REMIND_FAILED, REMIND_OFF, type Remind } from "../src/lib/remindcore";
import { AFTER_MS, createRemindFlow, IDLE_FALLBACK_MS, realIdle, SETTLE_MS, type FlowView, type Timers } from "../src/lib/remindflow";

const tick = () => new Promise<void>((r) => setImmediate(r));   // lets every pending promise step run
const OFF18: Remind = { on: false, hour: 18, minute: 0 };
const ON18: Remind = { on: true, hour: 18, minute: 0 };

// a clock turned by hand, for the timers
function clock() {
  let now = 0, n = 0;
  const jobs: { at: number; id: number; run: () => void; live: boolean }[] = [];
  const timers: Timers = { set(run, ms) { const j = { at: now + ms, id: ++n, run, live: true }; jobs.push(j); return () => { j.live = false; }; } };
  return {
    timers,
    pending: () => jobs.filter((j) => j.live).length,
    advance(ms: number) {
      now += ms;
      for (const j of jobs.filter((x) => x.live && x.at <= now).sort((a, b) => a.at - b.at || a.id - b.id)) { j.live = false; j.run(); }
    },
  };
}

type Over = { schedule?: (r: Remind) => Promise<boolean>; save?: (r: Remind) => Promise<unknown>; settleMs?: number };
function setup(initial: Remind = OFF18, over: Over = {}) {
  let stored = initial;
  const log: string[] = [];
  const shows: FlowView[] = [];
  const saved: Remind[] = [];
  const idle: Array<() => void> = [];
  let busy = 0, maxBusy = 0;
  const time = clock();
  const flow = createRemindFlow({
    stored: () => stored,
    schedule: async (r) => {
      busy++; maxBusy = Math.max(maxBusy, busy); log.push(`schedule ${r.on ? "on" : "off"} ${r.hour}:${r.minute}`);
      try { return over.schedule ? await over.schedule(r) : r.on; } finally { busy--; }
    },
    save: async (r) => { log.push(`save ${r.on ? "on" : "off"} ${r.hour}:${r.minute}`); if (over.save) await over.save(r); saved.push(r); stored = r; },
    after: (run) => { idle.push(run); },
    timers: time.timers,
    show: (v) => { shows.push(v); },
    done: (r) => `done ${r.hour}:${r.minute}`,
    settleMs: over.settleMs,
  });
  return {
    flow, log, shows, saved, time,
    runIdle: () => { idle.splice(0).forEach((f) => f()); },
    idleCount: () => idle.length,
    setStored: (r: Remind) => { stored = r; },
    maxBusy: () => maxBusy,
    last: () => shows[shows.length - 1],
  };
}
const on = (c: Remind): Remind => ({ ...c, on: true });
const off = (c: Remind): Remind => ({ ...c, on: false });
const plus5 = (c: Remind): Remind => ({ ...c, minute: (c.minute + 5) % 60 });

test("the switch is drawn at once; nothing is asked of the phone before the thread is idle", async () => {
  const t = setup();
  t.flow.ask(on);
  assert.deepEqual(t.last().want, ON18, "shown before any work: the switch does not wait");
  assert.equal(t.last().note, "");
  await tick();
  assert.deepEqual(t.log, [], "no permission question, no scheduling, no save yet");
  assert.equal(t.idleCount(), 1, "the work is queued for when the thread is idle");
  t.runIdle(); await tick();
  assert.deepEqual(t.log, ["schedule on 18:0", "save on 18:0"]);
  assert.deepEqual(t.saved, [ON18]);
  assert.deepEqual(t.last(), { want: null, note: "done 18:0" }, "then the saved value is shown, with its line");
});

test("when the phone refuses the notification the switch goes back and says why (it is saved as off)", async () => {
  const t = setup(OFF18, { schedule: async () => false });
  t.flow.ask(on);
  assert.equal(t.last().want?.on, true, "first it follows the finger");
  t.runIdle(); await tick();
  assert.deepEqual(t.saved, [OFF18], "never saved as on: no reminder would come");
  assert.deepEqual(t.last(), { want: null, note: REMIND_DENIED });
});

test("a failing notification call is told and saved as off, and the next try is not blocked", async () => {
  let fail = true;
  const t = setup(OFF18, { schedule: async (r) => { if (fail) throw new Error("native"); return r.on; } });
  t.flow.ask(on); t.runIdle(); await tick();
  assert.deepEqual(t.saved, [OFF18]);
  assert.deepEqual(t.last(), { want: null, note: REMIND_FAILED });
  fail = false;
  t.flow.ask(on); t.runIdle(); await tick();
  assert.deepEqual(t.saved[1], ON18);
  assert.equal(t.last().note, "done 18:0");
});

test("turning it off cancels and says so", async () => {
  const t = setup(ON18);
  t.flow.ask(off); t.runIdle(); await tick();
  assert.deepEqual(t.log, ["schedule off 18:0", "save off 18:0"]);
  assert.deepEqual(t.last(), { want: null, note: REMIND_OFF });
});

test("on and off again before anything started does nothing at all", async () => {
  const t = setup(OFF18);
  t.flow.ask(on); t.flow.ask(off);
  assert.deepEqual(t.last().want, OFF18, "back to what is saved");
  t.runIdle(); await tick();
  assert.deepEqual(t.log, [], "no call to the phone, no save");
  assert.equal(t.last().want, null, "and nothing is left waiting");
});

test("a round that had nothing to do does not lock the flow: the next press still works", async () => {
  // such a round ends before its promise is even assigned; a lock made of that promise stayed shut for ever (the test "a screen drawn again" found it)
  const t = setup(OFF18);
  t.flow.ask(on); t.flow.ask(off); t.runIdle(); await tick();
  assert.deepEqual(t.log, []);
  await t.flow.flush();                                    // and a flush with nothing waiting is no round either
  t.flow.ask(on); t.runIdle(); await tick();
  assert.deepEqual(t.saved, [ON18]);
  assert.deepEqual(t.last(), { want: null, note: "done 18:0" });
});

test("a time still being changed is saved once, after its last press; every press is drawn at once", async () => {
  const t = setup(ON18);
  for (let i = 0; i < 5; i++) t.flow.ask(plus5);
  assert.deepEqual(t.last().want, { on: true, hour: 18, minute: 25 }, "five presses built on each other and were all drawn");
  assert.equal(t.shows.length, 5);
  assert.equal(t.time.pending(), 1, "one waiting timer: each press replaced the one before it");
  t.time.advance(SETTLE_MS - 1); await tick();
  assert.equal(t.idleCount(), 0, "still waiting for one more press");
  t.time.advance(1); t.runIdle(); await tick();
  assert.deepEqual(t.log, ["schedule on 18:25", "save on 18:25"], "one scheduling and one save for five presses");
});

test("a switch pressed while a time waits takes the time with it, at once", async () => {
  const t = setup(OFF18);
  t.flow.ask(on); t.runIdle(); await tick();   // on at 18:00
  t.log.length = 0;
  t.flow.ask(plus5);
  assert.equal(t.time.pending(), 1);
  t.flow.ask(off);
  assert.equal(t.time.pending(), 0, "the time's timer was dropped: the switch starts the work");
  t.runIdle(); await tick();
  assert.deepEqual(t.log, ["schedule off 18:5", "save off 18:5"]);
});

test("two pieces of work never overlap, and the last choice wins", async () => {
  const gates: Array<(ok: boolean) => void> = [];
  const t = setup(OFF18, { schedule: () => new Promise<boolean>((resolve) => { gates.push(resolve); }) });
  t.flow.ask(on); t.runIdle(); await tick();
  assert.equal(gates.length, 1, "the first scheduling is in flight (say, the permission question is open)");
  t.flow.ask(plus5);                                       // the person goes on pressing meanwhile
  t.flow.ask(plus5);
  assert.equal(t.last().want?.minute, 10, "still drawn at once");
  t.time.advance(SETTLE_MS); t.runIdle(); await tick();
  assert.equal(gates.length, 1, "a second one does not start while the first runs");
  gates[0](true); await tick();
  assert.equal(gates.length, 2, "it starts after the first, with the latest choice");
  gates[1](true); await tick();
  assert.equal(t.maxBusy(), 1);
  assert.deepEqual(t.saved, [ON18, { on: true, hour: 18, minute: 10 }]);
  assert.deepEqual(t.last(), { want: null, note: "done 18:10" }, "the first one was not announced: it was already out of date");
});

test("a choice that comes back to what was just saved does not call the phone again", async () => {
  const gates: Array<(ok: boolean) => void> = [];
  const t = setup(OFF18, { schedule: () => new Promise<boolean>((resolve) => { gates.push(resolve); }) });
  t.flow.ask(on); t.runIdle(); await tick();
  t.flow.ask(off); t.flow.ask(on);                         // off and on again while the first is in flight
  gates[0](true); await tick();
  assert.equal(gates.length, 1, "the answer already matches the last choice");
  assert.deepEqual(t.saved, [ON18]);
});

test("leaving the screen saves a time that was still waiting, without waiting for the timer", async () => {
  const t = setup(ON18);
  t.flow.ask(plus5);
  assert.equal(t.time.pending(), 1);
  await t.flow.flush();
  assert.equal(t.time.pending(), 0, "its timer is gone");
  assert.deepEqual(t.log, ["schedule on 18:5", "save on 18:5"]);
});

test("a screen that is gone is not drawn on, but its last choice is still kept", async () => {
  const t = setup(OFF18);
  const detach = t.flow.attach();
  t.flow.ask(on);
  const drawn = t.shows.length;
  detach();                                                // the screen goes away with the choice still waiting
  await tick();
  assert.deepEqual(t.saved, [ON18], "it was kept");
  assert.equal(t.shows.length, drawn, "nothing was drawn on the gone screen");
  t.flow.ask(off);
  assert.equal(t.shows.length, drawn, "and a press after that is ignored");
});

test("a screen drawn again (the effect re-runs) works as before", async () => {
  const t = setup(OFF18);
  const detach = t.flow.attach();
  detach();
  t.flow.attach();
  t.flow.ask(on); t.runIdle(); await tick();
  assert.deepEqual(t.saved, [ON18]);
});

test("a change made on another screen is followed: the next press builds on what is saved now", async () => {
  const t = setup(OFF18);
  t.setStored({ on: true, hour: 20, minute: 30 });         // the bell sheet changed it
  t.flow.ask(off);
  assert.deepEqual(t.last().want, { on: false, hour: 20, minute: 30 });
  t.runIdle(); await tick();
  assert.deepEqual(t.log, ["schedule off 20:30", "save off 20:30"]);
});

test("a save that fails does not wedge the flow", async () => {
  let failing = true;
  const t = setup(OFF18, { save: async () => { if (failing) throw new Error("disk full"); } });
  t.flow.ask(on); t.runIdle(); await tick();
  assert.equal(t.last().want, null, "the screen is not left showing a choice that is waiting for ever");
  failing = false;
  t.setStored(OFF18);
  t.flow.ask(on); t.runIdle(); await tick();
  assert.equal(t.log.filter((l) => l.startsWith("schedule")).length, 2, "the next press still works");
});

test("a press that changes nothing is ignored", async () => {
  const t = setup(ON18);
  t.flow.ask((c) => ({ ...c }));
  assert.equal(t.shows.length, 0);
  assert.equal(t.time.pending(), 0);
  assert.equal(t.idleCount(), 0);
});

test("an hour or minute outside the clock is brought back into it before it is shown or saved", async () => {
  const t = setup(ON18);
  t.flow.ask((c) => ({ ...c, hour: 31, minute: 25 }));
  assert.deepEqual(t.last().want, { on: true, hour: 18, minute: 25 }, "the hour that is no hour falls back, the minute that fits is kept");
  t.flow.ask((c) => ({ ...c, minute: 75 }));
  assert.deepEqual(t.last().want, { on: true, hour: 18, minute: 0 }, "a minute that is no minute falls back to :00: nothing out of range is ever shown or saved");
  t.time.advance(SETTLE_MS); t.runIdle(); await tick();
  assert.deepEqual(t.log, [], "…and the time that ended up equal to what is saved calls nothing");
});

test("no settle time: a time is applied like a switch", async () => {
  const t = setup(ON18, { settleMs: 0 });
  t.flow.ask(plus5);
  assert.equal(t.time.pending(), 0);
  t.runIdle(); await tick();
  assert.deepEqual(t.log, ["schedule on 18:5", "save on 18:5"]);
});

// ---------- the idle scheduler ----------
test("on the phone the work waits for requestIdleCallback with a timeout, and the cancel is passed on", () => {
  const g = globalThis as unknown as Record<string, unknown>;
  const calls: Array<{ cb: () => void; timeout?: number }> = [];
  const cancelled: number[] = [];
  const had = { r: g.requestIdleCallback, c: g.cancelIdleCallback };
  g.requestIdleCallback = (cb: () => void, o?: { timeout?: number }) => { calls.push({ cb, timeout: o?.timeout }); return 7; };
  g.cancelIdleCallback = (h: number) => { cancelled.push(h); };
  try {
    let ran = 0;
    const cancel = realIdle.request(() => { ran++; }, AFTER_MS);
    assert.equal(calls.length, 1);
    assert.equal(calls[0].timeout, AFTER_MS, "it may wait no longer than this");
    assert.equal(ran, 0, "not run in the press itself");
    calls[0].cb();
    assert.equal(ran, 1);
    cancel();
    assert.deepEqual(cancelled, [7]);
  } finally { g.requestIdleCallback = had.r; g.cancelIdleCallback = had.c; }
});

test("where there is no requestIdleCallback (the iPhone's browser) a short pause stands in, and it can be cancelled", async () => {
  const g = globalThis as unknown as Record<string, unknown>;
  const had = { r: g.requestIdleCallback, c: g.cancelIdleCallback };
  delete g.requestIdleCallback; delete g.cancelIdleCallback;
  try {
    let ran = 0;
    realIdle.request(() => { ran++; }, AFTER_MS);
    assert.equal(ran, 0, "not run in the press itself");
    await new Promise((r) => setTimeout(r, IDLE_FALLBACK_MS + 60));
    assert.equal(ran, 1);
    let cancelledRan = 0;
    realIdle.request(() => { cancelledRan++; }, AFTER_MS)();
    await new Promise((r) => setTimeout(r, IDLE_FALLBACK_MS + 60));
    assert.equal(cancelledRan, 0);
  } finally { g.requestIdleCallback = had.r; g.cancelIdleCallback = had.c; }
});

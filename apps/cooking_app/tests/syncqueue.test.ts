// Retry queue for app-service sync: kept on failure, removed on success, conflict, deletion or too many tries.
// S15P31E109-639: put back when the record changed while it was being sent.
// S15P31E109-715: what waits for the server is asked again (keepAsking), not only at the next app start.
// S15P31E109-972: what the phone sends at app start, in order (afterStart).
import assert from "node:assert/strict";
import { test } from "node:test";
import { afterStart, askPause, ASK_PAUSES_MS, enqueue, flush, keepAsking, MAX_TRIES, mergeRun, serverAnswered, settleRun, syncNote, syncStamp, type Pending, type SendOutcome, type Syncable, type Timers } from "../src/lib/syncqueue";

test("enqueue keeps one entry per record", () => {
  assert.deepEqual(enqueue(enqueue([], "a"), "a"), [{ id: "a", tries: 0 }]);
});

test("a failed send stays for later and counts the try", async () => {
  const r = await flush([{ id: "a", tries: 0 }], async () => { throw new Error("offline"); }, () => true);
  assert.deepEqual(r.queue, [{ id: "a", tries: 1, lastError: "offline" }]);
  assert.deepEqual(r.sent, []);
});

test("success, conflict and deleted records leave the queue", async () => {
  const out: Record<string, SendOutcome> = { a: "sent", b: "conflict", c: "retry" };
  const r = await flush([{ id: "a", tries: 2 }, { id: "b", tries: 0 }, { id: "c", tries: 0 }, { id: "gone", tries: 0 }],
    async (id) => out[id], (id) => id !== "gone");
  assert.deepEqual(r.sent, ["a"]);
  assert.deepEqual(r.dropped, ["b", "gone"]);
  assert.deepEqual(r.queue.map((p) => p.id), ["c"]);
});

test("gives up after the maximum number of tries", async () => {
  const r = await flush([{ id: "a", tries: MAX_TRIES - 1 }], async () => "retry", () => true);
  assert.deepEqual(r.dropped, ["a"]);
});

// S15P31E109-557: the run's answer used to be put in place of the live queue
test("a record queued while a run is sending stays in the queue", async () => {
  let live: Pending[] = [{ id: "a", tries: 0 }];
  const started = live;
  // "b" is queued (a second record saved) while "a" is on its way to the server
  const answer = await flush(started, async () => { live = enqueue(live, "b"); return "sent"; }, () => true);
  assert.deepEqual(answer.queue, []);                                           // the run's own answer knows nothing about "b"
  assert.deepEqual(mergeRun(live, started, answer.queue), [{ id: "b", tries: 0 }]);
});

test("the records a run began with take its answer: sent and given-up ones leave, a failed one keeps its new try count", async () => {
  const started: Pending[] = [{ id: "a", tries: 0 }, { id: "b", tries: 0 }, { id: "c", tries: 1 }];
  const out: Record<string, SendOutcome> = { a: "sent", b: "conflict", c: "retry" };
  const answer = await flush(started, async (id) => out[id], () => true);
  assert.deepEqual(mergeRun(started, started, answer.queue), [{ id: "c", tries: 2, lastError: undefined }]);
});

test("records queued during a run come after the older ones, in the order they were queued", () => {
  const started: Pending[] = [{ id: "a", tries: 0 }];
  const live: Pending[] = [{ id: "a", tries: 0 }, { id: "b", tries: 0 }, { id: "c", tries: 0 }];
  assert.deepEqual(mergeRun(live, started, [{ id: "a", tries: 1, lastError: "offline" }]),
    [{ id: "a", tries: 1, lastError: "offline" }, { id: "b", tries: 0 }, { id: "c", tries: 0 }]);
});

test("a record taken off the live queue during a run (all records erased) is not brought back", () => {
  const started: Pending[] = [{ id: "a", tries: 0 }];
  assert.deepEqual(mergeRun([], started, [{ id: "a", tries: 1 }]), []);
});

test("the person hears 서버에도 저장했어요 only for a record that was sent", async () => {
  const sent = await flush([{ id: "a", tries: 0 }], async () => "sent", () => true);
  assert.equal(syncNote("a", sent, false), "서버에도 저장했어요");
  // 409: another device already sent newer steps, so this phone's version was not saved
  const conflict = await flush([{ id: "a", tries: 0 }], async () => "conflict", () => true);
  assert.equal(syncNote("a", conflict, false), "서버에는 저장하지 못했어요");
  // too many tries: the run gave up on it
  const tired = await flush([{ id: "a", tries: MAX_TRIES - 1 }], async () => "retry", () => true);
  assert.equal(syncNote("a", tired, false), "서버에는 저장하지 못했어요");
});

test("a record that failed this time and waits for the next run says so, and an unknown record gets no claim", async () => {
  const waiting = await flush([{ id: "a", tries: 0 }], async () => { throw new Error("offline"); }, () => true);
  assert.equal(syncNote("a", waiting, true), "인터넷이 연결되면 다시 저장할게요");
  assert.equal(syncNote("z", { sent: ["a"], dropped: [] }, false), "");
});

// ---------- S15P31E109-639: "gone", and a record that changed while it was being sent ----------
test("a record the server says was deleted on another phone leaves the queue and is not tried again", async () => {
  const r = await flush([{ id: "a", tries: 0 }, { id: "b", tries: 0 }], async (id) => (id === "a" ? "gone" : "sent"), () => true);
  assert.deepEqual(r.dropped, ["a"]);
  assert.deepEqual(r.sent, ["b"]);
  assert.deepEqual(r.queue, []);
});

const base: Syncable = { dish: "오늘의 요리", date: "2026-11-11", duration: 60, mark: true, train: false, steps: [{ label: "썰기", start: 0, end: 30 }, { label: "볶기", start: 30, end: 60, wrong: true }] };

test("the stamp of a record changes with what a send puts on the server, and with nothing else", () => {
  const stamp = syncStamp(base);
  assert.equal(syncStamp({ ...base }), stamp);
  const changes: Partial<Syncable>[] = [
    { dish: "김치볶음밥" }, { date: "2026-11-12" }, { duration: 61 }, { mark: false }, { train: true }, { confirmMode: "all" }, { readId: "r1" },
    { upload: { request_id: "q1", state: "done", sent: "now" } }, { steps: [{ label: "썰기", start: 0, end: 31 }] },
    { steps: [{ label: "썰기", start: 0, end: 30 }, { label: "볶기", start: 30, end: 60, wrong: false }] },
  ];
  for (const change of changes) assert.notEqual(syncStamp({ ...base, ...change }), stamp, JSON.stringify(change));
  // what stays on the phone, and the server's own revision, are not part of it: editing those must not start a send
  const more = { ...base, info: { ingr: "계란", serv: "2", level: "쉬움", note: "", tip: "" }, cover: 1, coverPhoto: "file:///x.jpg", uploadNote: "올리는 중", stepRev: 7, delivery: { upload_id: "u", at: "now", done: false } };
  assert.equal(syncStamp(more), stamp);
  // a flag that is missing and one that is false are the same step
  assert.equal(syncStamp({ ...base, steps: base.steps.map((s) => ({ ...s, wrong: !!s.wrong })) }), stamp);
});

// A phone, the way state.tsx runs the queue (retryOnce) and RenameSheet renames (updateRecord, then syncToService → enqueue).
// `server` lists the dish name each send put there: the first call of a send carries the name the record has when the send begins.
type Mine = Syncable & { id: string };
function makePhone(first: Partial<Mine> = {}) {
  const phone = {
    records: [{ id: "x", ...base, ...first }] as Mine[],
    live: [{ id: "x", tries: 0 }] as Pending[],
    server: [] as string[], trains: [] as boolean[],
    change(patch: Partial<Mine>) { this.records = this.records.map((r) => ({ ...r, ...patch })); this.live = enqueue(this.live, "x"); },
    async run(outcome: SendOutcome = "sent", during?: () => void) {
      const started = this.live, stamps: Record<string, string> = {};
      const answer = await flush(started, async (id) => {
        const rec = this.records.find((r) => r.id === id)!;
        stamps[id] = syncStamp(rec);
        this.server.push(rec.dish); this.trains.push(rec.train);
        await Promise.resolve();                    // the network
        during?.();                                  // the person changes something while it is on its way
        return outcome;
      }, (id) => this.records.some((r) => r.id === id));
      const out = settleRun(this.live, started, answer, stamps, (id) => { const r = this.records.find((x) => x.id === id); return r && syncStamp(r); });
      this.live = out.queue;
      return { ...out, answer };
    },
  };
  return phone;
}

test("a name typed while the record is being sent reaches the server", async () => {
  const p = makePhone();
  const first = await p.run("sent", () => p.change({ dish: "김치볶음밥" }));
  assert.deepEqual(p.server, ["오늘의 요리"]);                   // the send in flight carried the old name
  assert.deepEqual(first.changed, ["x"]);
  assert.deepEqual(first.answer.sent, ["x"]);
  assert.deepEqual(p.live, [{ id: "x", tries: 0 }]);            // so the record is not taken out as sent
  const second = await p.run();
  assert.deepEqual(p.server, ["오늘의 요리", "김치볶음밥"]);       // and the next send puts the new name there
  assert.deepEqual(second.changed, []);
  assert.deepEqual(p.live, []);
});

test("before: the run took the renamed record out of the queue as sent, so the new name was never sent", async () => {
  // the same sequence with mergeRun alone (what the run did before): the rename's enqueue is a no-op while the record is still queued
  let live: Pending[] = [{ id: "x", tries: 0 }];
  const started = live;
  const answer = await flush(started, async () => { live = enqueue(live, "x"); return "sent"; }, () => true);
  assert.deepEqual(live, [{ id: "x", tries: 0 }]);
  assert.deepEqual(mergeRun(live, started, answer.queue), []);
});

test("a record that did not change while it was being sent is not sent again", async () => {
  const p = makePhone();
  const r = await p.run();
  assert.deepEqual(r.changed, []);
  assert.deepEqual(p.live, []);
  assert.equal(p.server.length, 1);
  // what stays on the phone changing meanwhile does not start another send either
  const q = makePhone();
  await q.run("sent", () => { q.records = q.records.map((x) => ({ ...x, stepRev: 3, uploadNote: "서버 확인 중…" })); });
  assert.deepEqual(q.live, []);
});

test("a consent switched off while the record is being sent is sent again, so the server ends with the last answer", async () => {
  const p = makePhone({ train: true });
  await p.run("sent", () => p.change({ train: false }));
  assert.deepEqual(p.trains, [true]);                            // the send in flight ends by putting "on" on the server
  assert.deepEqual(p.live, [{ id: "x", tries: 0 }]);
  await p.run();
  assert.deepEqual(p.trains, [true, false]);                     // the next one puts the person's last answer there
  assert.deepEqual(p.live, []);
});

test("a record the server refused as a conflict is sent once more when it changed meanwhile, and not again after that", async () => {
  const p = makePhone();
  const first = await p.run("conflict", () => p.change({ dish: "새 이름" }));
  assert.deepEqual(first.answer.dropped, ["x"]);
  assert.deepEqual(first.changed, ["x"]);                        // the name goes with the first call of a send, which a conflict (the steps) comes after
  assert.deepEqual(p.live, [{ id: "x", tries: 0 }]);
  const second = await p.run("conflict");
  assert.deepEqual(second.changed, []);
  assert.deepEqual(p.live, []);
  assert.deepEqual(p.server, ["오늘의 요리", "새 이름"]);
});

test("a record that is gone from the phone, or was deleted on another phone, is never queued again", async () => {
  const p = makePhone();
  const deleted = await p.run("sent", () => { p.records = []; p.live = []; });   // the person deleted it while it was on its way
  assert.deepEqual(deleted.changed, []);
  assert.deepEqual(p.live, []);
  // refused as "gone" after it changed: the caller removes the phone's copy first, so there is nothing left to send
  const q = makePhone();
  const gone = await q.run("gone", () => q.change({ dish: "다른 이름" }));
  assert.deepEqual(gone.answer.dropped, ["x"]);
  const again = settleRun(q.live, [{ id: "x", tries: 0 }], gone.answer, { x: syncStamp(base) }, () => undefined);
  assert.deepEqual(again.changed, []);
  assert.deepEqual(again.queue, []);
});

test("a record queued after a run began, and one that failed, are not lost or counted twice", async () => {
  const live: Pending[] = [{ id: "x", tries: 0 }, { id: "y", tries: 0 }];
  const started = live;
  const answer = await flush(started, async (id) => (id === "x" ? "sent" : "retry"), () => true);
  const out = settleRun([...live, { id: "z", tries: 0 }], started, answer, { x: "same" }, (id) => (id === "x" ? "same" : undefined));
  assert.deepEqual(out.changed, []);
  assert.deepEqual(out.queue.map((p) => p.id), ["y", "z"]);
  assert.equal(out.queue[0].tries, 1);
});

// ---------- S15P31E109-715: asking again until the server answers ----------
// a clock that only moves when the test says so: every timer that was set is kept with its wait and fired by hand
function fakeTimers() {
  const live = new Map<number, { f: () => void; ms: number }>();
  let n = 0;
  const timers: Timers = { set: (f, ms) => { live.set(++n, { f, ms }); return n; }, clear: (h) => { live.delete(h as number); } };
  return {
    timers,
    waits: () => [...live.values()].map((t) => t.ms),
    // fires the oldest timer and lets whatever it started finish
    fire: async () => { const first = [...live.entries()][0]; live.delete(first[0]); first[1].f(); await settle(); },
  };
}
const settle = () => new Promise<void>((r) => setImmediate(r));

test("the pause grows 15 s, 30 s, 1 min, 2 min and then stays at 2 min", () => {
  assert.deepEqual(ASK_PAUSES_MS, [15_000, 30_000, 60_000, 120_000]);
  assert.deepEqual([1, 2, 3, 4, 5, 9].map(askPause), [15_000, 30_000, 60_000, 120_000, 120_000, 120_000]);
  assert.equal(askPause(0), 15_000);
});

test("nothing is scheduled while nothing waits", async () => {
  const c = fakeTimers();
  let asked = 0;
  const a = keepAsking(async () => { asked++; return true; }, c.timers);
  await a.poke();
  assert.equal(asked, 1);
  assert.deepEqual(c.waits(), []);
});

test("while something still waits it is asked again after a growing pause, and no more once nothing waits", async () => {
  const c = fakeTimers();
  let left = 4, asked = 0;
  const a = keepAsking(async () => { asked++; return --left <= 0; }, c.timers);
  await a.poke();
  assert.deepEqual(c.waits(), [15_000]);
  await c.fire(); assert.deepEqual(c.waits(), [30_000]);
  await c.fire(); assert.deepEqual(c.waits(), [60_000]);
  await c.fire();
  assert.equal(asked, 4);
  assert.deepEqual(c.waits(), [], "the fourth ask found nothing waiting");
});

test("an ask that throws counts as still waiting, and an answer that nothing waits starts the pauses over", async () => {
  const c = fakeTimers();
  const answers: (boolean | "throw")[] = ["throw", false, true, false];
  const a = keepAsking(async () => { const x = answers.shift()!; if (x === "throw") throw new TypeError("Network request failed"); return x; }, c.timers);
  await a.poke();
  assert.deepEqual(c.waits(), [15_000]);
  await c.fire(); assert.deepEqual(c.waits(), [30_000]);
  await c.fire(); assert.deepEqual(c.waits(), [], "true: nothing waits");
  await a.poke(); assert.deepEqual(c.waits(), [15_000], "the next time something waits the pauses start from the short one");
});

test("a poke while an ask is running does not start a second one at the same time, and it is not lost", async () => {
  const c = fakeTimers();
  let running = 0, peak = 0, asked = 0;
  let release: () => void = () => {};
  const a = keepAsking(async () => { asked++; running++; peak = Math.max(peak, running); await new Promise<void>((r) => { release = r; }); running--; return true; }, c.timers);
  const first = a.poke();
  await settle();
  const second = a.poke();   // for instance a record deleted just now, or the app coming back to the front
  const third = a.poke();    // and the browser going online
  await settle();
  assert.equal(asked, 1, "the first ask is still running");
  release(); await settle();
  assert.equal(asked, 2, "the pokes that came in meanwhile make one more ask after it, not two");
  release(); await Promise.all([first, second, third]); await settle();
  assert.equal(asked, 2);
  assert.equal(peak, 1, "never two at once");
  assert.deepEqual(c.waits(), []);
});

test("a poke takes the place of the pause that was waiting, and stop() cancels everything", async () => {
  const c = fakeTimers();
  let nothingWaits = false, asked = 0;
  const a = keepAsking(async () => { asked++; return nothingWaits; }, c.timers);
  await a.poke();
  assert.deepEqual(c.waits(), [15_000]);
  nothingWaits = true;
  await a.poke();            // the app came back to the front and the server was told
  assert.equal(asked, 2);
  assert.deepEqual(c.waits(), [], "the pause that was waiting is gone: there is one pause at a time");
  nothingWaits = false;
  await a.poke();
  assert.deepEqual(c.waits(), [15_000]);
  a.stop();
  assert.deepEqual(c.waits(), []);
  await a.poke();
  assert.equal(asked, 3, "stopped: no more asks");
});

test("stopped while an ask is running: nothing is scheduled after it ends", async () => {
  const c = fakeTimers();
  let release: () => void = () => {};
  const a = keepAsking(async () => { await new Promise<void>((r) => { release = r; }); return false; }, c.timers);
  const run = a.poke();
  await settle();
  a.stop();
  release(); await run; await settle();
  assert.deepEqual(c.waits(), []);
});

test("an answer with a status means the server was reached, an error without one means it was not", () => {
  for (const status of [200, 204, 400, 401, 404, 410, 429, 500, 502, 503]) assert.equal(serverAnswered(Object.assign(new Error("x"), { status })), true, String(status));
  assert.equal(serverAnswered(new TypeError("Network request failed")), false);
  assert.equal(serverAnswered(Object.assign(new Error("network"), { status: 0 })), false);   // the XMLHttpRequest path's lost connection
  assert.equal(serverAnswered(new Error("앱 서비스 연결이 꺼져 있어요")), false);             // no token to ask with: nothing was sent
  assert.equal(serverAnswered(null), false);
  assert.equal(serverAnswered(undefined), false);
});

// ---------- at app start (S15P31E109-972) ----------
// The order is what is tested: the queue and the restore together, then the steps the server misses, then the recipe info. A part that fails never stops the next one.
const later = () => new Promise<void>((r) => setImmediate(r));
function startParts(over: Partial<Record<"queue" | "restore" | "steps" | "infos", () => Promise<unknown>>> = {}) {
  const log: string[] = [];
  const gates: Record<string, () => void> = {};
  const part = (name: string) => async () => { log.push(`${name} start`); await new Promise<void>((r) => { gates[name] = r; }); log.push(`${name} end`); };
  const io = { queue: part("queue"), restore: part("restore"), steps: part("steps"), infos: part("infos"), ...over };
  return { log, gates, io };
}

test("at start the queue and the restore begin together, the steps follow only when both are through, then the info", async () => {
  const { log, gates, io } = startParts();
  const done = afterStart(io);
  assert.deepEqual(log, ["queue start", "restore start"], "both begin at once, in the same breath");
  gates.restore(); await later();
  assert.deepEqual(log, ["queue start", "restore start", "restore end"], "the restore alone is not enough: the queue may still change the server's revisions");
  gates.queue(); await later();
  assert.deepEqual(log.slice(3), ["queue end", "steps start"], "both are through: now the server is asked what it misses");
  gates.steps(); await later();
  assert.deepEqual(log.slice(5), ["steps end", "infos start"]);
  gates.infos(); await done;
  assert.deepEqual(log.slice(7), ["infos end"]);
});

test("a queue that finishes first also waits for the restore (which sorts the phone's records for the account that is logged in)", async () => {
  const { log, gates, io } = startParts();
  const done = afterStart(io);
  gates.queue(); await later();
  assert.deepEqual(log, ["queue start", "restore start", "queue end"]);            // no steps yet: the records are not sorted for the account
  gates.restore(); await later();
  assert.deepEqual(log.slice(3), ["restore end", "steps start"]);
  gates.steps(); await later(); gates.infos(); await done;
});

test("a part that fails (no network, a busy server) never stops the next one, and the start itself never rejects", async () => {
  const log: string[] = [];
  const fail = (name: string, how: "reject" | "throw") => (): Promise<unknown> => {
    log.push(name);
    if (how === "throw") throw new Error(`${name} threw before it returned a promise`);
    return Promise.reject(Object.assign(new Error("offline"), { status: 0 }));
  };
  const ok = (name: string) => async () => { log.push(name); };
  await afterStart({ queue: fail("queue", "reject"), restore: fail("restore", "throw"), steps: fail("steps", "reject"), infos: ok("infos") });
  assert.deepEqual(log, ["queue", "restore", "steps", "infos"]);                   // every part was told to run, in order, whatever the one before did
  log.length = 0;
  await afterStart({ queue: ok("queue"), restore: ok("restore"), steps: ok("steps"), infos: fail("infos", "reject") });
  assert.deepEqual(log, ["queue", "restore", "steps", "infos"]);
});

test("each part runs once per start", async () => {
  const count: Record<string, number> = { queue: 0, restore: 0, steps: 0, infos: 0 };
  const tick = (name: string) => async () => { count[name]++; };
  await afterStart({ queue: tick("queue"), restore: tick("restore"), steps: tick("steps"), infos: tick("infos") });
  assert.deepEqual(count, { queue: 1, restore: 1, steps: 1, infos: 1 });
});

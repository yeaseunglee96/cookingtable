// Records deleted on this phone must not come back from the team server at 기록 되살리기 (S15P31E109-557), and a record deleted on
// one phone must not come back on, or stay on, the other phones of the account (S15P31E109-639).
// S15P31E109-715: a deletion made offline is told when the connection is back, not only at the next app start.
import assert from "node:assert/strict";
import { test } from "node:test";
import { afterDelete, deleteSettled, isRecordDeleted, markDeleted, reconcileDeletes, withoutDeleted } from "../src/lib/deleted";
import { flush, keepAsking, type Pending, type Timers } from "../src/lib/syncqueue";

const server = (...ids: string[]) => ids.map((client_id) => ({ client_id, dish: client_id }));

test("deleted ids are added once each and the earlier ones stay", () => {
  assert.deepEqual(markDeleted(undefined, ["a"]), ["a"]);
  assert.deepEqual(markDeleted(["a"], ["b", "a", "b"]), ["a", "b"]);
  assert.deepEqual(markDeleted(["a", "b"], []), ["a", "b"]);
});

test("the server's records come back without the ones deleted here", () => {
  assert.deepEqual(withoutDeleted(server("r1", "r2", "r3"), ["r2"]).map((r) => r.client_id), ["r1", "r3"]);
  assert.deepEqual(withoutDeleted(server("r1", "r2"), ["r1", "r2"]), []);
});

test("nothing deleted (or an old save without the list) leaves the server's records as they are", () => {
  assert.deepEqual(withoutDeleted(server("r1", "r2"), []).map((r) => r.client_id), ["r1", "r2"]);
  assert.deepEqual(withoutDeleted(server("r1"), undefined).map((r) => r.client_id), ["r1"]);
});

test("the input lists are not changed", () => {
  const list = server("r1", "r2"), gone = ["r1"];
  withoutDeleted(list, gone);
  markDeleted(gone, ["r2"]);
  assert.deepEqual(list.map((r) => r.client_id), ["r1", "r2"]);
  assert.deepEqual(gone, ["r1"]);
});

test("restore picks only what is neither on the phone nor deleted here", () => {
  const onPhone = new Set(["r1"]);
  const add = withoutDeleted(server("r1", "r2", "r3"), markDeleted([], ["r2"])).filter((r) => !onPhone.has(r.client_id));
  assert.deepEqual(add.map((r) => r.client_id), ["r3"]);
});

// ---------- S15P31E109-639: deleting on every phone of the account ----------
type Phone = { records: { id: string; dish: string }[]; pending: Pending[]; deleted: string[]; deleting: string[] };
const phone = (...ids: string[]): Phone => ({ records: ids.map((id) => ({ id, dish: id })), pending: [], deleted: [], deleting: [] });
const ids = (p: Phone) => p.records.map((r) => r.id);

test("deleting a record takes it and its queued send away, and keeps its id to skip it and to tell the server", () => {
  const d: Phone = { ...phone("a", "b"), pending: [{ id: "a", tries: 0 }, { id: "b", tries: 1 }] };
  const next = afterDelete(d, "a");
  assert.deepEqual(ids(next), ["b"]);
  assert.deepEqual(next.pending, [{ id: "b", tries: 1 }]);   // a deleted record is never sent again
  assert.deepEqual(next.deleted, ["a"]);                      // 기록 되살리기 skips it on this phone
  assert.deepEqual(next.deleting, ["a"]);                     // and the server is told
  assert.deepEqual(ids(d), ["a", "b"]);                       // the input is not changed
  assert.deepEqual(d.pending.length, 2);
  assert.deepEqual(afterDelete(next, "a").deleting, ["a"]);   // deleting it again adds nothing
});

test("a pull that lists a record this phone still has removes it, with its queued send, and keeps the others", () => {
  const d: Phone = { ...phone("a", "b", "c"), pending: [{ id: "a", tries: 2 }, { id: "c", tries: 0 }] };
  const { data, removed } = reconcileDeletes(d, ["a", "zzz"]);
  assert.deepEqual(removed, ["a"]);                           // the caller deletes its video too
  assert.deepEqual(ids(data), ["b", "c"]);
  assert.deepEqual(data.pending, [{ id: "c", tries: 0 }]);
  assert.deepEqual(data.deleted, ["a"]);                      // it does not come back
  assert.deepEqual(ids(d), ["a", "b", "c"]);                  // the input is not changed
});

test("an older server (no list), an empty list, or a list of records this phone never had changes nothing, and says so with the same object", () => {
  const d = phone("a");
  assert.equal(reconcileDeletes(d, undefined).data, d);       // state.tsx restore skips its write when the data comes back as it was
  assert.equal(reconcileDeletes(d, []).data, d);
  assert.equal(reconcileDeletes(d, ["zzz"]).data, d);
  assert.deepEqual(reconcileDeletes(d, undefined).removed, []);
  assert.deepEqual(reconcileDeletes(d, ["zzz"]).removed, []);
});

test("an id this phone is telling the server is done once the server lists it", () => {
  const d: Phone = { ...phone("b"), deleted: ["a", "x"], deleting: ["a", "x"] };
  const { data, removed } = reconcileDeletes(d, ["a"]);
  assert.deepEqual(removed, []);                              // it is not on the phone any more
  assert.deepEqual(data.deleting, ["x"]);                     // x still has to be told
  assert.deepEqual(data.deleted, ["a", "x"]);
});

// two phones and the server, the way the app uses them: the server keeps the records a phone sends and the ids it is told were deleted
class FakeServer {
  records = new Map<string, { client_id: string; dish: string }>();
  gone = new Set<string>();
  put(id: string, dish: string) {
    if (this.gone.has(id)) throw Object.assign(new Error("앱 서비스 오류(410)"), { status: 410, code: "record_deleted" });
    this.records.set(id, { client_id: id, dish });
  }
  del(id: string) { this.gone.add(id); }
  get() { return { records: [...this.records.values()].filter((r) => !this.gone.has(r.client_id)), deleted: [...this.gone] }; }
}
// state.tsx restore: the server's list first, then what is new for this phone
function pull(p: Phone, s: FakeServer): Phone {
  const { records, deleted } = s.get();
  const { data } = reconcileDeletes(p, deleted);
  const have = new Set(data.records.map((r) => r.id));
  const add = withoutDeleted(records, markDeleted(data.deleted, deleted)).filter((r) => !have.has(r.client_id)).map((r) => ({ id: r.client_id, dish: r.dish }));
  return { ...data, records: [...add, ...data.records] };
}
// state.tsx tellServer
function tell(p: Phone, s: FakeServer): Phone { for (const id of p.deleting) s.del(id); return { ...p, deleting: [] }; }

test("a record deleted on phone A does not come back on a new phone and leaves phone B, which had it", async () => {
  const s = new FakeServer();
  let a = phone("x", "y");
  for (const r of a.records) s.put(r.id, r.dish);             // A has sent both
  let b = pull(phone(), s);                                   // B logged in: both come back (recipe only)
  assert.deepEqual(ids(b), ["x", "y"]);

  a = tell(afterDelete(a, "x"), s);                           // the person deletes x on A
  assert.deepEqual(ids(pull(phone(), s)), ["y"]);             // a new phone C does not get x back
  b = pull(b, s);                                             // B hears about it at its next start
  assert.deepEqual(ids(b), ["y"]);
  assert.deepEqual(b.deleted, ["x"]);
  assert.deepEqual(ids(pull(a, s)), ["y"]);                   // A itself: still deleted

  // B had changed x's name and queued it just before it heard: the server refuses the late save, and B drops it
  const late: Phone = { ...phone("x"), pending: [{ id: "x", tries: 0 }] };
  const run = await flush(late.pending, async (id) => { try { s.put(id, "다른 이름"); return "sent"; } catch (e) { return isRecordDeleted(e) ? "gone" : "retry"; } }, () => true);
  assert.deepEqual(run.dropped, ["x"]);
  assert.deepEqual(run.queue, []);
  assert.equal(s.records.get("x")?.dish, "x");                // the server's copy was not changed either
});

test("a deletion made offline stays on the list and is told later, once", () => {
  const s = new FakeServer();
  s.put("x", "x");
  let a = afterDelete(phone("x"), "x");
  assert.deepEqual(a.deleting, ["x"]);                        // nothing reached the server yet
  assert.deepEqual(ids(pull(phone(), s)), ["x"]);             // so another phone still sees it, until A is online
  a = tell(a, s);
  assert.deepEqual(a.deleting, []);
  assert.deepEqual(ids(pull(phone(), s)), []);
});

test("only a refusal that can never succeed ends the telling; everything else is tried again", () => {
  assert.equal(deleteSettled(Object.assign(new Error("x"), { status: 400 })), true);    // an id the server does not store
  assert.equal(deleteSettled(Object.assign(new Error("x"), { status: 410 })), true);    // the account is gone
  for (const status of [0, 401, 404, 405, 429, 500, 502, 503]) assert.equal(deleteSettled(Object.assign(new Error("x"), { status })), false, String(status));
  assert.equal(deleteSettled(new Error("앱 서비스 연결이 꺼져 있어요")), false);
  assert.equal(deleteSettled(undefined), false);
});

test("410 record_deleted is a deleted record; the 410 of a deleted account is not", () => {
  assert.equal(isRecordDeleted(Object.assign(new Error("x"), { status: 410, code: "record_deleted" })), true);
  assert.equal(isRecordDeleted(Object.assign(new Error("x"), { status: 410, code: "Gone" })), false);
  assert.equal(isRecordDeleted(Object.assign(new Error("x"), { status: 410 })), false);
  assert.equal(isRecordDeleted(Object.assign(new Error("x"), { status: 409, code: "record_deleted" })), false);
  assert.equal(isRecordDeleted(null), false);
});

// ---------- S15P31E109-715: a deletion made offline is told without closing the app ----------
// Found on a Galaxy S22: delete a record in airplane mode, switch the connection back on: the other phone kept the record until the app was closed
// and opened again, because the telling (state.tsx tellServer) ran only at the start and right after the deletion.
function clock() {
  const live = new Map<number, { f: () => void; ms: number }>();
  let n = 0;
  const timers: Timers = { set: (f, ms) => { live.set(++n, { f, ms }); return n; }, clear: (h) => { live.delete(h as number); } };
  const settle = () => new Promise<void>((r) => setImmediate(r));
  return { timers, waits: () => [...live.values()].map((t) => t.ms), fire: async () => { const first = [...live.entries()][0]; live.delete(first[0]); first[1].f(); await settle(); }, settle };
}
// the phone's telling and the asking around it, the way state.tsx wires them: one telling at a time, a failure that may pass (offline) keeps the id
function wiredPhone(server: FakeServer, p: Phone, net: { online: boolean }) {
  const phoneNow = { p };
  const calls: string[] = [];
  let telling: Promise<void> | null = null;
  const tellServer = () => (telling ??= (async () => {
    while (phoneNow.p.deleting.length) {
      const id = phoneNow.p.deleting[0];
      try {
        if (!net.online) throw new TypeError("Network request failed");
        calls.push(id); server.del(id);
      } catch (e) { if (!deleteSettled(e)) return; }
      phoneNow.p = { ...phoneNow.p, deleting: phoneNow.p.deleting.filter((x) => x !== id) };
    }
  })().finally(() => { telling = null; }));
  const c = clock();
  const asker = keepAsking(async () => { await tellServer(); return !phoneNow.p.deleting.length; }, c.timers);
  return { phoneNow, calls, c, asker };
}

test("a deletion made offline is told when the connection comes back, without closing the app", async () => {
  const s = new FakeServer();
  s.put("x", "x");
  const net = { online: false };
  const w = wiredPhone(s, afterDelete(phone("x"), "x"), net);
  await w.asker.poke();                                          // deleteRecord: offline, so the id stays
  assert.deepEqual(w.phoneNow.p.deleting, ["x"]);
  assert.deepEqual(ids(pull(phone(), s)), ["x"]);                 // another phone still has it
  assert.deepEqual(w.c.waits(), [15_000]);                        // and the app asks again by itself
  net.online = true;                                             // the connection is back; the app was not closed
  await w.c.fire();
  assert.deepEqual(w.phoneNow.p.deleting, []);
  assert.deepEqual(ids(pull(phone(), s)), [], "the other phone does not get it any more");
  assert.deepEqual(w.c.waits(), [], "nothing is left to ask");
  assert.deepEqual(w.calls, ["x"]);
});

test("coming back to the front and going online at the same moment tell the server once", async () => {
  const s = new FakeServer();
  s.put("x", "x"); s.put("y", "y");
  const net = { online: false };
  const w = wiredPhone(s, afterDelete(afterDelete(phone("x", "y"), "x"), "y"), net);
  await w.asker.poke();
  assert.deepEqual(w.phoneNow.p.deleting, ["x", "y"]);
  net.online = true;
  await Promise.all([w.asker.poke(), w.asker.poke(), w.asker.poke()]);   // the app came to the front, a browser went online, another deletion
  await w.c.settle();
  assert.deepEqual(w.calls, ["x", "y"], "each id was told once, in order");
  assert.deepEqual(w.phoneNow.p.deleting, []);
  assert.deepEqual(w.c.waits(), []);
});

test("a server that keeps refusing is asked less and less often, not every few seconds", async () => {
  const s = new FakeServer();
  const net = { online: false };
  const w = wiredPhone(s, afterDelete(phone("x"), "x"), net);
  await w.asker.poke();
  const waits = [w.c.waits()[0]];
  for (let i = 0; i < 6; i++) { await w.c.fire(); waits.push(w.c.waits()[0]); }
  assert.deepEqual(waits, [15_000, 30_000, 60_000, 120_000, 120_000, 120_000, 120_000]);
  assert.deepEqual(w.phoneNow.p.deleting, ["x"], "the id is never given up on");
  w.asker.stop();
  assert.deepEqual(w.c.waits(), []);
});

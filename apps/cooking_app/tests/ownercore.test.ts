// S15P31E109-757 (QA C-10) · -765 (C-13): one phone, two accounts.
import assert from "node:assert/strict";
import { test } from "node:test";
import { detach, readyToSend, sortByAccount, type OwnedRec, type WaitingSend } from "../src/lib/ownercore";

type R = OwnedRec & { dish: string };
const rec = (id: string, extra: Partial<R> = {}): R => ({ id, dish: id, ...extra });
const ids = (rs: { id: string }[]) => rs.map((r) => r.id).sort();

test("the QA case: X's sent record is put away when Y logs in, so Y cannot see or send it", () => {
  // the phone used X before this change: X's record was sent (stepRev) but carries no account mark
  const s = sortByAccount([rec("r-bulgogi", { stepRev: 1 })], [], undefined, "user-Y", new Set());
  assert.deepEqual(ids(s.records), []);
  assert.equal(s.hidden, 1);
  assert.equal(s.switched, true);
  assert.deepEqual(ids(s.others[""].records), ["r-bulgogi"]);
});

test("X logging in again gets the record back (by the server's list, even with no mark)", () => {
  const away = sortByAccount([rec("r-bulgogi", { stepRev: 1 })], [], undefined, "user-Y", new Set());
  const s = sortByAccount(away.records, away.pending, away.others, "user-X", new Set(["r-bulgogi"]));
  assert.deepEqual(ids(s.records), ["r-bulgogi"]);
  assert.equal(s.records[0].ownerOf, "user-X");
  assert.equal(s.back, 1);
  assert.deepEqual(s.others, {});
  assert.equal(s.switched, false);
});

test("marked records go to their own account's box and come back to it", () => {
  const away = sortByAccount([rec("a", { ownerOf: "user-X" }), rec("b", { ownerOf: "user-Y", stepRev: 2 })], [], undefined, "user-Y", new Set(["b"]));
  assert.deepEqual(ids(away.records), ["b"]);
  assert.deepEqual(ids(away.others["user-X"].records), ["a"]);
  const back = sortByAccount(away.records, away.pending, away.others, "user-X", new Set(["a"]));
  assert.deepEqual(ids(back.records), ["a"]);
  assert.deepEqual(ids(back.others["user-Y"].records), ["b"]);
});

test("records made without a login are taken on by the account that logs in, as before", () => {
  const s = sortByAccount([rec("guest1"), rec("guest2", { stepRev: 0 })], [], undefined, "user-Y", new Set());
  assert.deepEqual(ids(s.records), ["guest1", "guest2"]);
  assert.equal(s.switched, false);
  assert.ok(s.records.every((r) => r.ownerOf === "user-Y"));
});

test("the same account logging in again changes nothing", () => {
  const s = sortByAccount([rec("a", { stepRev: 3 }), rec("b", { restored: true })], [], undefined, "user-X", new Set(["a", "b"]));
  assert.deepEqual(ids(s.records), ["a", "b"]);
  assert.equal(s.hidden, 0);
  assert.equal(s.switched, false);
});

test("a waiting send goes away with its record and comes back with it, so an offline edit is not lost", () => {
  const pending: WaitingSend[] = [{ id: "a" }, { id: "g" }];
  const away = sortByAccount([rec("a", { ownerOf: "user-X" }), rec("g")], pending, undefined, "user-Y", new Set());
  assert.deepEqual(ids(away.pending), ["g"]);
  assert.deepEqual(ids(away.others["user-X"].pending), ["a"]);
  const back = sortByAccount(away.records, away.pending, away.others, "user-X", new Set(["a"]));
  assert.deepEqual(ids(back.pending), ["a"]);
  // g was made without a login and taken on by Y when Y logged in: it is Y's now, and waits with Y's records
  assert.deepEqual(ids(back.others["user-Y"].records), ["g"]);
  assert.deepEqual(ids(back.others["user-Y"].pending), ["g"]);
});

test("after the account is deleted its records stay on the phone and the next login takes them on as new ones", () => {
  const kept = detach([rec("a", { ownerOf: "user-X", stepRev: 3 }), rec("b", { restored: true, stepRev: 2 })]);
  assert.ok(kept.every((r) => r.guest && !r.ownerOf && r.stepRev === undefined));
  const s = sortByAccount(kept, [], undefined, "user-Z", new Set());
  assert.deepEqual(ids(s.records), ["a", "b"]);            // shown, not put away as another account's
  assert.equal(s.switched, false);
  assert.ok(s.records.every((r) => r.ownerOf === "user-Z" && !r.guest));
});

test("nothing to save when the same account comes back and its records already carry its mark", () => {
  const once = sortByAccount([rec("a", { stepRev: 1 })], [], undefined, "user-X", new Set(["a"]));
  assert.equal(once.changed, true);                         // marked as X's the first time
  const again = sortByAccount(once.records, once.pending, once.others, "user-X", new Set(["a"]));
  assert.equal(again.changed, false);
});

test("sends wait until the phone has sorted its records for the logged-in account", () => {
  assert.equal(readyToSend("user-X", "user-Y"), false);   // just logged in as Y, not sorted yet: X's records are still on show
  assert.equal(readyToSend(undefined, "user-Y"), false);  // a phone from before this change
  assert.equal(readyToSend("user-Y", "user-Y"), true);
  assert.equal(readyToSend("user-Y", undefined), true);   // an older server that does not say who: as before
});

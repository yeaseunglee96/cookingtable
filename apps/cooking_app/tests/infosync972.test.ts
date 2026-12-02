// S15P31E109-972: the recipe info (재료·인분·난이도·한 줄 소개·팁) goes to the team server on its own call and comes back on a restore (lib/infosync.ts).
// Pure logic: which records still need it, what a failed call means, the loop that sends them, what a restored record gets, and what logging out counts as unsent.
import assert from "node:assert/strict";
import { test } from "node:test";
import { afterInfoRun, afterRecordSent, infoFailure, infoIsEmpty, infoNeeded, infoStamp, infoWire, INFO_MAX, restoredInfo, runInfos, unsentCount } from "../src/lib/infosync";
import type { Info, Rec } from "../src/lib/types";

const info = (p: Partial<Info> = {}): Info => ({ ingr: "", serv: "", level: "", note: "", tip: "", ...p });
const chosen = info({ ingr: "소고기 300g, 양파 1/2개", serv: "2", servConfirmed: true, level: "보통", levelConfirmed: true, note: "한 줄 소개", tip: "나만의 팁" });
const rec = (p: Partial<Rec> = {}): Rec => ({ id: "r1", dish: "bulgogi", date: "2026-11-20", duration: 60, steps: [{ label: "썰기", start: 0, end: 10 }], train: true, mark: false, mime: "video/mp4", stepRev: 2, info: chosen, ...p });
const status = (s: number) => Object.assign(new Error(`앱 서비스 오류(${s})`), { status: s });

test("the wire form keeps the five boxes and whether 인분 and 난이도 were really chosen", () => {
  assert.deepEqual(infoWire(chosen), { ingr: "소고기 300g, 양파 1/2개", serv: "2", level: "보통", note: "한 줄 소개", tip: "나만의 팁", serv_confirmed: true, level_confirmed: true });
  // a default chip is not a choice: the flags stay false and the server gives them back false
  assert.deepEqual(infoWire(info({ serv: "2", level: "쉬움" })), { ingr: "", serv: "2", level: "쉬움", note: "", tip: "", serv_confirmed: false, level_confirmed: false });
  assert.deepEqual(infoWire(undefined), { ingr: "", serv: "", level: "", note: "", tip: "", serv_confirmed: false, level_confirmed: false });
});

test("the boxes are cut to the limits the server holds them to", () => {
  const long = infoWire(info({ ingr: "가".repeat(400), note: "나".repeat(100), tip: "다".repeat(200), serv: "1".repeat(40), level: "라".repeat(40) }));
  assert.equal(long.ingr.length, INFO_MAX.ingr);
  assert.equal(long.note.length, INFO_MAX.note);
  assert.equal(long.tip.length, INFO_MAX.tip);
  assert.equal(long.serv.length, INFO_MAX.serv);
  assert.equal(long.level.length, INFO_MAX.level);
});

test("an info with nothing typed or chosen is empty, also with only spaces", () => {
  assert.equal(infoIsEmpty(undefined), true);
  assert.equal(infoIsEmpty(info()), true);
  assert.equal(infoIsEmpty(info({ ingr: "   ", tip: " " })), true);
  assert.equal(infoIsEmpty(info({ level: "보통" })), false);
});

test("only a record that is on the server and has something to say needs its info sent", () => {
  assert.equal(infoNeeded(rec()), true);
  assert.equal(infoNeeded(rec({ sample: true })), false);                 // the sample is never a record of mine
  assert.equal(infoNeeded(rec({ stepRev: undefined })), false);           // not on the server yet: its own send comes first
  assert.equal(infoNeeded(rec({ stepRev: 0 })), false);
  assert.equal(infoNeeded(rec({ info: undefined })), false);              // nothing to say
  assert.equal(infoNeeded(rec({ info: info() })), false);
});

test("the info is sent once, again when it changed, also when the person emptied it", () => {
  const sent = rec({ infoSent: infoStamp(chosen) });
  assert.equal(infoNeeded(sent), false);                                              // the server has exactly this
  assert.equal(infoNeeded({ ...sent, info: { ...chosen, serv: "3" } }), true);        // changed
  assert.equal(infoNeeded({ ...sent, info: info() }), true);                          // emptied: the server must not bring the old text back
  const cleared = rec({ info: info(), infoSent: infoStamp(info()) });
  assert.equal(infoNeeded(cleared), false);                                           // and once the empty one is there, nothing more
});

test("what the server refused for good is not asked again for the same text, but a changed text is", () => {
  const bad = rec({ infoBad: infoStamp(chosen) });
  assert.equal(infoNeeded(bad), false);
  assert.equal(infoNeeded({ ...bad, info: { ...chosen, tip: "다른 팁" } }), true);
});

test("failures: 410 gone, 404/405 a server without the call, 400/413/422 refused for good, anything else stops for now", () => {
  assert.equal(infoFailure(status(410)), "gone");
  assert.equal(infoFailure(status(404)), "unsupported");
  assert.equal(infoFailure(status(405)), "unsupported");
  assert.equal(infoFailure(status(400)), "refused");
  assert.equal(infoFailure(status(413)), "refused");
  assert.equal(infoFailure(status(422)), "refused");
  assert.equal(infoFailure(status(500)), "stop");
  assert.equal(infoFailure(status(429)), "stop");
  assert.equal(infoFailure(Object.assign(new Error("network"), { status: 0 })), "stop");
  assert.equal(infoFailure(new Error("offline")), "stop");
  assert.equal(infoFailure(undefined), "stop");
});

test("a run sends only what is needed, one record at a time, and remembers the stamp it carried", async () => {
  const a = rec({ id: "a" }), b = rec({ id: "b", info: info() }), c = rec({ id: "c", info: { ...chosen, serv: "4" } });
  const calls: string[] = [];
  const run = await runInfos([a, b, c], async (r, wire) => { calls.push(`${r.id}:${wire.serv}`); });
  assert.deepEqual(calls, ["a:2", "c:4"]);
  assert.deepEqual(run.sent, { a: infoStamp(a.info), c: infoStamp(c.info) });
  assert.equal(run.stopped, false);
  assert.equal(run.unsupported, false);
});

test("a server without the call ends the run at once (one failed request, not one per record) and marks nothing as sent", async () => {
  const calls: string[] = [];
  const run = await runInfos([rec({ id: "a" }), rec({ id: "b" })], async (r) => { calls.push(r.id); throw status(404); });
  assert.deepEqual(calls, ["a"]);
  assert.equal(run.unsupported, true);
  assert.deepEqual(run.sent, {});
  assert.deepEqual(run.refused, {});
});

test("no network ends the run, a refused text is marked, a deleted record is only noted", async () => {
  const stop = await runInfos([rec({ id: "a" }), rec({ id: "b" })], async () => { throw Object.assign(new Error("network"), { status: 0 }); });
  assert.equal(stop.stopped, true);
  assert.deepEqual(stop.sent, {});

  const calls: string[] = [];
  const mixed = await runInfos([rec({ id: "a" }), rec({ id: "b" }), rec({ id: "c" })], async (r) => {
    calls.push(r.id);
    if (r.id === "a") throw status(422);
    if (r.id === "b") throw status(410);
  });
  assert.deepEqual(calls, ["a", "b", "c"]);                       // neither a refusal nor a deletion stops the others
  assert.deepEqual(mixed.refused, { a: infoStamp(chosen) });
  assert.deepEqual(mixed.gone, ["b"]);
  assert.deepEqual(mixed.sent, { c: infoStamp(chosen) });
});

test("a run writes only the info fields on the records, and an info changed while it was on its way is sent again", async () => {
  const a = rec({ id: "a" });
  const run = await runInfos([a], async () => {});
  const after = afterInfoRun(a, run);
  assert.equal(after.infoSent, infoStamp(chosen));
  assert.deepEqual({ ...after, infoSent: undefined }, { ...a, infoSent: undefined });   // nothing else changed
  // the person changed 인분 while the call was on its way: the record now differs from the stamp that was sent
  const changed = afterInfoRun({ ...a, info: { ...chosen, serv: "3" } }, run);
  assert.equal(infoNeeded(changed), true);
  // a record the run did not touch is the same object
  const other = rec({ id: "z" });
  assert.equal(afterInfoRun(other, run), other);
  const refused = afterInfoRun(a, { sent: {}, refused: { a: infoStamp(chosen) }, gone: [], unsupported: false, stopped: false });
  assert.equal(refused.infoBad, infoStamp(chosen));
  assert.equal(infoNeeded(refused), false);
});

test("the info a server record comes with is put back as the phone keeps it, already marked as on the server", () => {
  const back = restoredInfo({ ingr: "소고기 300g", serv: "2", level: "보통", note: "한 줄", tip: "팁", serv_confirmed: true, level_confirmed: true });
  assert.deepEqual(back.info, { ingr: "소고기 300g", serv: "2", level: "보통", note: "한 줄", tip: "팁", servConfirmed: true, levelConfirmed: true });
  assert.equal(infoNeeded(rec({ ...back })), false);                              // not sent back to the server it came from
  // the flags are only there when they were true (a default chip stays a default)
  assert.deepEqual(restoredInfo({ serv: "2", level: "쉬움", serv_confirmed: false }).info, { ingr: "", serv: "2", level: "쉬움", note: "", tip: "" });
});

test("no info, an empty info, or something that is not an info gives the record none", () => {
  for (const raw of [undefined, null, {}, { ingr: "", serv: "", level: "", note: "", tip: "" }, "text", 5, [], [{ ingr: "x" }]]) assert.deepEqual(restoredInfo(raw), {});
  // text of the wrong kind is ignored, not carried over
  assert.deepEqual(restoredInfo({ ingr: 5, serv: { a: 1 }, note: "한 줄" }).info, { ingr: "", serv: "", level: "", note: "한 줄", tip: "" });
});

test("logging out counts the records in the queue and the ones whose info has not gone, each once", () => {
  const onServer = rec({ id: "ok", infoSent: infoStamp(chosen) });
  const waitingInfo = rec({ id: "info" });
  const queued = rec({ id: "queued", stepRev: undefined });             // its own send has not gone: it is in the queue
  const both = rec({ id: "both" });                                      // in the queue and with an info that has not gone
  assert.equal(unsentCount([onServer], []), 0);
  assert.equal(unsentCount([onServer, waitingInfo], []), 1);
  assert.equal(unsentCount([onServer, waitingInfo, queued, both], [{ id: "queued" }, { id: "both" }]), 3);
  assert.equal(unsentCount([], [{ id: "gone-from-the-phone" }]), 1);     // as before: the queue's own count is never lower than what it holds
});

// ---------- the server now has the call (services/app-service RecordInfoApi): a record it does not have is told apart from a server without the call ----------
const refusedWith = (status: number, code?: string) => Object.assign(new Error(`앱 서비스 오류(${status})`), { status, code });

test("a 404 with the code record_not_found is a record the server does not have; a bare 404 (Spring's \"Not Found\", nginx's page) is a server without the call", () => {
  assert.equal(infoFailure(refusedWith(404, "record_not_found")), "refused");
  assert.equal(infoFailure(refusedWith(404)), "unsupported");
  assert.equal(infoFailure(refusedWith(404, "Not Found")), "unsupported");           // the default body of a Spring server that has no handler for the path
  assert.equal(infoFailure(refusedWith(404, "no such call")), "unsupported");
  assert.equal(infoFailure(refusedWith(405)), "unsupported");
  assert.equal(infoFailure(refusedWith(410, "record_deleted")), "gone");             // the record was deleted: the same answer PUT /records gives
  assert.equal(infoFailure(refusedWith(400, "Bad Request")), "refused");             // a box over its limit, a missing box, a NUL character
  assert.equal(infoFailure(refusedWith(401)), "stop");                               // not logged in / no account: the next run asks again
  assert.equal(infoFailure(refusedWith(500)), "stop");
});

test("one record the server does not have does not end the run for the info of the others", async () => {
  const unknown = rec({ id: "unknown" }), known = rec({ id: "known" }), after = rec({ id: "after" });
  const calls: string[] = [];
  const run = await runInfos([unknown, known, after], async (r) => {
    calls.push(r.id);
    if (r.id === "unknown") throw refusedWith(404, "record_not_found");
  });
  assert.deepEqual(calls, ["unknown", "known", "after"]);                           // a bare 404 would have ended it after the first request
  assert.equal(run.unsupported, false);
  assert.equal(run.stopped, false);
  assert.deepEqual(run.refused, { unknown: infoStamp(chosen) });
  assert.deepEqual(run.sent, { known: infoStamp(chosen), after: infoStamp(chosen) });
  // it is not asked again for the same text …
  const marked = afterInfoRun(unknown, run);
  assert.equal(infoNeeded(marked), false);
  // … until the record is sent again (the server has it now): the refusal is forgotten, like the cover's
  const resent = afterRecordSent(marked);
  assert.equal(resent.infoBad, undefined);
  assert.equal(infoNeeded(resent), true);
  assert.equal(afterRecordSent(known), known);                                       // a record with no refusal is the same object
});

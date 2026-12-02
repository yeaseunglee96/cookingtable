// S15P31E109-972: before logging out (which empties the phone), the phone asks the server what it has for each record and sends the fixed steps that are not there (lib/stepcheck.ts).
// Pure logic: what the server's latest steps say about the phone's saved steps.
import assert from "node:assert/strict";
import { test } from "node:test";
import { missingSteps, queueMissing, stepsOnServer } from "../src/lib/stepcheck";
import type { Rec } from "../src/lib/types";

const AI = [
  { label: "소고기 밑간하기", start: 0, end: 20 },
  { label: "양파와 대파 볶기", start: 20, end: 45 },
  { label: "접시에 담기", start: 45, end: 60 },
];
const wire = (steps: { label: string; start: number; end: number }[], mark: { wrong?: boolean; edited?: boolean; confirmed?: boolean }[] = []) =>
  steps.map((s, i) => ({ label: s.label, start_s: s.start, end_s: s.end, ...mark[i] }));
// what the person saved: step 2 renamed, every step confirmed
const fixed = AI.map((s, i) => ({ ...s, label: i === 1 ? "양파·대파 넣기" : s.label, wrong: false, edited: i === 1, confirmed: true }));
const rec = (p: Partial<Rec> = {}): Rec => ({ id: "r1", dish: "bulgogi", date: "2026-11-20", duration: 60, steps: fixed, train: true, mark: false, mime: "video/mp4", firstSteps: AI, stepRev: 1, ...p });

test("the server's latest steps are the phone's: nothing to send", () => {
  const server = { step_revision: 2, steps: wire(fixed, fixed) };
  assert.deepEqual(stepsOnServer(rec({ stepRev: 2 }), server), { kind: "same" });
  // the server answers numbers as text or with a trailing .0: still the same times
  assert.deepEqual(stepsOnServer(rec({ stepRev: 2 }), { step_revision: 2, steps: fixed.map((s) => ({ ...s, start_s: `${s.start}.0`, end_s: `${s.end}.000` })) }), { kind: "same" });
});

test("S22: the server still has the AI's reading (revision 1) and the phone's fixed steps never went: send on top of revision 1", () => {
  const server = { step_revision: 1, steps: wire(AI) };
  assert.deepEqual(stepsOnServer(rec({ stepRev: 1 }), server), { kind: "send", base: 1 });
});

test("a phone that does not know the revision (none kept) sends on top of the AI's untouched reading, not over anyone's fixes", () => {
  const server = { step_revision: 1, steps: wire(AI) };
  assert.deepEqual(stepsOnServer(rec({ stepRev: undefined }), server), { kind: "send", base: 1 });
  assert.deepEqual(stepsOnServer(rec({ stepRev: 0 }), server), { kind: "send", base: 1 });
});

test("steps fixed on another device meanwhile (a newer revision the phone never saw) are not put over: conflict", () => {
  const other = AI.map((s, i) => ({ ...s, label: i === 2 ? "그릇에 담기" : s.label }));
  const server = { step_revision: 3, steps: wire(other) };
  assert.deepEqual(stepsOnServer(rec({ stepRev: 1 }), server), { kind: "conflict" });
  // also when the phone does not know any revision: the server's steps are not the AI's reading any more
  assert.deepEqual(stepsOnServer(rec({ stepRev: undefined }), server), { kind: "conflict" });
  // and a record with no first steps kept cannot claim the server's steps are untouched
  assert.deepEqual(stepsOnServer(rec({ stepRev: undefined, firstSteps: undefined }), { step_revision: 1, steps: wire(AI) }), { kind: "conflict" });
});

test("marks count: the same names with the person's confirmations missing on the server are sent (that is the signal the team wants)", () => {
  const confirmedSame = AI.map((s) => ({ ...s, wrong: false, edited: false, confirmed: true }));
  assert.deepEqual(stepsOnServer(rec({ steps: confirmedSame, stepRev: 1 }), { step_revision: 1, steps: wire(AI) }), { kind: "send", base: 1 });
  // the AI's reading with a mark already set on the server is not "untouched" for a phone that does not know the revision
  assert.deepEqual(stepsOnServer(rec({ steps: confirmedSame, stepRev: undefined }), { step_revision: 1, steps: wire(AI, [{ confirmed: true }, {}, {}]) }), { kind: "conflict" });
});

test("a different number of steps is a difference too (a split or a merge)", () => {
  const split = [...fixed.slice(0, 2), { label: "담기 전", start: 45, end: 50, wrong: false, edited: true, confirmed: true }, { label: "접시에 담기", start: 50, end: 60, wrong: false, edited: true, confirmed: true }];
  assert.deepEqual(stepsOnServer(rec({ steps: split, stepRev: 1 }), { step_revision: 1, steps: wire(AI) }), { kind: "send", base: 1 });
});

test("over the whole list: the sample, a record the server does not list, and one it has no steps for are left alone", () => {
  const records = [
    rec({ id: "ok", stepRev: 2 }), rec({ id: "missing", stepRev: 1 }), rec({ id: "other", stepRev: 1 }),
    rec({ id: "sample", sample: true }), rec({ id: "unlisted" }), rec({ id: "empty" }),
  ];
  const list = [
    { client_id: "ok", step_revision: 2, steps: wire(fixed, fixed) },
    { client_id: "missing", step_revision: 1, steps: wire(AI) },
    { client_id: "other", step_revision: 4, steps: wire(AI.map((s) => ({ ...s, label: "다른 기기에서 고침" }))) },
    { client_id: "sample", step_revision: 1, steps: wire(AI) },
    { client_id: "empty", step_revision: 0, steps: [] },
  ];
  assert.deepEqual(missingSteps(records, list), { send: [{ id: "missing", base: 1 }], conflict: ["other"] });
});

// ---------- queueing what is missing (state.sendMissingSteps, at app start and before logging out) ----------
test("the missing steps are queued once each, on top of the revision the server has now; the other records are the same objects", () => {
  const a = rec({ id: "a", stepRev: 1 }), b = rec({ id: "b", stepRev: 3 }), c = rec({ id: "c", stepRev: 2 });
  const data = { records: [a, b, c], pending: [{ id: "c", tries: 4, lastError: "offline" }], points: 7 };
  const out = queueMissing(data, [{ id: "a", base: 2 }, { id: "c", base: 2 }]);
  assert.deepEqual(out.records.map((r) => [r.id, r.stepRev]), [["a", 2], ["b", 3], ["c", 2]]);
  assert.equal(out.records[1], b);                                                  // not asked about: untouched
  assert.deepEqual(out.pending, [{ id: "c", tries: 4, lastError: "offline" }, { id: "a", tries: 0 }]);   // "c" was waiting already: its count of tries stays, no second entry
  assert.equal(out.points, 7);                                                      // everything else of the phone's data is carried over
  assert.equal(data.records[0].stepRev, 1);                                         // the input is not changed
  assert.deepEqual(data.pending.length, 1);
});

test("nothing to send leaves the phone's data as it is (the same object, so nothing is saved)", () => {
  const data = { records: [rec()], pending: [] };
  assert.equal(queueMissing(data, []), data);
});

test("asking twice queues once: the second answer finds the record already waiting", () => {
  const data = { records: [rec({ id: "a", stepRev: 1 })], pending: [] };
  const once = queueMissing(data, [{ id: "a", base: 1 }]);
  const twice = queueMissing(once, [{ id: "a", base: 1 }]);
  assert.deepEqual(twice.pending, [{ id: "a", tries: 0 }]);
});

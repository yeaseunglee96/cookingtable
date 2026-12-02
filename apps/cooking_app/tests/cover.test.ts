// S15P31E109-692: the record's cover picture on the team server. Sent once after the record, again when the person changes it, never blocking,
// and a phone that restores the record downloads it instead of showing an empty square.
import assert from "node:assert/strict";
import { test } from "node:test";
import { afterRun, COVER, coverFailure, coverFits, coverNeeded, runCovers, wantsServerCover } from "../src/lib/cover";
import { coverThumb } from "../src/lib/domain";
import type { Rec, Step } from "../src/lib/types";

const step = (i: number, thumb?: string): Step => ({ label: `단계 ${i + 1}`, start: i * 10, end: i * 10 + 10, thumb });
const rec = (id: string, thumb: string | undefined, more: Partial<Rec> = {}): Rec => ({ id, dish: "김치볶음밥", date: "2026-11-12", duration: 20, steps: [step(0), step(1, thumb)], train: false, mark: true, mime: "video/mp4", stepRev: 1, ...more });
const err = (status?: number) => Object.assign(new Error(status ? `앱 서비스 오류(${status})` : "network"), status ? { status } : {});
const jpeg = (n: number) => { const b = new Uint8Array(n); b[0] = 0xff; b[1] = 0xd8; b[2] = 0xff; return b; };

test("the server takes a JPEG of up to 300 KB: the limit and the first bytes are checked before sending", () => {
  assert.equal(COVER.maxBytes, 307_200);
  assert.equal(coverFits(jpeg(5000)), true);
  assert.equal(coverFits(jpeg(307_200)), true, "exactly at the limit");
  assert.equal(coverFits(jpeg(307_201)), false, "one byte over");
  assert.equal(coverFits(new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0, 0])), false, "a PNG");
  assert.equal(coverFits(new Uint8Array(0)), false);
  assert.equal(coverFits(new Uint8Array([0xff, 0xd8, 0xff])), false, "too short to be a picture");
});

test("a cover is needed once the record is on the server and it has a picture the server does not have", () => {
  assert.equal(coverNeeded(rec("a", "file:///t/a.jpg")), true);
  assert.equal(coverNeeded(rec("a", "file:///t/a.jpg", { stepRev: undefined })), false, "the record is not on the server yet: its own send comes first");
  assert.equal(coverNeeded(rec("a", "file:///t/a.jpg", { stepRev: 0 })), false);
  assert.equal(coverNeeded(rec("a", undefined)), false, "no picture");
  assert.equal(coverNeeded(rec("a", "file:///t/a.jpg", { sample: true })), false, "the sample is never sent");
  assert.equal(coverNeeded(rec("a", "file:///t/a.jpg", { coverSent: "file:///t/a.jpg" })), false, "sent once is enough");
  assert.equal(coverNeeded(rec("a", "file:///t/a.jpg", { coverBad: "file:///t/a.jpg" })), false, "refused for good");
});

test("a cover the person changed is sent again, and so is one that was refused before it changed", () => {
  const sent = rec("a", "file:///t/a.jpg", { coverSent: "file:///t/a.jpg" });
  assert.equal(coverNeeded({ ...sent, coverPhoto: "file:///covers/new.jpg" }), true, "an album photo now wins over the step photo");
  assert.equal(coverNeeded({ ...sent, cover: 0, steps: [step(0, "file:///t/first.jpg"), step(1, "file:///t/a.jpg")] }), true, "another step photo chosen");
  assert.equal(coverNeeded({ ...sent, coverBad: "file:///t/a.jpg", coverPhoto: "file:///covers/new.jpg" }), true);
});

test("what a failed send means: gone, refused for good, or try again later", () => {
  assert.equal(coverFailure(err(410)), "gone");
  for (const s of [400, 404, 409, 413, 415, 422]) assert.equal(coverFailure(err(s)), "refused", String(s));
  for (const s of [401, 403, 500, 502, 503, undefined]) assert.equal(coverFailure(err(s)), "stop", String(s));
  assert.equal(coverFailure(undefined), "stop");
});

test("covers are sent once each, and what was sent is remembered", async () => {
  const sentTo: string[] = [];
  const todo = [rec("a", "file:///t/a.jpg"), rec("b", "file:///t/b.jpg"), rec("c", undefined), rec("d", "file:///t/d.jpg", { stepRev: undefined })];
  const run = await runCovers(todo, async (r) => { sentTo.push(r.id); return "sent"; });
  assert.deepEqual(sentTo, ["a", "b"], "c has no picture and d is not on the server yet");
  assert.deepEqual(run.sent, { a: "file:///t/a.jpg", b: "file:///t/b.jpg" });
  // the next run, with the records as they are now: nothing is sent again
  const now = todo.map((r) => afterRun(r, run));
  const again: string[] = [];
  await runCovers(now, async (r) => { again.push(r.id); return "sent"; });
  assert.deepEqual(again, []);
});

test("offline: one failed request ends the run, nothing is lost, and the same covers go at the next run", async () => {
  const todo = [rec("a", "file:///t/a.jpg"), rec("b", "file:///t/b.jpg"), rec("c", "file:///t/c.jpg")];
  let asked = 0;
  const run = await runCovers(todo, async () => { asked++; throw err(); });
  assert.equal(asked, 1, "not one request per record");
  assert.equal(run.stopped, true);
  assert.deepEqual(run.sent, {});
  const now = todo.map((r) => afterRun(r, run));
  assert.deepEqual(now, todo, "the records are not changed");
  assert.ok(now.every((r) => coverNeeded(r)), "so the next run sends them");
  const next: string[] = [];
  await runCovers(now, async (r) => { next.push(r.id); return "sent"; });
  assert.deepEqual(next, ["a", "b", "c"]);
});

test("a picture the server refuses is not sent again, and the others still go", async () => {
  const todo = [rec("a", "file:///t/a.jpg"), rec("b", "file:///t/b.jpg")];
  const run = await runCovers(todo, async (r) => { if (r.id === "a") throw err(413); return "sent"; });
  assert.deepEqual(run.refused, { a: "file:///t/a.jpg" });
  assert.deepEqual(run.sent, { b: "file:///t/b.jpg" });
  assert.equal(run.stopped, false);
  const now = todo.map((r) => afterRun(r, run));
  assert.equal(coverNeeded(now[0]), false);
  assert.equal(now[0].coverBad, "file:///t/a.jpg");
  assert.equal(now[1].coverSent, "file:///t/b.jpg");
  // another picture for the same record is tried again
  assert.equal(coverNeeded({ ...now[0], coverPhoto: "file:///covers/other.jpg" }), true);
});

test("a record deleted on another phone is told by 410 and is not asked again", async () => {
  const run = await runCovers([rec("a", "file:///t/a.jpg")], async () => { throw err(410); });
  assert.deepEqual(run.gone, ["a"]);
  assert.deepEqual(run.refused, { a: "file:///t/a.jpg" }, "not asked again in this session either");
});

test("a picture that cannot be made into a JPEG on this phone is skipped, and the next record goes on", async () => {
  const run = await runCovers([rec("a", "file:///t/a.jpg"), rec("b", "file:///t/b.jpg")], async (r) => (r.id === "a" ? "skip" : "sent"));
  assert.deepEqual(run.skipped, ["a"]);
  assert.deepEqual(run.sent, { b: "file:///t/b.jpg" });
  assert.equal(coverNeeded(afterRun(rec("a", "file:///t/a.jpg"), run)), true, "tried again next time");
});

test("afterRun changes only the cover fields of a record that was sent or refused", () => {
  const r = rec("a", "file:///t/a.jpg");
  assert.equal(afterRun(r, { sent: {}, refused: {}, gone: [], skipped: [], stopped: false }), r);
  assert.deepEqual({ ...afterRun(r, { sent: { a: "x" }, refused: {}, gone: [], skipped: [], stopped: false }) }, { ...r, coverSent: "x" });
});

test("a restored record asks the server for the cover only when there is one and the phone has nothing to show", () => {
  const alive = (u: string) => u.startsWith("file:///here/");
  assert.equal(wantsServerCover(true, undefined, alive), true, "a restored record: no picture at all");
  assert.equal(wantsServerCover(true, "file:///gone/a.jpg", alive), true, "a picture whose file is gone");
  assert.equal(wantsServerCover(true, "file:///here/a.jpg", alive), false, "it has its own");
  assert.equal(wantsServerCover(false, undefined, alive), false, "the server has none: no request for it");
  assert.equal(wantsServerCover(undefined, undefined, alive), false, "a server that does not say (not updated yet)");
});

test("the cover that came from the server is the record's cover and is not sent back", () => {
  const restored = rec("a", undefined, { restored: true, steps: [step(0), step(1)] });
  assert.equal(coverThumb(restored), undefined, "before: a restored record has nothing to show");
  const got = { ...restored, coverPhoto: "file:///data/thumbs/a/cover.jpg", coverSent: "file:///data/thumbs/a/cover.jpg" };
  assert.equal(coverThumb(got), "file:///data/thumbs/a/cover.jpg", "the home screen, 기록장 and the card show it");
  assert.equal(coverNeeded(got), false);
});

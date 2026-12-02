// S15P31E109-696: a record with no photos (brought back from the server on another phone, or its pictures were lost) gets them made again
// from the original video the person picks in the gallery. The video must be this record's (length within 2 s), only the steps that have no
// photo get one, the photos are kept in the record's own folder, and the cover goes to the server like any cover. The video itself is only
// read: it is not copied into the record, and the consent and the video upload do not change.
import assert from "node:assert/strict";
import { test } from "node:test";
import { afterRun, coverNeeded, runCovers } from "../src/lib/cover";
import { coverThumb, keyTime } from "../src/lib/domain";
import { canRepick, checkLength, LENGTH_SLACK_S, photoless, repickFrom, repickPatch, WRONG_VIDEO, withRepicked, type RepickIO } from "../src/lib/repick";
import type { Rec, Step } from "../src/lib/types";

const KEPT = ["file:///data/files/thumbs", "file:///data/files/covers/"];   // with and without the trailing slash, as the phone reports them
const cache = (n: string) => `file:///data/cache/VideoThumbnails/${n}.jpg`;
const mine = (id: string, slot: number | string) => `file:///data/files/thumbs/${id}/${slot}.jpg`;
const VIDEO = "file:///data/cache/ImagePicker/picked.mp4";   // what the gallery picker gave: only ever read
const step = (i: number, thumb?: string, more: Partial<Step> = {}): Step => ({ label: `단계 ${i + 1}`, start: i * 10, end: i * 10 + 10, thumb, ...more });
// a record brought back from the server: the recipe only (no photo, no video here), on the server at step revision 3, 10 s per step
const restored = (n = 3, more: Partial<Rec> = {}): Rec => ({
  id: "r1", dish: "김치볶음밥", date: "2026-11-01", duration: n * 10, steps: Array.from({ length: n }, (_, i) => step(i)),
  train: true, mark: true, mime: "video/mp4", restored: true, stepRev: 3, ...more,
});
// the way store.photoAlive reads an address: nothing = no photo; a phone file has to be there; any other address (the web's data:) is taken as there
const aliveIn = (files: string[]) => (u: string | undefined) => !!u && (!u.startsWith("file:") || files.includes(u));

// a phone: the files it has, the length the picked video reports, and what the picked video gives for the steps that need a photo
function phone(files: string[], o: { length?: number; shots?: string[]; keepFails?: boolean } = {}) {
  const have = new Set(files);
  const log = { lengthOf: [] as string[], shotsFrom: [] as string[], asked: [] as Step[][], copies: [] as string[][] };
  const io: RepickIO = {
    exists: (u) => have.has(u),
    kept: KEPT,
    keep: async (id, slot, from) => {
      if (o.keepFails || !have.has(from)) return null;
      const to = mine(id, slot);
      have.add(to);
      log.copies.push([from, to]);
      return to;
    },
    length: async (v) => { log.lengthOf.push(v); return o.length ?? 30; },
    shots: async (video, steps) => {
      log.shotsFrom.push(video);
      log.asked.push(steps);
      return steps.map((_, k) => { const u = o.shots?.[k] ?? cache(`new${k}`); if (u.startsWith("file:")) have.add(u); return u; });
    },
  };
  return { io, have, log };
}

// ---------- is it this record's video? ----------

test("a video is this record's when its length is within 2 seconds of the record's, either way", () => {
  assert.equal(LENGTH_SLACK_S, 2);
  assert.equal(checkLength(30, 30), "same");
  assert.equal(checkLength(30, 31.9), "same");
  assert.equal(checkLength(30, 28.1), "same");
  assert.equal(checkLength(30, 32), "same", "exactly 2 s longer still counts");
  assert.equal(checkLength(30, 28), "same", "exactly 2 s shorter still counts");
  // floating point: 32.2 - 30.2 is 2.0000000000000036 and 64.4 - 62.4 is 2.000000000000007, though both are exactly 2 s apart
  assert.equal(checkLength(30.2, 32.2), "same");
  assert.equal(checkLength(32.2, 30.2), "same");
  assert.equal(checkLength(62.4, 64.4), "same");
  assert.equal(checkLength(30, 32.01), "different");
  assert.equal(checkLength(30, 27.99), "different");
  assert.equal(checkLength(30, 90), "different");
  assert.equal(checkLength(180, 5), "different");
});

test("a length that cannot be read says nothing: unknown, so nothing is made", () => {
  for (const bad of [0, -1, NaN, Infinity]) {
    assert.equal(checkLength(30, bad), "unknown", `picked ${bad}`);
    assert.equal(checkLength(bad, 30), "unknown", `recorded ${bad}`);
  }
});

test("the words for a video of another length are the ones the card shows", () => {
  assert.equal(WRONG_VIDEO, "이 기록의 영상이 아닌 것 같아요 (길이가 달라요)");
});

// ---------- who is offered the button ----------

test("the card offers the button to a saved record that has a step with no photo, and to no other", () => {
  assert.equal(canRepick(restored(), aliveIn([])), true, "a restored record has no photo at all");
  const all = { ...restored(), steps: [step(0, mine("r1", 0)), step(1, mine("r1", 1)), step(2, mine("r1", 2))] };
  assert.equal(canRepick(all, aliveIn([mine("r1", 0), mine("r1", 1), mine("r1", 2)])), false, "every step has its photo");
  assert.equal(canRepick(all, aliveIn([mine("r1", 0), mine("r1", 2)])), true, "one photo's file is gone");
  assert.deepEqual(photoless(all.steps, aliveIn([mine("r1", 0), mine("r1", 2)])), [1]);
  assert.deepEqual(photoless([step(0, "data:image/jpeg;base64,AAAA"), step(1)], aliveIn([])), [1], "a web photo is there; the step without one is not");
  assert.equal(canRepick({ ...restored(), sample: true }, aliveIn([])), false, "the sample is never saved");
  assert.equal(canRepick({ ...restored(), steps: [] }, aliveIn([])), false, "no steps, no photos to make");
});

// ---------- making the photos ----------

// before: nothing on the record to show, so the card has no picture and the server never gets a cover for it
test("before: a restored record has no picture, and nothing is there for the cover sync to send", () => {
  const r = restored();
  assert.equal(coverThumb(r), undefined);
  assert.equal(coverNeeded(r), false);
});

test("a restored record's steps get a photo from the picked video, kept in the record's own folder", async () => {
  const { io, log } = phone([], { length: 30.8 });
  const r = restored(3, { steps: [step(0), step(1, undefined, { key: 14.2 }), step(2)] });
  const out = await repickFrom(r, VIDEO, io);
  assert.equal(out.kind, "made");
  if (out.kind !== "made") return;
  assert.equal(out.made, 3);
  assert.deepEqual(out.photos.steps.map((x) => x.thumb), [mine("r1", 0), mine("r1", 1), mine("r1", 2)]);
  assert.deepEqual(log.lengthOf, [VIDEO]);
  assert.deepEqual(log.shotsFrom, [VIDEO], "the photos come from the picked video");
  assert.deepEqual(log.copies, [[cache("new0"), mine("r1", 0)], [cache("new1"), mine("r1", 1)], [cache("new2"), mine("r1", 2)]]);
  // each photo is taken at its step's key second, or 60 % into the step (media.stepShots is given the steps and domain.keyTime)
  assert.deepEqual(log.asked[0].map(keyTime), r.steps.map(keyTime));
  assert.equal(log.asked[0][1].key, 14.2, "the key second of the step reaches the photo-taking");
  // only photos were written: not one copy was made of the video
  assert.ok(log.copies.every(([from, to]) => from !== VIDEO && /\/thumbs\/r1\/\d\.jpg$/.test(to)));
});

test("a video of another length stops before any picture is taken", async () => {
  const { io, log } = phone([], { length: 95 });
  const out = await repickFrom(restored(), VIDEO, io);
  assert.deepEqual(out, { kind: "different", recorded: 30, picked: 95 });
  assert.deepEqual(log.shotsFrom, [], "no frame was taken from it");
  assert.deepEqual(log.copies, [], "nothing was written");
});

test("the 2 second line is the same inside the flow", async () => {
  assert.equal((await repickFrom(restored(), VIDEO, phone([], { length: 32 }).io)).kind, "made");
  assert.equal((await repickFrom(restored(), VIDEO, phone([], { length: 28 }).io)).kind, "made");
  assert.equal((await repickFrom(restored(), VIDEO, phone([], { length: 32.01 }).io)).kind, "different");
  assert.equal((await repickFrom(restored(), VIDEO, phone([], { length: 27.99 }).io)).kind, "different");
});

test("a video whose length cannot be read is not used", async () => {
  for (const length of [0, NaN]) {
    const { io, log } = phone([], { length });
    assert.deepEqual(await repickFrom(restored(), VIDEO, io), { kind: "unreadable" });
    assert.deepEqual(log.shotsFrom, []);
  }
  const { io, log } = phone([]);
  const throwing: RepickIO = { ...io, length: async () => { throw new Error("cannot open"); } };
  assert.deepEqual(await repickFrom(restored(), VIDEO, throwing), { kind: "unreadable" });
  assert.deepEqual(log.shotsFrom, []);
});

test("only the steps that have no photo are made: a photo that is there stays as it is", async () => {
  const kept0 = mine("r1", 0);
  const r = restored(3, { steps: [step(0, kept0), step(1, cache("gone")), step(2)] });
  const { io, log } = phone([kept0]);   // step 0's photo is in its folder, step 1's cache file is gone, step 2 never had one
  const out = await repickFrom(r, VIDEO, io);
  assert.deepEqual(log.asked[0].map((x) => x.start), [10, 20], "asked for steps 2 and 3 only");
  assert.equal(out.kind, "made");
  if (out.kind !== "made") return;
  assert.equal(out.made, 2);
  assert.deepEqual(out.photos.steps.map((x) => x.thumb), [kept0, mine("r1", 1), mine("r1", 2)]);
});

test("a step the video gave no picture for stays without one, and only the made ones are counted", async () => {
  const out = await repickFrom(restored(), VIDEO, phone([], { shots: [cache("a"), "", cache("c")] }).io);
  assert.equal(out.kind, "made");
  if (out.kind !== "made") return;
  assert.equal(out.made, 2);
  assert.deepEqual(out.photos.steps.map((x) => x.thumb), [mine("r1", 0), undefined, mine("r1", 2)]);
});

test("no picture could be made: nothing is changed and nothing is written", async () => {
  const { io, log } = phone([], { shots: ["", "", ""] });
  assert.deepEqual(await repickFrom(restored(), VIDEO, io), { kind: "none" });
  assert.deepEqual(log.copies, []);
  const broken: RepickIO = { ...io, shots: async () => { throw new Error("no decoder"); } };
  assert.deepEqual(await repickFrom(restored(), VIDEO, broken), { kind: "none" });
});

test("nothing to make: the sample, and a record whose steps all have a photo", async () => {
  const { io, log } = phone([mine("r1", 0), mine("r1", 1)], { length: 20 });
  const full = restored(2, { steps: [step(0, mine("r1", 0)), step(1, mine("r1", 1))] });
  assert.deepEqual(await repickFrom(full, VIDEO, io), { kind: "none" });
  assert.deepEqual(await repickFrom({ ...restored(), sample: true }, VIDEO, io), { kind: "none" });
  assert.deepEqual(log.shotsFrom, []);
});

test("a copy that fails leaves the cache address: the photo still shows, and the next start copies it", async () => {
  const out = await repickFrom(restored(), VIDEO, phone([], { keepFails: true }).io);
  assert.equal(out.kind, "made");
  if (out.kind !== "made") return;
  assert.equal(out.made, 3);
  assert.deepEqual(out.photos.steps.map((x) => x.thumb), [cache("new0"), cache("new1"), cache("new2")]);
});

test("on the web the photos are data addresses inside the record: nothing is copied", async () => {
  const web = ["data:image/jpeg;base64,AAAA", "data:image/jpeg;base64,BBBB", "data:image/jpeg;base64,CCCC"];
  const { io, log } = phone([], { shots: web });
  const out = await repickFrom(restored(), "blob:http://app/1", io);
  assert.equal(out.kind, "made");
  if (out.kind !== "made") return;
  assert.deepEqual(out.photos.steps.map((x) => x.thumb), web);
  assert.deepEqual(log.copies, []);
});

// ---------- the record after it ----------

test("the record gets a cover that has not been sent, and the cover sync sends it once", async () => {
  const base = restored();
  const out = await repickFrom(base, VIDEO, phone([]).io);
  assert.equal(out.kind, "made");
  if (out.kind !== "made") return;
  const after = withRepicked([base], "r1", base, out.photos)[0];
  assert.deepEqual(after.steps.map((x) => x.thumb), [mine("r1", 0), mine("r1", 1), mine("r1", 2)]);
  assert.equal(coverThumb(after), mine("r1", 2), "the last step's photo, as for any record whose cover was not chosen (S15P31E109-950; -938 had the first)");
  assert.equal(coverNeeded(after), true);
  const sent: string[] = [];
  const run = await runCovers([after], async (_r, picture) => { sent.push(picture); return "sent"; });
  assert.deepEqual(sent, [mine("r1", 2)]);
  const done = afterRun(after, run);
  assert.equal(done.coverSent, mine("r1", 2));
  assert.equal(coverNeeded(done), false, "and not again");
});

test("a cover that goes back to an address the server was told about or refused is a new picture: it is sent", async () => {
  // keepAll had taken the lost photo off the record; its address is the one sent (and refused) before
  const addr = mine("r1", 1);   // -950: the default cover is the last step's photo
  const base = restored(2, { coverSent: addr, coverBad: addr });
  assert.equal(coverNeeded(base), false);
  const out = await repickFrom(base, VIDEO, phone([], { length: 20 }).io);
  assert.equal(out.kind, "made");
  if (out.kind !== "made") return;
  const after = withRepicked([base], "r1", base, out.photos)[0];
  assert.equal(coverThumb(after), addr);
  assert.equal(after.coverSent, undefined);
  assert.equal(after.coverBad, undefined);
  assert.equal(coverNeeded(after), true);
});

test("the step the person chose as the cover becomes the cover once it has its photo", async () => {
  const base = restored(3, { cover: 0 });
  const out = await repickFrom(base, VIDEO, phone([]).io);
  assert.equal(out.kind, "made");
  if (out.kind !== "made") return;
  assert.equal(coverThumb(withRepicked([base], "r1", base, out.photos)[0]), mine("r1", 0));
});

test("a cover the record already has stays its cover and is not sent again (an album photo, or the server's picture)", async () => {
  const album = "file:///data/files/covers/r1-1.jpg";
  const base = restored(3, { coverPhoto: album, coverSent: album });
  const out = await repickFrom(base, VIDEO, phone([album]).io);
  assert.equal(out.kind, "made");
  if (out.kind !== "made") return;
  const after = withRepicked([base], "r1", base, out.photos)[0];
  assert.deepEqual(after.steps.map((x) => x.thumb), [mine("r1", 0), mine("r1", 1), mine("r1", 2)], "the steps still get their photos");
  assert.equal(coverThumb(after), album);
  assert.equal(after.coverSent, album, "untouched");
  assert.equal(coverNeeded(after), false);
});

test("a cover photo whose file is gone is taken off, so the new step photo is the cover and is sent", async () => {
  const base = restored(3, { coverPhoto: "file:///data/files/covers/gone.jpg", coverSent: "file:///data/files/covers/gone.jpg" });
  const out = await repickFrom(base, VIDEO, phone([]).io);
  assert.equal(out.kind, "made");
  if (out.kind !== "made") return;
  const after = withRepicked([base], "r1", base, out.photos)[0];
  assert.equal(after.coverPhoto, undefined);
  assert.equal(coverThumb(after), mine("r1", 2));
  assert.equal(coverNeeded(after), true);
});

test("only the photos are written: not the video, the consent, what was sent, or the record's other fields", async () => {
  const base = restored(3, { train: true, mark: false, bytes: 123456, info: { ingr: "밥", serv: "2", level: "쉬움", note: "", tip: "" }, upload: { request_id: "q", state: "done", sent: "2026-11-01" }, delivery: { upload_id: "u1", at: "2026-11-01T00:00:00Z", done: true } });
  const out = await repickFrom(base, VIDEO, phone([]).io);
  assert.equal(out.kind, "made");
  if (out.kind !== "made") return;
  const patch = repickPatch(base, base, out.photos)!;
  assert.ok(Object.keys(patch).every((k) => ["steps", "coverPhoto", "coverSent", "coverBad"].includes(k)), Object.keys(patch).join());
  const after = withRepicked([base], "r1", base, out.photos)[0];
  const { steps: _s1, coverSent: _a1, coverBad: _b1, ...rest } = after;
  const { steps: _s0, coverSent: _a0, coverBad: _b0, ...rest0 } = base;
  assert.deepEqual(rest, rest0);
  assert.equal(after.restored, true, "still a record that came back from the server: its video is not here");
});

// the work takes a while (a video is read, files are copied); the record can change meanwhile
test("the record is written as it is NOW: a step that changed meanwhile is left alone, and moved steps get nothing", async () => {
  const base = restored();
  const out = await repickFrom(base, VIDEO, phone([]).io);
  assert.equal(out.kind, "made");
  if (out.kind !== "made") return;
  // step 2 got a photo another way while the photos were made
  const cur = { ...base, steps: [base.steps[0], { ...base.steps[1], thumb: mine("r1", "other") }, base.steps[2]] };
  assert.deepEqual(repickPatch(cur, base, out.photos)!.steps!.map((x) => x.thumb), [mine("r1", 0), mine("r1", "other"), mine("r1", 2)]);
  // the steps are no longer the same stretches: nothing is put on them
  const moved = { ...base, steps: [{ ...base.steps[0], end: 12 }, ...base.steps.slice(1)] };
  assert.equal(repickPatch(moved, base, out.photos), null);
  // run again on a record that has the photos already: nothing to write
  const done = withRepicked([base], "r1", base, out.photos)[0];
  assert.equal(repickPatch(done, base, out.photos), null);
});

test("only the one record changes; the others are the same objects", async () => {
  const a = restored(3, { id: "a" }), b = restored(3, { id: "b" });
  const out = await repickFrom(a, VIDEO, phone([]).io);
  assert.equal(out.kind, "made");
  if (out.kind !== "made") return;
  const next = withRepicked([a, b], "a", a, out.photos);
  assert.notEqual(next[0], a);
  assert.deepEqual(next[0].steps.map((x) => x.thumb), [mine("a", 0), mine("a", 1), mine("a", 2)]);
  assert.equal(next[1], b);
});

// S15P31E109-692: a saved record's pictures stay on the phone. The cache folder may be emptied by Android; a record must not be left
// pointing at files that are gone (an empty square on the home screen and in 기록장).
import assert from "node:assert/strict";
import { test } from "node:test";
import { coverThumb } from "../src/lib/domain";
import { deadSteps, dropDead, forEachSliced, isKept, KEEP_DELAY_MS, keepRecord, mergePhotos, needsKeeping, SCAN_SLICE, scan, type KeepIO } from "../src/lib/thumbkeep";
import type { Rec, Step } from "../src/lib/types";

const KEPT = ["file:///data/files/thumbs", "file:///data/files/covers/"];   // with and without the trailing slash, as the phone reports them
const cache = (n: string) => `file:///data/cache/VideoThumbnails/${n}.jpg`;
const mine = (id: string, slot: number | string) => `file:///data/files/thumbs/${id}/${slot}.jpg`;
const step = (i: number, thumb?: string): Step => ({ label: `단계 ${i + 1}`, start: i * 10, end: i * 10 + 10, thumb });
const rec = (steps: Step[], more: Partial<Rec> = {}): Rec => ({ id: "r1", dish: "김치볶음밥", date: "2026-11-12", duration: steps.length * 10, steps, train: false, mark: true, mime: "video/mp4", ...more });

// a phone: the files it has, whether the video is still there, and what the video gives for the steps that need a photo again
function phone(files: string[], o: { video?: string | null; shots?: (string | "")[]; keepFails?: boolean } = {}) {
  const have = new Set(files);
  const log = { copies: [] as string[][], redo: [] as number[] };
  const io: KeepIO = {
    exists: (u) => have.has(u),
    kept: KEPT,
    keep: async (id, slot, from) => {
      if (o.keepFails || !have.has(from)) return null;
      const to = mine(id, slot);
      have.add(to);
      log.copies.push([from, to]);
      return to;
    },
    video: async () => o.video ?? null,
    shots: async (_video, steps) => steps.map((s, k) => { log.redo.push(s.start); const u = o.shots?.[k] ?? ""; if (u) have.add(u); return u; }),
  };
  return { io, have, log };
}

test("a folder is told from its look-alike: only files inside it stay", () => {
  assert.equal(isKept(mine("r1", 0), KEPT), true);
  assert.equal(isKept("file:///data/files/covers/r1-1700000000.jpg", KEPT), true);
  assert.equal(isKept(cache("a"), KEPT), false);
  assert.equal(isKept("file:///data/files/thumbs-old/r1/0.jpg", KEPT), false, "thumbs-old is not thumbs");
  assert.equal(isKept("file:///data/files/thumbs", KEPT), false, "the folder itself is not a picture in it");
});

test("only a phone file can be gone: data and web addresses are left alone", () => {
  const r = rec([step(0, "data:image/jpeg;base64,AAAA"), step(1, "blob:http://x/1"), step(2), step(3, cache("a"))]);
  assert.deepEqual(deadSteps(r.steps, () => false), [3]);
  assert.deepEqual(scan(r, { exists: () => false, kept: KEPT }), { copy: [], dead: [3], coverCopy: false, coverDead: false });
});

test("scan tells what to copy, what is gone and what already stays", () => {
  const r = rec([step(0, cache("a")), step(1, cache("b")), step(2, mine("r1", 2)), step(3), step(4, mine("r1", 4))], { coverPhoto: "file:///data/files/covers/r1-1.jpg" });
  const have = new Set([cache("a"), mine("r1", 2), "file:///data/files/covers/r1-1.jpg"]);   // b and the kept #4 are missing
  const s = scan(r, { exists: (u) => have.has(u), kept: KEPT });
  assert.deepEqual(s, { copy: [0], dead: [1, 4], coverCopy: false, coverDead: false });
  assert.equal(needsKeeping(s), true);
  assert.equal(needsKeeping(scan(rec([step(0, mine("r1", 0))]), { exists: () => true, kept: KEPT })), false);
});

// before: a record kept the address of a cache file; once Android emptied the cache that address showed an empty square
test("before: the cover of a record is the address of a file that is gone, and nothing noticed", () => {
  const r = rec([step(0, cache("a")), step(1, cache("b"))]);
  const have = new Set<string>();   // the cache was emptied
  assert.equal(coverThumb(r), cache("b"), "the home screen drew this address: an empty square");
  assert.deepEqual(deadSteps(r.steps, (u) => have.has(u)), [0, 1]);
});

test("a photo in the cache is copied into the record's own folder and the record points at the copy", async () => {
  const { io, log } = phone([cache("a"), cache("b")]);
  const r = rec([step(0, cache("a")), step(1, cache("b"))]);
  const out = await keepRecord(r, io);
  assert.deepEqual(out?.steps.map((x) => x.thumb), [mine("r1", 0), mine("r1", 1)]);
  assert.deepEqual(log.copies, [[cache("a"), mine("r1", 0)], [cache("b"), mine("r1", 1)]]);
  assert.equal(coverThumb({ ...r, steps: out!.steps }), mine("r1", 1), "the cover is the last step's copy (S15P31E109-950)");
});

test("keeping is done once: the next run has nothing to do (cheap at every start)", async () => {
  const { io, have } = phone([cache("a")]);
  const first = await keepRecord(rec([step(0, cache("a"))]), io);
  assert.ok(first);
  const again = await keepRecord(rec(first!.steps, { coverPhoto: first!.coverPhoto }), io);
  assert.equal(again, null);
  assert.ok(have.has(mine("r1", 0)));
});

test("a photo the cache already lost is made again from the record's video, and then kept", async () => {
  const fresh = cache("new");
  const { io, log } = phone([cache("b")], { video: "file:///data/files/videos/r1.mp4", shots: [fresh] });
  const r = rec([step(0, cache("a")), step(1, cache("b"))]);   // a is gone, b is still there
  const out = await keepRecord(r, io);
  assert.deepEqual(log.redo, [0], "only the step that lost its photo is made again");
  assert.deepEqual(out?.steps.map((x) => x.thumb), [mine("r1", 0), mine("r1", 1)], "the new photo and the old one are both in the folder that stays");
});

test("a photo that is gone with no video to make it from is taken off, so the placeholder shows", async () => {
  const { io } = phone([cache("b")], { video: null });
  const r = rec([step(0, cache("a")), step(1, cache("b"))]);
  const out = await keepRecord(r, io);
  assert.deepEqual(out?.steps.map((x) => x.thumb), [undefined, mine("r1", 1)]);
  assert.equal(coverThumb({ ...r, steps: out!.steps }), mine("r1", 1));
  // every photo gone, no video: the record has no cover at all (the placeholder), not the address of a missing file
  const none = await keepRecord(rec([step(0, cache("a")), step(1, cache("b"))]), phone([], { video: null }).io);
  assert.equal(coverThumb({ ...rec([]), steps: none!.steps }), undefined);
});

test("a photo that cannot be made again is taken off, and a step that never had one is not tried at every start", async () => {
  const { io, log } = phone([], { video: "file:///v.mp4", shots: [""] });   // the video gives nothing for the lost one
  const r = rec([step(0), step(1, cache("a"))]);                            // step 0 never had a photo, step 1 lost it
  const out = await keepRecord(r, io);
  assert.deepEqual(log.redo, [10], "only the step that lost its photo (10-20 s) was asked for");
  assert.deepEqual(out?.steps.map((x) => x.thumb), [undefined, undefined]);
  // and once taken off, nothing is dead any more: the next start does not read the video again
  assert.equal(await keepRecord(rec(out!.steps), io), null);
});

test("a copy that fails leaves the old address, and the next run tries again", async () => {
  const bad = phone([cache("a")], { keepFails: true });
  const r = rec([step(0, cache("a"))]);
  const out = await keepRecord(r, bad.io);
  assert.deepEqual(out?.steps.map((x) => x.thumb), [cache("a")], "still works until the cache is emptied");
  const good = phone([cache("a")]);
  assert.deepEqual((await keepRecord(r, good.io))?.steps.map((x) => x.thumb), [mine("r1", 0)]);
});

test("the cover photo: an album photo already in covers/ stays, a gone one is taken off, one in the cache is copied", async () => {
  const kept = "file:///data/files/covers/r1-1.jpg";
  assert.equal(await keepRecord(rec([step(0, mine("r1", 0))], { coverPhoto: kept }), phone([mine("r1", 0), kept]).io), null);
  const gone = await keepRecord(rec([step(0, mine("r1", 0))], { coverPhoto: kept }), phone([mine("r1", 0)]).io);
  assert.equal(gone?.coverPhoto, undefined);
  const moved = await keepRecord(rec([step(0, mine("r1", 0))], { coverPhoto: cache("c") }), phone([mine("r1", 0), cache("c")]).io);
  assert.equal(moved?.coverPhoto, mine("r1", "cover"));
});

test("a web record (data: addresses) is never touched", async () => {
  const { io, log } = phone([]);
  assert.equal(await keepRecord(rec([step(0, "data:image/jpeg;base64,AAAA")], { coverPhoto: "data:image/jpeg;base64,BBBB" }), io), null);
  assert.deepEqual(log.copies, []);
});

test("dropDead changes only the dead steps", () => {
  const steps = [step(0, cache("a")), step(1, cache("b")), step(2)];
  assert.equal(dropDead(steps, []), steps, "nothing to drop: the same list");
  const out = dropDead(steps, [1]);
  assert.deepEqual(out.map((x) => x.thumb), [cache("a"), undefined, undefined]);
  assert.equal(out[0], steps[0], "the other steps are the same objects");
});

// keeping takes a while (files are copied, a video is read): the record can change meanwhile
test("the result is put on the record as it is by then", () => {
  const base = rec([step(0, cache("a")), step(1, cache("b"))], { coverPhoto: cache("c") });
  const next = { steps: [{ ...base.steps[0], thumb: mine("r1", 0) }, { ...base.steps[1], thumb: mine("r1", 1) }], coverPhoto: mine("r1", "cover") };
  assert.deepEqual(mergePhotos(base, base, next), next, "nothing changed meanwhile: all of it");
  // the person picked another cover photo while the files were being copied: theirs stays
  const picked = { ...base, coverPhoto: "file:///data/files/covers/new.jpg" };
  const m = mergePhotos(picked, base, next)!;
  assert.equal(m.coverPhoto, "file:///data/files/covers/new.jpg");
  assert.deepEqual(m.steps.map((x) => x.thumb), [mine("r1", 0), mine("r1", 1)]);
  // a step whose photo changed meanwhile is left as it is
  const other = { ...base, steps: [{ ...base.steps[0], thumb: cache("z") }, base.steps[1]] };
  assert.deepEqual(mergePhotos(other, base, next)!.steps.map((x) => x.thumb), [cache("z"), mine("r1", 1)]);
  // nothing to change: null (no write)
  assert.equal(mergePhotos(base, base, { steps: base.steps, coverPhoto: base.coverPhoto }), null);
  // other steps than the work began with (they cannot be edited after saving, but never put photos on the wrong stretch)
  const moved = { ...base, steps: [{ ...base.steps[0], end: 12 }, base.steps[1]] };
  assert.equal(mergePhotos(moved, base, { steps: next.steps, coverPhoto: base.coverPhoto }), null);
});

// S15P31E109-888 (QA 11/16: screens feel slow to open): the look at every record's pictures at start is a native file check per photo on the same thread
// that draws the screens; it used to run in one go as soon as the records were loaded
test("forEachSliced: the same order and the same waiting as a plain loop, with the thread handed back after every slice", async () => {
  const log: string[] = [];
  const items = Array.from({ length: 20 }, (_, i) => i);
  await forEachSliced(items, 8, async (n) => { await Promise.resolve(); log.push(`i${n}`); }, async () => { log.push("pause"); });
  assert.deepEqual(log.filter((x) => x !== "pause").map((x) => Number(x.slice(1))), items, "every item, in order");
  assert.equal(log.filter((x) => x === "pause").length, 2, "after the 8th and the 16th: none before the first or after the last");
  assert.equal(log[8], "pause");
  assert.equal(log[17], "pause");
  assert.equal(log[0], "i0");
  assert.equal(log.at(-1), "i19");
});

test("forEachSliced: an item that does work is waited for before the next one, and an empty list or a slice of 0 is fine", async () => {
  const order: string[] = [];
  await forEachSliced([1, 2, 3], 2, async (n) => { order.push(`start${n}`); await new Promise((r) => setTimeout(r, 5)); order.push(`end${n}`); }, async () => { order.push("pause"); });
  assert.deepEqual(order, ["start1", "end1", "start2", "end2", "pause", "start3", "end3"]);
  await forEachSliced([], 8, () => { throw new Error("nothing to run"); });
  const seen: number[] = [];
  await forEachSliced([1, 2, 3], 0, (n) => { seen.push(n); }, async () => {});   // a slice below 1 is one item at a time, not an endless loop
  assert.deepEqual(seen, [1, 2, 3]);
});

test("-888: 100 saved records of 12 steps and a cover are checked in slices of SCAN_SLICE records, not 1,300 file checks in one go", async () => {
  const records = Array.from({ length: 100 }, (_, n) => rec(Array.from({ length: 12 }, (_, i) => step(i, mine(`r${n}`, i))), { id: `r${n}`, coverPhoto: `file:///data/files/covers/r${n}.jpg` }));
  let checks = 0, run = 0, longest = 0, pauses = 0;
  const io = { exists: () => { checks++; run++; return true; }, kept: KEPT };
  await forEachSliced(records, SCAN_SLICE, (r) => { scan(r, io); }, async () => { pauses++; longest = Math.max(longest, run); run = 0; });
  longest = Math.max(longest, run);
  assert.equal(checks, 100 * 13, "every photo is still checked");
  assert.equal(longest, SCAN_SLICE * 13, "the longest run of checks without handing the thread back is one slice");
  assert.equal(pauses, Math.ceil(100 / SCAN_SLICE) - 1);
  assert.ok(longest < 100 * 13 / 10, "about a twelfth of what it was: 104 checks instead of 1,300 before the screens can draw");
  assert.ok(KEEP_DELAY_MS > 0 && KEEP_DELAY_MS <= 3000, "the look starts a moment after the first screen, not never");
});

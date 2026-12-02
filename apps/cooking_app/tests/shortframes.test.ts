import { test } from "node:test";
import assert from "node:assert/strict";
import { BURST, burstTimes, cropRect, evenly, FRAME_ASPECT, keepWithin, pickingText, probeCenters, shortExtras, uploadText, withBusiest } from "../src/lib/shortframes";

const gaps = (t: number[]) => t.slice(1).map((x, i) => Math.round((x - t[i]) * 1000) / 1000);

test("a step gets 24 frames 1/15 s apart (-531), centred on its key moment", () => {
  const t = burstTimes({ start: 0, end: 10 }, 60);   // no key: 60 % in = 6 s
  assert.equal(t.length, BURST.frames);
  for (const g of gaps(t)) assert.ok(Math.abs(g - BURST.gap) < 0.002, `gap ${g}`);
  assert.ok(Math.abs((t[0] + t.at(-1)!) / 2 - 6) < 0.01, "centred on 6 s");
  const k = burstTimes({ start: 20, end: 40, key: 25 }, 300);   // the reading's own key moment wins
  assert.ok(Math.abs((k[0] + k.at(-1)!) / 2 - 25) < 0.01);
  assert.deepEqual([...k].sort((a, b) => a - b), k, "in play order");
});

test("the burst stays inside its step, a little away from the cut, and inside the video", () => {
  const early = burstTimes({ start: 0, end: 10, key: 0.5 }, 60);
  assert.ok(early[0] >= 0.2 - 1e-9 && early.length === BURST.frames, "pushed in from the start");
  const late = burstTimes({ start: 0, end: 10, key: 9.9 }, 60);
  assert.ok(late.at(-1)! <= 9.8 + 1e-9 && late.length === BURST.frames, "pulled in from the end");
  const cut = burstTimes({ start: 100, end: 110, key: 106 }, 105);   // the video ends at 105 s
  assert.ok(cut.at(-1)! <= 104.9, `inside the video: ${cut.at(-1)}`);
  for (const x of [...early, ...late, ...cut]) assert.ok(x >= 0);
});

test("a short step gets fewer frames, a tiny one a single frame", () => {
  const one = burstTimes({ start: 10, end: 11 }, 60);   // 1 s long: 0.6 s of room
  assert.equal(one.length, Math.floor(0.6 / BURST.gap + 1e-9) + 1);   // 10 at 1/15 s (-531)
  assert.ok(one[0] >= 10.2 - 1e-9 && one.at(-1)! <= 10.8 + 1e-9);
  assert.equal(burstTimes({ start: 10, end: 10.1 }, 60).length, 1);
  assert.equal(burstTimes({ start: 5, end: 5 }, 60).length, 1, "a step with no length still answers");
  assert.equal(burstTimes({ start: 0, end: 3 }, 0).length, burstTimes({ start: 0, end: 3 }, 3).length, "an unknown duration does not shrink the burst");
});

test("a landscape frame is cropped to the 9:16 centre, a portrait one is kept", () => {
  assert.deepEqual(cropRect(1920, 1080, 9 / 16), { originX: 656, originY: 0, width: 608, height: 1080 });
  assert.equal(cropRect(1080, 1920, 9 / 16), null);
  assert.equal(cropRect(720, 1280, 9 / 16), null);
  assert.equal(cropRect(1081, 1920, 9 / 16), null, "within one percent counts as the same shape");
  assert.deepEqual(cropRect(1920, 1080, FRAME_ASPECT.polaroid), { originX: 420, originY: 0, width: 1080, height: 1080 });
  assert.deepEqual(cropRect(720, 1280, FRAME_ASPECT.polaroid), { originX: 0, originY: 280, width: 720, height: 720 }, "the polaroid look takes the middle square of a tall frame");
  assert.equal(cropRect(0, 0, 0.5), null);
  assert.equal(cropRect(100, 100, 0), null);
  assert.ok(Math.abs(FRAME_ASPECT.retro - 0.5625) < 1e-9);
});

test("evenly spaced picks keep the first and the last", () => {
  assert.deepEqual(evenly(16, 8), [0, 2, 4, 6, 9, 11, 13, 15]);
  assert.deepEqual(evenly(5, 1), [2]);
  assert.deepEqual(evenly(3, 5), [0, 1, 2]);
  assert.deepEqual(evenly(0, 3), []);
  assert.deepEqual(evenly(16, 16), Array.from({ length: 16 }, (_, i) => i));
});

test("the upload is thinned evenly to the budget, and the last steps fall back to one frame only when nothing else is enough", () => {
  const step = (n: number, bytes: number) => Array.from({ length: n }, () => bytes);
  const fine = [step(16, 50_000), step(16, 50_000)];
  assert.deepEqual(keepWithin(fine, 24 * 1024 * 1024).map((k) => k.length), [16, 16], "everything fits");
  const big = [step(16, 400_000), step(16, 400_000), step(16, 400_000)];   // 19 MB in all
  const half = keepWithin(big, 10 * 1024 * 1024);
  const sent = half.reduce((a, idx, s) => a + idx.length * big[s][0], 0);
  assert.ok(sent <= 10 * 1024 * 1024, `thinned to ${sent}`);
  assert.deepEqual(half.map((k) => k.length), [8, 8, 8]);
  assert.equal(half[0][0], 0);
  assert.equal(half[0].at(-1), 15, "the first and the last frame stay");
  const tiny = keepWithin(big, 3 * 1024 * 1024);   // even 4 frames each (4.8 MB) is too much: the last steps give up their motion first
  assert.deepEqual(tiny.map((k) => k.length), [4, 1, 1]);
  assert.ok(tiny.reduce((a, idx, s) => a + idx.length * big[s][0], 0) <= 3 * 1024 * 1024);
  assert.deepEqual(keepWithin(big, 1024).map((k) => k.length), [1, 1, 1], "a hopeless budget: one frame each, never an empty step");
  assert.deepEqual(keepWithin([], 1000), []);
  assert.deepEqual(keepWithin([[]], 1000), [[]]);
});

test("progress texts", () => {
  assert.equal(pickingText(3, 8), "영상에서 장면을 고르는 중… 3/8단계");
  assert.equal(uploadText(0, 1000), "올리는 중… 0%");
  assert.equal(uploadText(500, 1000), "올리는 중… 50%");
  assert.equal(uploadText(999, 1000), "올리는 중… 99%");
  assert.equal(uploadText(1000, 1000), "서버에서 숏폼을 만드는 중… (20~40초)");
  assert.equal(uploadText(5, 0), "서버에서 숏폼을 만드는 중… (20~40초)");
});

test("the extras sent along come only from the record", () => {
  const x = shortExtras({ date: "2026-11-09", info: { ingr: "", serv: "2", servConfirmed: true, level: "쉬움", levelConfirmed: true, note: " 오늘의 한 줄 ", tip: "" } }, [{ start: 20.4 }, { start: 75.6 }]);
  assert.deepEqual(x, { level: "쉬움", serv: "2", date: "2026-11-09", at: ["20", "76"], note: "오늘의 한 줄" });
  const none = shortExtras({ date: "어제" }, [{ start: -3 }]);
  assert.deepEqual(none, { level: "", serv: "", date: "", at: ["0"], note: "" });
  const oldDefaults = shortExtras({ date: "2026-11-09", info: { ingr: "", serv: "2", level: "쉬움", note: "", tip: "" } }, []);
  assert.equal(oldDefaults.serv, ""); assert.equal(oldDefaults.level, "");
});

test("probe candidates spread over the step, and the step's key moves to the busiest one (-531)", () => {
  const c = probeCenters({ start: 0, end: 42 }, 248);
  assert.equal(c.length, 10);
  assert.ok(Math.abs(c[0] - 0.2) < 1e-9, "the start stays in (the oil is poured there)");
  assert.ok(c.at(-1)! + 0.4 <= 42 * 0.75 + 1e-9, "the pair ends before the last quarter (the next action)");
  assert.deepEqual([...c].sort((a, b) => a - b), c);
  assert.deepEqual(probeCenters({ start: 10, end: 10.5 }, 60), [], "too short to compare");
  const steps = [{ start: 0, end: 42 }, { start: 42, end: 111, key: 60 }];
  const moved = withBusiest(steps, [c, probeCenters(steps[1], 248)], [3]);
  assert.equal(moved[0].key, Math.round((c[3] + ((BURST.frames - 1) * BURST.gap) / 2) * 1000) / 1000);
  assert.ok(Math.abs(burstTimes(moved[0], 248)[0] - c[3]) < 0.01, "the burst starts at the moving moment");
  assert.equal(moved[1].key, 60, "no answer for the second step: it keeps its own key");
  assert.equal(withBusiest(steps, [c], null)[0].key, undefined);
});

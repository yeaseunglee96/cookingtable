import { test } from "node:test";
import assert from "node:assert/strict";
import { cleanSteps, cookingShare, judgeReading, seenOnly, unseen, keyOf, MIN_COOKING, MAX_EVERY, MAX_FRAMES, MAX_READ_MINUTES, perDayText, readEvery, stepsFromReading, UNREAD_TEXT, unreadFromProvider, type Reading } from "../src/lib/readsteps";
import { keyTime } from "../src/lib/domain";

const read = (spec: [number, string, string][]): Reading[] => spec.map(([t, verb, object]) => ({ t, verb, object }));

test("404 clean: starts only, 0..n covered without gaps", () => {
  assert.deepEqual(cleanSteps([{ start: 10, step: "b" }, { start: 3, step: "a" }, { start: 10, step: "dup" }], 30),
    [{ start: 0, end: 3, step: "a" }, { start: 3, end: 10, step: "a" }, { start: 10, end: 30, step: "b" }]);
});

test("the egg video (dccab305e722, read with agy): 4 steps, the 3-second 'heat oil' folds into the eggs", () => {
  const pad = Array.from({ length: 35 }, (_, i) => ({ t: i * 3, verb: "idle" }));
  const r = stepsFromReading(
    [...read([[0, "heat", "wok"], [3, "add", "egg"], [6, "stir", "egg"], [9, "stir", "egg"], [12, "stir", "egg"], [60, "idle", ""],
          [66, "add", "vegetables"], [69, "stir", "vegetables"], [72, "stir", "vegetables"], [84, "add", "cheese"], [87, "stir", "cheese"], [90, "stir", "cheese"]]), ...pad.filter((p) => ![0, 3, 6, 9, 12, 60, 66, 69, 72, 84, 87, 90].includes(p.t))],
    [{ start: 0, step: "heat oil in the wok" }, { start: 3, step: "fry and scramble the eggs" }, { start: 66, step: "add vegetables and stir" }, { start: 84, step: "stir in cheese and cook" }],
    107, ["팬에 기름 달구기", "달걀 풀어 익히기", "채소 넣고 볶기", "치즈 넣고 섞기"]);
  assert.ok(r.ok);
  assert.deepEqual(r.steps.map((s) => [s.label, s.start, s.end]), [["달걀 풀어 익히기", 0, 66], ["채소 넣고 볶기", 66, 84], ["치즈 넣고 섞기", 84, 107]]);
  // the cut is in the longest egg-stirring run, not at 60 % (where the eggs just sit)
  assert.equal(r.steps[0].key, 9);   // middle of the egg run 3–15 s
  assert.equal(keyTime(r.steps[0]), 9);
});

test("417's losing cases fall back to the plain split: one step, or steps going round in circles", () => {
  const all = (n: number) => Array.from({ length: Math.floor(n / 3) }, (_, i) => ({ t: i * 3, verb: "idle" }));
  assert.equal(stepsFromReading(all(234), [{ start: 0, step: "plate and arrange the food" }], 234).ok, false);
  const rep = stepsFromReading(all(97), [0, 20, 40, 60, 80].map((s, i) => ({ start: s, step: i % 2 ? "plate cabbage" : "tear cabbage" })), 97);
  assert.deepEqual(rep, { ok: false, reason: "repeat", steps: [] });
});

test("an empty reading is never trusted, even when the grouping returned tidy steps (432 d9d173a08b13)", () => {
  assert.deepEqual(stepsFromReading([], [{ start: 0, step: "wash vegetables" }, { start: 45, step: "slice onion" }], 363), { ok: false, reason: "unread", steps: [] });
});

test("at most 10 steps, the shortest folded first; a step with no handling gets its 60 % point", () => {
  const r = stepsFromReading(Array.from({ length: 93 }, (_, i) => ({ t: i * 3, verb: "idle" })), Array.from({ length: 14 }, (_, i) => ({ start: i * 20 + (i === 5 ? 12 : 0), step: `step ${i}` })), 280);
  assert.ok(r.ok);
  assert.equal(r.steps.length, 10);
  assert.equal(keyOf({ start: 0, end: 10 }, new Map()), 6);
});

// S15P31E109-467: a video of anything but cooking stops with "not cooking"; a cooking video that could not be read
// goes to the hand split; neither gets the made-up example steps any more
const every3 = (n: number, verb: (t: number) => string) => Array.from({ length: Math.floor(n / 3) }, (_, i) => ({ t: i * 3, verb: verb(i * 3) }));

test("467 a graphics clip read as no hands everywhere is not cooking, even if the grouping model invented steps", () => {
  const r = judgeReading(every3(30, () => "none"), 10, [{ start: 0, step: "heat the pan" }, { start: 10, step: "stir" }], 30);
  assert.equal(r.kind, "not_cooking");
});

test("467 the egg video stays a cooking video (a third of its frames are kitchen work, the rest idle)", () => {
  const rows = every3(107, (t) => ([0, 3, 6, 9, 12, 66, 69, 72, 84, 87, 90].includes(t) ? "stir" : "idle"));
  assert.ok(cookingShare(rows) >= MIN_COOKING);
  const r = judgeReading(rows, rows.length, [{ start: 0, step: "fry the eggs" }, { start: 66, step: "add vegetables" }, { start: 84, step: "add cheese" }], 107);
  assert.equal(r.kind, "steps");
});

test("467 washing up and the stove count as kitchen work, not only food verbs", () => {
  const rows = every3(60, (t) => (t < 15 ? "wash_tool" : t < 24 ? "heat" : "idle"));
  assert.ok(cookingShare(rows) >= MIN_COOKING);
});

test("467 a reading that covers too little of the video cannot call it 'not cooking': split by hand instead", () => {
  const r = judgeReading(every3(9, () => "none"), 40, undefined, 120);
  assert.deepEqual(r, { kind: "unread", why: "failed" });
});

test("467 a cooking reading with no usable steps goes to the hand split", () => {
  const rows = every3(60, () => "stir");
  assert.deepEqual(judgeReading(rows, rows.length, [], 60), { kind: "unread", why: "failed" });
  assert.deepEqual(judgeReading(rows, rows.length, [{ start: 0, step: "stir" }], 60), { kind: "unread", why: "failed" });   // one step only
});

test("468 long cooking videos are read with a wider gap instead of being refused", () => {
  assert.equal(readEvery(107), 3);          // up to 8 minutes: every 3 s as before
  assert.equal(readEvery(480), 3);
  assert.equal(readEvery(515), 6);          // the 8:35 fish video: 86 frames, every 6 s
  assert.equal(readEvery(528), 6);          // the 8:48 meatball video
  assert.equal(readEvery(1440), 9);
  assert.equal(readEvery(1920), 12);        // 32 minutes: 160 frames every 12 s
  for (const n of [107, 515, 1440, 1920]) assert.ok(Math.ceil(n / readEvery(n)) <= 160);
});

// S15P31E109-779: a video of 20 to 60 minutes is read too. Only the 12 s gap carries the server's whole 320 frames (64 minutes);
// the shorter gaps keep their 160, so a video of up to 32 minutes is read exactly as it was before this change.
test("779 videos up to 64 minutes are read every 12 s (320 frames); longer ones are split by hand", () => {
  assert.equal(MAX_FRAMES, 320);
  assert.equal(MAX_EVERY, 12);
  assert.equal(MAX_READ_MINUTES, 64);
  assert.equal(readEvery(1921), 12);        // was "too long" (0) before: 161 frames every 12 s
  assert.equal(readEvery(1200), 9);         // 20 minutes: still every 9 s, 134 frames, as before
  assert.equal(readEvery(2400), 12);        // 40 minutes: 200 frames
  assert.equal(readEvery(3600), 12);        // 60 minutes: 300 frames
  assert.equal(readEvery(3840), 12);        // 64 minutes: exactly 320 frames
  assert.equal(readEvery(3841), 0);         // one second more: 321 frames, split by hand
  assert.equal(readEvery(7200), 0);
  for (const n of [1921, 2400, 3600, 3839, 3840]) assert.ok(Math.ceil(n / readEvery(n)) <= 320, `${n} s`);
});

test("779 up to 32 minutes the gap is what it was before (every 3, 6, 9, 12 s with at most 160 frames)", () => {
  const before = (n: number) => { const every = Math.max(3, Math.ceil(n / 160 / 3) * 3); return every <= 12 ? every : 0; };   // the rule of -468
  for (let n = 1; n <= 1920; n++) assert.equal(readEvery(n), before(n), `${n} s`);
  // the gap only ever grows with the length, and is the smallest one that fits the frames
  let last = 0;
  for (let n = 1; n <= 3840; n++) {
    const every = readEvery(n);
    assert.ok(every >= last && every % 3 === 0 && every <= 12, `${n} s`);
    assert.ok(Math.ceil(n / every) <= (every === 12 ? 320 : 160), `${n} s`);
    if (every > 3) assert.ok(Math.ceil(n / (every - 3)) > 160, `${n} s: a smaller gap would have fit`);
    last = every;
  }
});

test("779 the words for a video that is too long, and for a limit that is no limit", () => {
  assert.equal(UNREAD_TEXT.long, "64분이 넘는 영상은 아직 자동으로 나누지 못해요. 직접 나눠 주세요.");
  assert.ok(!UNREAD_TEXT.long.includes("32분"));
  assert.equal(perDayText(3), "하루 3번");
  assert.equal(perDayText(1), "하루 1번");
  assert.equal(perDayText(undefined), "더 많이");
  assert.equal(perDayText(0), "더 많이");
  assert.equal(perDayText(1000000), "더 많이", "the service's default limit is now 1,000,000 a day: no 하루 1000000번");
});

test("468 a reading taken every 6 s is still enough to trust (not 'unread' because of the wider gap)", () => {
  const rows = Array.from({ length: 86 }, (_, i) => ({ t: i * 6, verb: i < 40 ? "cut" : "stir", object: i < 40 ? "fish" : "sauce" }));
  const r = judgeReading(rows, rows.length, [{ start: 0, step: "cut the fish" }, { start: 240, step: "simmer in the sauce" }], 515, undefined, 6);
  assert.equal(r.kind, "steps");
});

// S15P31E109-492: the -470 refusals (Claude, 11-06) filled every frame with a placeholder; that is not a reading
test("a reading that did not see the frames is unread, not 'not cooking'", () => {
  const refused = Array.from({ length: 36 }, (_, i) => ({ t: i * 3, verb: "unknown", object: "", desc: "image not visible, cannot label" }));
  assert.deepEqual(judgeReading(refused, 36, [{ start: 0, step: "Cooking process (frames not visible)" }], 107), { kind: "unread", why: "failed" });
  const v6 = Array.from({ length: 10 }, (_, i) => ({ t: i * 3, verb: "not visible", desc: "No image was attached, so this frame cannot be labeled" }));
  assert.deepEqual(judgeReading(v6, 10, [{ start: 0, step: "x" }, { start: 15, step: "y" }], 30), { kind: "unread", why: "failed" });
  const ko = Array.from({ length: 20 }, (_, i) => ({ t: i * 3, verb: "none", desc: "첨부된 이미지가 보이지 않아 라벨을 붙일 수 없음" }));
  assert.deepEqual(judgeReading(ko, 20, [{ start: 0, step: "x" }, { start: 30, step: "y" }], 60), { kind: "unread", why: "failed" });
});

test("real readings are kept: no hands, an empty pan and a screen recording still count", () => {
  assert.equal(unseen({ t: 0, verb: "none", desc: "no hands visible, pan on the stove" }), false);
  assert.equal(unseen({ t: 0, verb: "idle", desc: "food cooks, nobody touches it" }), false);
  assert.equal(unseen({ t: 0, verb: "none", desc: "Colorful Mandelbrot fractal graphic, no cooking or hands visible" }), false);
  // the non-cooking control from -470 is still "not cooking"
  const graphic = Array.from({ length: 10 }, (_, i) => ({ t: i * 3, verb: "none", desc: "Fractal graphic zooming in, no kitchen scene" }));
  assert.equal(judgeReading(graphic, 10, [{ start: 0, step: "watch" }], 30).kind, "not_cooking");
  assert.equal(seenOnly(graphic).length, 10);
});

test("769 the AI service's refusals get their own reasons and plain words, everything else keeps 'could not read it'", () => {
  // credit gone and a refused key are the team's to fix: "blocked"; 429 and 529 pass by themselves: "busy"
  assert.equal(unreadFromProvider("provider_billing"), "ai_blocked");
  assert.equal(unreadFromProvider("provider_auth"), "ai_blocked");
  assert.equal(unreadFromProvider("provider_rate_limited"), "ai_busy");
  assert.equal(unreadFromProvider("provider_overloaded"), "ai_busy");
  assert.equal(UNREAD_TEXT.ai_blocked, "AI 분석이 잠시 막혔어요. 운영팀이 확인하고 있어요. 이번에는 직접 나눠 주세요.");
  assert.equal(UNREAD_TEXT.ai_busy, "지금 사용자가 많아요. 잠시 뒤 다시 해 주세요.");
  // a server error, a request the AI service found odd, a code from a newer server, nothing at all: the usual reason ("failed") applies
  for (const code of ["provider_unavailable", "provider_error", "provider_something_new", "", undefined, null, 7]) assert.equal(unreadFromProvider(code), null, String(code));
});

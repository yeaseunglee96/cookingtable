// S15P31E109-895: the finished server-analysis card on home ("<요리> 단계 나누기가 끝났어요 · 눌러서 나뉜 단계를 확인해 주세요") stayed for 6 hours even after
// the person had opened or saved the result. Now it goes for good once its result is opened (the card, or 요리 단계 결과 확인 on the status screen) or its ✕
// is pressed, and by itself after 24 hours if nobody opened it. Running cards and the unsent-upload card are not touched.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { CLOSED_KEEP, CLOSED_KEY, closeCard, closedFor, FINISHED_SHOW_MS, hideServerCard, isFinishedPhase, reopenCard, type KV } from "../src/lib/cardclosecore";
import type { AnalysisPhase } from "../src/lib/durableAnalysis";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");

function mem(): KV & { m: Map<string, string>; writes: number } {
  const m = new Map<string, string>();
  const kv = { m, writes: 0, getItem: async (k: string) => m.get(k) ?? null, setItem: async (k: string, v: string) => { kv.writes++; m.set(k, v); } };
  return kv;
}
const HOUR = 60 * 60 * 1000;
const made = "2026-11-16T09:00:00.000Z", t0 = Date.parse(made);
const hidden = (phase: AnalysisPhase, closed = false, age = 0, createdAt = made) => hideServerCard({ phase, createdAt, now: t0 + age, closed });
const FINISHED: AnalysisPhase[] = ["ready", "awaiting_steps", "failed"];
const RUNNING: AnalysisPhase[] = ["uploading", "queued", "analysing", "publishing"];

test("which phases are finished: the steps are ready, still missing, or it stopped (failed, not a cooking video)", () => {
  for (const p of FINISHED) assert.equal(isFinishedPhase(p), true, p);
  for (const p of [...RUNNING, "cancelled" as const]) assert.equal(isFinishedPhase(p), false, p);
});

test("a finished card that was opened or closed is not shown; a card that is still running always is", () => {
  for (const p of FINISHED) { assert.equal(hidden(p), false, p); assert.equal(hidden(p, true), true, p); }
  for (const p of RUNNING) { assert.equal(hidden(p, true), false, p); assert.equal(hidden(p, false, 3 * FINISHED_SHOW_MS), false, p); }
  assert.equal(hidden("cancelled"), true);
});

test("an unopened finished card goes after 24 hours (it used to go after 6), the failed and not-cooking cards too", () => {
  assert.equal(FINISHED_SHOW_MS, 24 * HOUR);
  for (const p of FINISHED) {
    assert.equal(hidden(p, false, 7 * HOUR), false, `${p} is still there after 7 hours`);
    assert.equal(hidden(p, false, FINISHED_SHOW_MS), false, `${p} is there for the whole 24 hours`);
    assert.equal(hidden(p, false, FINISHED_SHOW_MS + 1), true, `${p} goes after 24 hours`);
  }
  // a start time that cannot be read does not hide anything by age
  assert.equal(hidden("ready", false, 0, "not a date"), false);
});

test("closing is kept per account, once each, and can be undone for a record that is analysed again", async () => {
  const kv = mem();
  await closeCard(kv, "o1", "r1"); await closeCard(kv, "o1", "r1"); await closeCard(kv, "o2", "r2");
  assert.deepEqual(await closedFor(kv, "o1"), ["r1"]);
  assert.deepEqual(await closedFor(kv, "o2"), ["r2"]);
  assert.deepEqual(await closedFor(kv, "o3"), []);
  const writes = kv.writes;
  await closeCard(kv, "o1", "r1");   // already closed: nothing is written
  await reopenCard(kv, "o1", "never-closed");   // nothing to undo: nothing is written
  assert.equal(kv.writes, writes);
  await reopenCard(kv, "o1", "r1");
  assert.deepEqual(await closedFor(kv, "o1"), []);
  assert.deepEqual(await closedFor(kv, "o2"), ["r2"]);
});

test("closings that happen together all stay (the ✕ and the status screen)", async () => {
  const m = new Map<string, string>();
  // a slow phone: every read waits, so two changes that did not queue would both start from the same list and one would be lost
  const slow: KV = { getItem: async (k) => { await new Promise((r) => setTimeout(r, 5)); return m.get(k) ?? null; }, setItem: async (k, v) => { m.set(k, v); } };
  await Promise.all([closeCard(slow, "o1", "a"), closeCard(slow, "o1", "b"), closeCard(slow, "o1", "c"), closeCard(slow, "o2", "d")]);
  assert.deepEqual(await closedFor(slow, "o1"), ["a", "b", "c"]);
  assert.deepEqual(await closedFor(slow, "o2"), ["d"]);
});

test("only the newest ones are kept for an account", async () => {
  const kv = mem();
  for (let i = 0; i < CLOSED_KEEP + 5; i++) await closeCard(kv, "o1", `r${i}`);
  const kept = await closedFor(kv, "o1");
  assert.equal(kept.length, CLOSED_KEEP);
  assert.equal(kept[0], "r5");
  assert.equal(kept.at(-1), `r${CLOSED_KEEP + 4}`);
});

test("broken or odd storage is read as nothing closed and does not stop closing", async () => {
  const kv = mem();
  for (const bad of ["{not json", "[]", "\"text\"", "null", "7"]) {
    kv.m.set(CLOSED_KEY, bad);
    assert.deepEqual(await closedFor(kv, "o1"), [], bad);
  }
  kv.m.set(CLOSED_KEY, JSON.stringify({ o1: ["r1", 5, null, "r2"], o2: "r3" }));
  assert.deepEqual(await closedFor(kv, "o1"), ["r1", "r2"]);
  assert.deepEqual(await closedFor(kv, "o2"), []);
  kv.m.set(CLOSED_KEY, "{not json");
  await closeCard(kv, "o1", "x");
  assert.deepEqual(await closedFor(kv, "o1"), ["x"]);
});

test("an account with an odd name is just another account", async () => {
  const kv = mem();
  for (const owner of ["__proto__", "constructor", "toString"]) {
    assert.deepEqual(await closedFor(kv, owner), [], owner);
    await closeCard(kv, owner, "r1");
    assert.deepEqual(await closedFor(kv, owner), ["r1"], owner);
  }
  assert.deepEqual(await closedFor(kv, "o1"), []);
  assert.deepEqual(await closedFor(kv, "hasOwnProperty"), []);
});

test("no account or no record id closes nothing, and a storage that fails does not poison the next change", async () => {
  const kv = mem();
  await closeCard(kv, "", "r1"); await closeCard(kv, "o1", "");
  assert.equal(kv.m.has(CLOSED_KEY), false);
  const full: KV = { getItem: async () => null, setItem: async () => { throw new Error("disk full"); } };
  await assert.rejects(closeCard(full, "o1", "r1"), /disk full/);
  await closeCard(kv, "o1", "r1");
  assert.deepEqual(await closedFor(kv, "o1"), ["r1"]);
});

test("the home card: a finished one has a ✕ (48 px, 카드 닫기) and is put away when opened; running cards and the unsent card have none", () => {
  const cards = src("components", "AnalysisCards.tsx");
  assert.ok(!cards.includes("SHOW_DONE_MS"), "the 6 hour rule is gone");
  assert.match(cards, /hideServerCard\(\{ phase: view\.phase, createdAt: last\.createdAt, now: Date\.now\(\), closed \}\)/);
  assert.match(cards, /accessibilityLabel="카드 닫기"/);
  const size = /  close: \{ width: (\d+), height: (\d+),/.exec(cards);
  assert.ok(size && Number(size[1]) >= 44 && Number(size[2]) >= 44, "the ✕ is at least 44 × 44");
  // pressing the finished card puts it away and opens the status screen; the ✕ puts it away and takes it off the screen at once
  assert.match(cards, /onPress=\{\(\) => \{ if \(finished\) putAway\(\); router\.push\(\{ pathname: "\/analysis-status", params: \{ recordId: server\.recordId \} \}\); \}\}/);
  assert.match(cards, /onClose=\{finished \? \(\) => \{ putAway\(\); setServer\(null\); \} : undefined\}/);
  // only the server card is built with a ✕: the upload card and the split card are as they were
  assert.equal(cards.split("onClose=").length - 1, 1);
  // the two buttons are side by side, not one inside the other
  assert.match(cards, /<Pressable onPress=\{onPress\} accessibilityRole="button" accessibilityLabel=\{label\} style=\{\(\{ pressed \}\) => \[st\.open,/);
});

test("the status screen puts the card away when the result is opened and brings it back when the analysis is tried again", () => {
  const status = src("app", "analysis-status.tsx");
  assert.match(status, /router\.push\("\/result"\);\n\s*void closeCard\(AsyncStorage,owner,pointer\.recordId\)/);
  assert.match(status, /\.retry\(pointer\.requestId,[^\n]*await reopenCard\(AsyncStorage,owner,pointer\.recordId\)[^\n]*await refresh\(\)/);
});

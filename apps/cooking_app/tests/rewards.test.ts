// Badge rules: earned once, streaks over the whole history, next goal text.
import assert from "node:assert/strict";
import { test } from "node:test";
import { badgeDetail, badgeProgress, BADGES, level, newBadges, nextGoal, weekDots } from "../src/lib/rewards";
import type { Rec } from "../src/lib/types";

const rec = (date: string, i = 0): Rec => ({ id: `${date}-${i}`, dish: "볶음밥", date, duration: 60, train: false, mark: true, mime: "video/mp4", steps: [{ label: "a", start: 0, end: 60 }] });
const today = new Date("2026-10-28T12:00:00Z");

test("first record earns only the first badge", () => {
  assert.deepEqual(newBadges([rec("2026-10-28")], [], today).map((b) => b.id), ["first"]);
});

test("badges already earned are not given twice", () => {
  assert.deepEqual(newBadges([rec("2026-10-28")], ["first"], today), []);
});

test("three consecutive days earn the 3-day streak, gaps do not", () => {
  const run = ["2026-10-24", "2026-10-25", "2026-10-26"].map((d) => rec(d));
  assert.ok(newBadges(run, ["first"], today).some((b) => b.id === "streak3"));
  const gap = ["2026-10-24", "2026-10-26", "2026-10-28"].map((d) => rec(d));
  assert.ok(!newBadges(gap, ["first"], today).some((b) => b.id === "streak3"));
});

test("five records on one day earn 'five' but no streak", () => {
  const five = [0, 1, 2, 3, 4].map((i) => rec("2026-10-28", i));
  const ids = newBadges(five, [], today).map((b) => b.id);
  assert.ok(ids.includes("five") && !ids.includes("streak3"));
});

test("next goal guides the user", () => {
  assert.match(nextGoal([], today), /첫 기록/);
  assert.match(nextGoal([rec("2026-10-28")], today), /2일 연속/);
});

test("levels follow the record count and say how many are left", () => {
  assert.deepEqual(level([]), { lv: 1, title: "새싹 요리사", toNext: 1 });
  assert.deepEqual(level(["2026-10-01", "2026-10-02", "2026-10-03"].map((d) => rec(d))), { lv: 3, title: "집밥 요리사", toNext: 4 });
  assert.equal(level(Array.from({ length: 40 }, (_, i) => rec("2026-10-01", i))).toNext, 0);
});

test("week dots run Monday to Sunday and mark today", () => {
  const dots = weekDots([rec("2026-10-26"), rec("2026-10-28")], new Date(2026, 9, 28, 12));
  assert.deepEqual(dots.map((d) => d.on), [true, false, true, false, false, false, false]);
  assert.equal(dots.findIndex((d) => d.today), 2);
});

test("locked badges report progress toward their goal, capped at the goal", () => {
  const run = ["2026-10-24", "2026-10-25", "2026-10-26", "2026-10-27"].map((d) => rec(d));
  assert.deepEqual(badgeProgress("streak7", run), { now: 4, goal: 7, unit: "일" });
  assert.deepEqual(badgeProgress("streak3", run), { now: 3, goal: 3, unit: "일" });
  assert.deepEqual(badgeProgress("five", run), { now: 4, goal: 5, unit: "편" });
});

// S15P31E109-886: tapping a badge did nothing -> the sheet shows the condition, the points, and the day earned or the progress
const badge = (id: string) => BADGES.find((b) => b.id === id)!;

test("every badge says what it takes, in its own words", () => {
  assert.equal(new Set(BADGES.map((b) => b.cond)).size, BADGES.length);
  for (const b of BADGES) assert.match(b.cond, /받아요$/, b.id);
});

test("a badge not earned yet shows its condition, its points and how far along it is", () => {
  const run = ["2026-10-24", "2026-10-25", "2026-10-26", "2026-10-27"].map((d) => rec(d));
  const d = badgeDetail(badge("streak7"), run, ["first", "streak3"]);
  assert.equal(d.earned, false);
  assert.equal(d.condition, "7일 연속으로 요리를 기록하면 받아요");
  assert.equal(d.points, 300);
  assert.deepEqual(d.progress, { now: 4, goal: 7, unit: "일", left: 3, pct: 57, text: "3일 더 이어 기록하면 받아요" });
  assert.equal("earnedOn" in d, false);
  assert.deepEqual(badgeDetail(badge("ten"), run, []).progress, { now: 4, goal: 10, unit: "편", left: 6, pct: 40, text: "6편 더 기록하면 받아요" });
  const fix = [rec("2026-10-28")];
  fix[0].steps = Array.from({ length: 4 }, (_, i) => ({ label: `단계${i}`, start: i * 10, end: i * 10 + 10, wrong: i < 3 }));
  assert.deepEqual(badgeDetail(badge("fixer"), fix, []).progress, { now: 3, goal: 10, unit: "곳", left: 7, pct: 30, text: "7곳 더 고치면 받아요" });
  assert.deepEqual(badgeDetail(badge("first"), [], []).progress, { now: 0, goal: 1, unit: "편", left: 1, pct: 0, text: "1편 더 기록하면 받아요" });
});

test("an earned badge shows the day it was earned, and none when the server brought it back without one", () => {
  const d = badgeDetail(badge("first"), [rec("2026-10-28")], ["first"], "2026-10-28");
  assert.deepEqual(d, { id: "first", title: "첫 기록", condition: "요리를 처음 기록하면 받아요", points: 50, earned: true, earnedOn: "2026-10-28" });
  const back = badgeDetail(badge("first"), [], ["first"]);
  assert.equal(back.earned, true);
  assert.equal("earnedOn" in back || "progress" in back, false);
});

test("a goal that is met but not handed out yet says the next saved record gives it", () => {
  const five = [0, 1, 2, 3, 4].map((i) => rec("2026-10-28", i));
  const d = badgeDetail(badge("five"), five, []);
  assert.equal(d.earned, false);
  assert.deepEqual([d.progress?.left, d.progress?.pct], [0, 100]);
  assert.match(d.progress!.text, /다음 기록을 저장하면 받아요/);
  assert.ok(newBadges(five, [], today).some((b) => b.id === "five"), "and saving a record does hand it out");
});

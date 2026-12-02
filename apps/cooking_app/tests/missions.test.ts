// Weekly missions: week boundaries, matching dishes, one-time reward.
import assert from "node:assert/strict";
import { test } from "node:test";
import { missionKey, newMissions, progress, thisWeek, weekStart } from "../src/lib/missions";
import type { Rec } from "../src/lib/types";

const rec = (dish: string, date: string): Rec => ({ id: dish + date, dish, date, duration: 60, train: false, mark: true, mime: "video/mp4", steps: [{ label: "a", start: 0, end: 60 }] });
const wed = new Date(2026, 9, 28, 12); // Wednesday 2026-10-28

test("weeks start on Monday", () => {
  assert.equal(weekStart(wed), "2026-10-26");
  assert.equal(weekStart(new Date(2026, 10, 1, 12)), "2026-10-26"); // Sunday belongs to the same week
});

test("three different missions per week, changing every week", () => {
  const a = thisWeek(wed).map((m) => m.id), b = thisWeek(new Date(2026, 10, 4, 12)).map((m) => m.id);
  assert.equal(new Set(a).size, 3);
  assert.notDeepEqual(a, b);
});

test("only this week's matching dishes count, capped at the goal", () => {
  const m = { id: "rice", title: "", hint: "", test: /볶음밥|필라프/, goal: 2, points: 250 };
  const recs = [rec("김치볶음밥", "2026-10-27"), rec("필라프", "2026-10-28"), rec("볶음밥", "2026-10-25"), rec("라면", "2026-10-28"), rec("볶음밥", "2026-10-28")];
  assert.equal(progress(recs, m, wed), 2);
});

test("a finished mission is rewarded once", () => {
  const week = thisWeek(wed);
  const all = week.flatMap((m) => Array.from({ length: m.goal }, (_, i) => rec(m.id === "stew" ? "김치찌개" : m.id === "noodle" ? "라면" : m.id === "rice" ? "볶음밥" : m.id === "soup" ? "미역국" : m.id === "egg" ? "계란말이" : "불고기", `2026-10-2${6 + i}`)));
  const first = newMissions(all, [], wed);
  assert.ok(first.length >= 1);
  assert.deepEqual(newMissions(all, first.map((m) => missionKey(m, wed)), wed), []);
});

// 알림 시간 (S15P31E109-909, 팀원 QA 11/17): the reminder is at any hour and minute, not one of six whole hours. The rules of the picker and the call that sets
// the notification are in lib/remindcore.ts, which has no device module: the notification module is handed in as a stand-in.
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  type Clock, clockLabel, DEFAULT_CLOCK, doneNote, hour12, isPm, normalizeRemind, type Notif, pad2, REMIND_CHANNEL, REMIND_ID, remindDue, sameRemind, scheduleDaily, setPeriod,
  stepHour, stepMinute, to24,
} from "../src/lib/remindcore";

// ---------- saved data ----------
test("a reminder saved before this change has no minute: it is :00, and it still reads as it was", () => {
  assert.deepEqual(normalizeRemind({ on: true, hour: 18 }), { on: true, hour: 18, minute: 0 });
  assert.deepEqual(normalizeRemind({ on: false, hour: 8, minute: 45 }), { on: false, hour: 8, minute: 45 });
  assert.deepEqual(normalizeRemind(undefined), { on: false, hour: DEFAULT_CLOCK.hour, minute: 0 });
  assert.deepEqual(normalizeRemind(null), { on: false, hour: 18, minute: 0 });
});

test("a damaged save never reaches the notification call: out-of-range or fractional numbers fall back", () => {
  assert.deepEqual(normalizeRemind({ on: true, hour: 24, minute: 60 }), { on: true, hour: 18, minute: 0 });
  assert.deepEqual(normalizeRemind({ on: true, hour: -1, minute: -5 }), { on: true, hour: 18, minute: 0 });
  assert.deepEqual(normalizeRemind({ on: true, hour: 7.5, minute: 30.5 }), { on: true, hour: 18, minute: 0 });
  assert.deepEqual(normalizeRemind({ on: true, hour: "9", minute: "5" }), { on: true, hour: 9, minute: 5 });
  assert.deepEqual(normalizeRemind({ on: true, hour: "", minute: "x" }), { on: true, hour: 18, minute: 0 });
  assert.deepEqual(normalizeRemind({ on: true, hour: NaN, minute: Infinity }), { on: true, hour: 18, minute: 0 });
  // "on" is only ever the boolean true
  for (const on of ["true", 1, "1", {}, [], undefined]) assert.equal(normalizeRemind({ on, hour: 9 }).on, false, String(on));
  assert.equal(sameRemind({ on: true, hour: 9, minute: 5 }, { on: true, hour: 9, minute: 5 }), true);
  assert.equal(sameRemind({ on: true, hour: 9, minute: 5 }, { on: true, hour: 9, minute: 6 }), false);
  assert.equal(sameRemind({ on: true, hour: 9, minute: 5 }, { on: false, hour: 9, minute: 5 }), false);
});

// ---------- the 12-hour face ----------
test("every hour of the day: the 12-hour face and 오전/오후 turn back into the same hour", () => {
  for (let h = 0; h < 24; h++) {
    assert.ok(hour12(h) >= 1 && hour12(h) <= 12, `face of ${h}`);
    assert.equal(to24(hour12(h), isPm(h)), h, `round trip of ${h}`);
  }
  assert.deepEqual([0, 1, 11, 12, 13, 23].map(hour12), [12, 1, 11, 12, 1, 11]);
  assert.deepEqual([0, 11, 12, 23].map(isPm), [false, false, true, true]);
  assert.equal(to24(12, false), 0, "12 오전 is midnight");
  assert.equal(to24(12, true), 12, "12 오후 is noon");
});

test("the hour button goes round 1…12 inside the same 오전/오후 and keeps the minutes", () => {
  assert.deepEqual(stepHour({ hour: 11, minute: 20 }, 1), { hour: 0, minute: 20 }, "11 오전 → 12 오전");
  assert.deepEqual(stepHour({ hour: 0, minute: 20 }, -1), { hour: 11, minute: 20 }, "12 오전 → 11 오전");
  assert.deepEqual(stepHour({ hour: 12, minute: 0 }, 1), { hour: 13, minute: 0 }, "12 오후 → 1 오후");
  assert.deepEqual(stepHour({ hour: 13, minute: 0 }, -1), { hour: 12, minute: 0 }, "1 오후 → 12 오후");
  assert.deepEqual(stepHour({ hour: 18, minute: 30 }, 1), { hour: 19, minute: 30 });
  assert.deepEqual(stepHour({ hour: 23, minute: 59 }, 1), { hour: 12, minute: 59 }, "11 오후 → 12 오후, never over into the next morning");
  for (let h = 0; h < 24; h++) assert.equal(isPm(stepHour({ hour: h, minute: 0 }, 1).hour), isPm(h), `period of ${h} stays`);
  assert.deepEqual(stepHour({ hour: 5, minute: 0 }, 12), { hour: 5, minute: 0 }, "twelve steps are a full turn");
});

test("the minute buttons go round 0…59 and never carry into the hour", () => {
  assert.deepEqual(stepMinute({ hour: 18, minute: 59 }, 1), { hour: 18, minute: 0 });
  assert.deepEqual(stepMinute({ hour: 18, minute: 0 }, -1), { hour: 18, minute: 59 });
  assert.deepEqual(stepMinute({ hour: 18, minute: 0 }, -5), { hour: 18, minute: 55 });
  assert.deepEqual(stepMinute({ hour: 18, minute: 58 }, 5), { hour: 18, minute: 3 });
  assert.deepEqual(stepMinute({ hour: 18, minute: 30 }, 5), { hour: 18, minute: 35 });
  assert.deepEqual(stepMinute({ hour: 18, minute: 30 }, 60), { hour: 18, minute: 30 });
  assert.deepEqual(stepMinute({ hour: 18, minute: 30 }, -125), { hour: 18, minute: 25 });
});

test("오전/오후 keeps the hour face and the minutes", () => {
  assert.deepEqual(setPeriod({ hour: 6, minute: 30 }, true), { hour: 18, minute: 30 });
  assert.deepEqual(setPeriod({ hour: 18, minute: 30 }, false), { hour: 6, minute: 30 });
  assert.deepEqual(setPeriod({ hour: 0, minute: 5 }, true), { hour: 12, minute: 5 }, "12 오전 → 12 오후");
  assert.deepEqual(setPeriod({ hour: 12, minute: 5 }, false), { hour: 0, minute: 5 }, "12 오후 → 12 오전");
  assert.deepEqual(setPeriod({ hour: 7, minute: 0 }, false), { hour: 7, minute: 0 }, "already 오전");
});

test("any hour and any minute of the day can be reached with the picker's own buttons", () => {
  const moves: Array<(c: Clock) => Clock> = [
    (c) => stepHour(c, 1), (c) => stepHour(c, -1), (c) => stepMinute(c, 1), (c) => stepMinute(c, -1), (c) => stepMinute(c, 5), (c) => stepMinute(c, -5),
    (c) => setPeriod(c, true), (c) => setPeriod(c, false),
  ];
  const key = (c: Clock) => c.hour * 60 + c.minute;
  const seen = new Set<number>([key(DEFAULT_CLOCK)]);
  const todo: Clock[] = [DEFAULT_CLOCK];
  while (todo.length) {
    const c = todo.pop()!;
    for (const move of moves) {
      const n = move(c);
      assert.ok(Number.isInteger(n.hour) && n.hour >= 0 && n.hour <= 23 && Number.isInteger(n.minute) && n.minute >= 0 && n.minute <= 59, `valid time ${JSON.stringify(n)}`);
      if (!seen.has(key(n))) { seen.add(key(n)); todo.push(n); }
    }
  }
  assert.equal(seen.size, 24 * 60, "all 1440 times are reachable (it used to be six)");
});

test("the time as words: 오후 6시, 오후 6시 30분, 낮 12시, 밤 12시", () => {
  const label = (hour: number, minute = 0) => clockLabel({ hour, minute });
  assert.equal(label(18), "오후 6시");
  assert.equal(label(18, 30), "오후 6시 30분");
  assert.equal(label(8, 5), "오전 8시 5분");
  assert.equal(label(12), "낮 12시");
  assert.equal(label(12, 45), "낮 12시 45분");
  assert.equal(label(0), "밤 12시");
  assert.equal(label(0, 30), "밤 12시 30분");
  assert.equal(label(23, 59), "오후 11시 59분");
  assert.equal(label(13), "오후 1시");
  assert.equal(pad2(5), "05");
  assert.equal(pad2(30), "30");
});

test("the line after a reminder is set: the phone says 매일 …에, the web says it will remind once the time has passed (with the right ending)", () => {
  assert.equal(doneNote("오후 6시", false), "매일 오후 6시에 알려 드릴게요");
  assert.equal(doneNote("오후 6시 30분", false), "매일 오후 6시 30분에 알려 드릴게요");
  assert.equal(doneNote("오후 6시", true), "오후 6시가 지나면 홈에서 알려 드릴게요");
  assert.equal(doneNote("오후 6시 30분", true), "오후 6시 30분이 지나면 홈에서 알려 드릴게요");
});

// ---------- the web's reminder on the home screen ----------
test("the web reminder is due from the chosen minute on, not from the start of the hour", () => {
  const at = (h: number, m: number) => ({ getHours: () => h, getMinutes: () => m });
  assert.equal(remindDue(at(17, 59), { hour: 18, minute: 0 }), false);
  assert.equal(remindDue(at(18, 0), { hour: 18, minute: 0 }), true);
  assert.equal(remindDue(at(18, 29), { hour: 18, minute: 30 }), false, "it used to show 30 minutes early");
  assert.equal(remindDue(at(18, 30), { hour: 18, minute: 30 }), true);
  assert.equal(remindDue(at(23, 59), { hour: 18, minute: 30 }), true);
  assert.equal(remindDue(at(0, 5), { hour: 0, minute: 10 }), false);
  assert.equal(remindDue(at(0, 10), { hour: 0, minute: 10 }), true);
  // a reminder saved before the minute existed
  assert.equal(remindDue(at(17, 59), { hour: 18 }), false);
  assert.equal(remindDue(at(18, 0), { hour: 18 }), true);
});

// ---------- the notification ----------
function standIn(o: { granted?: boolean; accepts?: boolean; getFails?: boolean } = {}) {
  const calls: string[] = [];
  const scheduled: any[] = [];
  const channels: any[] = [];
  const N = {
    cancelScheduledNotificationAsync: async (id: string) => { calls.push(`cancel ${id}`); },
    getPermissionsAsync: async () => { calls.push("get"); if (o.getFails) throw new Error("native"); return { granted: !!o.granted }; },
    requestPermissionsAsync: async () => { calls.push("request"); return { granted: o.accepts !== false }; },
    setNotificationChannelAsync: async (id: string, c: unknown) => { calls.push(`channel ${id}`); channels.push(c); },
    scheduleNotificationAsync: async (r: unknown) => { calls.push("schedule"); scheduled.push(r); return "id"; },
    AndroidImportance: { DEFAULT: 3 },
    SchedulableTriggerInputTypes: { DAILY: "daily" },
  } as unknown as Notif;
  return { N, calls, scheduled, channels };
}

test("the notification is set for the picked hour AND minute (it was always :00)", async () => {
  const t = standIn({ granted: true });
  assert.equal(await scheduleDaily(t.N, "android", true, { hour: 18, minute: 45 }), true);
  assert.equal(t.scheduled.length, 1);
  assert.equal(t.scheduled[0].identifier, REMIND_ID);
  assert.deepEqual(t.scheduled[0].trigger, { type: "daily", hour: 18, minute: 45, channelId: REMIND_CHANNEL });
  assert.deepEqual(t.channels[0], { name: "요리 기록 알림", importance: 3 });
  assert.deepEqual(t.calls, [`cancel ${REMIND_ID}`, "get", `channel ${REMIND_CHANNEL}`, "schedule"], "the old one is cancelled first; a phone that already allowed is not asked again");
});

test("a new time replaces the old notification: same id, cancelled before the new one", async () => {
  const t = standIn({ granted: true });
  await scheduleDaily(t.N, "ios", true, { hour: 7, minute: 5 });
  await scheduleDaily(t.N, "ios", true, { hour: 21, minute: 0 });
  assert.deepEqual(t.scheduled.map((r) => [r.identifier, r.trigger.hour, r.trigger.minute]), [[REMIND_ID, 7, 5], [REMIND_ID, 21, 0]]);
  assert.deepEqual(t.calls.filter((c) => c.startsWith("cancel")), [`cancel ${REMIND_ID}`, `cancel ${REMIND_ID}`]);
  assert.equal(t.calls.includes("request"), false, "no permission question when the phone has already allowed");
});

test("the permission is asked for when the phone has not answered; accepted → set, refused → not set and no notification", async () => {
  const yes = standIn({ granted: false, accepts: true });
  assert.equal(await scheduleDaily(yes.N, "android", true, { hour: 9, minute: 0 }), true);
  assert.deepEqual(yes.calls, [`cancel ${REMIND_ID}`, "get", "request", `channel ${REMIND_CHANNEL}`, "schedule"]);
  const no = standIn({ granted: false, accepts: false });
  assert.equal(await scheduleDaily(no.N, "android", true, { hour: 9, minute: 0 }), false);
  assert.deepEqual(no.calls, [`cancel ${REMIND_ID}`, "get", "request"], "refused: no channel, no notification");
});

test("a phone whose permission read fails is simply asked", async () => {
  const t = standIn({ getFails: true, accepts: true });
  assert.equal(await scheduleDaily(t.N, "ios", true, { hour: 9, minute: 15 }), true);
  assert.ok(t.calls.includes("request"));
  assert.equal(t.scheduled[0].trigger.minute, 15);
});

test("only Android has a channel", async () => {
  const ios = standIn({ granted: true });
  await scheduleDaily(ios.N, "ios", true, { hour: 9, minute: 0 });
  assert.equal(ios.channels.length, 0);
  const android = standIn({ granted: true });
  await scheduleDaily(android.N, "android", true, { hour: 9, minute: 0 });
  assert.equal(android.channels.length, 1);
});

test("turning it off only cancels: no permission question, no new notification", async () => {
  const t = standIn({ granted: false });
  assert.equal(await scheduleDaily(t.N, "android", false, { hour: 18, minute: 0 }), false);
  assert.deepEqual(t.calls, [`cancel ${REMIND_ID}`]);
});

test("where the notification module could not be loaded nothing is set", async () => {
  assert.equal(await scheduleDaily(null, "android", true, { hour: 18, minute: 0 }), false);
});

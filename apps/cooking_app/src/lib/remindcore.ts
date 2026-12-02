// The daily reminder's time and its scheduling, without React or any device module of its own, so it is unit tested (tests/remindcore.test.ts).
// S15P31E109-909 (팀원 QA 11/17: "알림 시간이 몇 개뿐이에요"): the time was one of six whole hours; it is any hour and minute now. The settings screen and
// the home bell sheet use these rules, components/RemindTime.tsx draws the picker and lib/remindflow.ts keeps the switch from stalling.
// Only the *type* of expo-notifications is named here: lib/remind.ts loads the module itself (lazily, see there) and hands it to scheduleDaily.

export type Clock = { hour: number; minute: number };   // 24-hour clock, whole numbers: hour 0–23, minute 0–59
export type Remind = Clock & { on: boolean };

/** what the app has always started with: 오후 6시 */
export const DEFAULT_CLOCK: Clock = { hour: 18, minute: 0 };

const whole = (v: unknown, lo: number, hi: number, fallback: number): number => {
  const n = typeof v === "number" ? v : typeof v === "string" && v.trim() !== "" ? Number(v) : NaN;
  return Number.isInteger(n) && n >= lo && n <= hi ? n : fallback;
};

/**
 * The reminder as the app saved it → one that is safe to use. Data saved before this change has no minute (it means :00), and a value that is
 * not a whole number in range (a hand-edited or damaged save) falls back instead of reaching the notification call.
 */
export function normalizeRemind(r: { on?: unknown; hour?: unknown; minute?: unknown } | null | undefined): Remind {
  return { on: r?.on === true, hour: whole(r?.hour, 0, 23, DEFAULT_CLOCK.hour), minute: whole(r?.minute, 0, 59, 0) };
}

export const sameRemind = (a: Remind, b: Remind): boolean => a.on === b.on && a.hour === b.hour && a.minute === b.minute;

// ---------- the 12-hour face the picker shows ----------
export const isPm = (hour: number): boolean => hour >= 12;
/** 1–12 (0시 and 12시 both show 12) */
export const hour12 = (hour: number): number => hour % 12 || 12;
/** a 12-hour face and 오전/오후 → the 24-hour hour (12 오전 = 0, 12 오후 = 12) */
export const to24 = (h12: number, pm: boolean): number => (h12 % 12) + (pm ? 12 : 0);
export const pad2 = (n: number): string => String(n).padStart(2, "0");

/** the hour goes round 1…12 inside the same 오전/오후, like a clock's hour wheel; 오전/오후 is its own switch */
export function stepHour(c: Clock, delta: number): Clock {
  const h12 = ((((hour12(c.hour) - 1 + delta) % 12) + 12) % 12) + 1;
  return { hour: to24(h12, isPm(c.hour)), minute: c.minute };
}
/** the minutes go round 0…59 and do not carry into the hour (the hour has its own buttons) */
export function stepMinute(c: Clock, delta: number): Clock {
  return { hour: c.hour, minute: (((c.minute + delta) % 60) + 60) % 60 };
}
/** 오전 ↔ 오후 with the same hour face and minute: 6:30 오전 ↔ 6:30 오후 */
export function setPeriod(c: Clock, pm: boolean): Clock {
  return { hour: to24(hour12(c.hour), pm), minute: c.minute };
}

/** "오후 6시", "오후 6시 30분"; noon is "낮 12시" and midnight "밤 12시" (오전 12시 / 오후 12시 are read both ways) */
export function clockLabel(c: Clock): string {
  const part = c.hour === 12 ? "낮" : c.hour === 0 ? "밤" : isPm(c.hour) ? "오후" : "오전";
  return `${part} ${hour12(c.hour)}시${c.minute ? ` ${c.minute}분` : ""}`;
}

/** the web cannot ring: the home screen reminds once the chosen time has passed (-388). now = a Date; a saved reminder without minute means :00 */
export function remindDue(now: { getHours(): number; getMinutes(): number }, r: { hour?: unknown; minute?: unknown }): boolean {
  const at = normalizeRemind({ on: true, hour: r.hour, minute: r.minute });
  return now.getHours() * 60 + now.getMinutes() >= at.hour * 60 + at.minute;
}

// ---------- what the screen says ----------
export const REMIND_OFF = "알림을 껐어요";
export const REMIND_DENIED = "휴대폰 설정에서 알림을 허용해 주세요";
export const REMIND_FAILED = "알림을 켜지 못했어요. 잠시 뒤 다시 해 주세요";
/** the line after a reminder was set. clockText ends in 시 or 분: the web's "…가/이 지나면" takes the right ending */
export const doneNote = (clockText: string, inApp: boolean): string =>
  inApp ? `${clockText}${/분$/.test(clockText) ? "이" : "가"} 지나면 홈에서 알려 드릴게요` : `매일 ${clockText}에 알려 드릴게요`;

// ---------- the notification ----------
type NotifModule = typeof import("expo-notifications");
/** the part of expo-notifications that scheduling uses (tests hand in a stand-in) */
export type Notif = Pick<NotifModule, "cancelScheduledNotificationAsync" | "getPermissionsAsync" | "requestPermissionsAsync" | "setNotificationChannelAsync" | "scheduleNotificationAsync" | "AndroidImportance" | "SchedulableTriggerInputTypes">;

export const REMIND_ID = "daily-cooking-reminder";
export const REMIND_CHANNEL = "reminder";

/**
 * true when the reminder is now scheduled for at.hour:at.minute every day. Always cancels the old one first, so a new time replaces it. `N` is
 * null where the module could not be loaded. The permission is asked for only when the phone has not already answered: moving the time must
 * not walk through the permission call again (it was the slowest step of every change).
 */
export async function scheduleDaily(N: Notif | null, os: string, on: boolean, at: Clock): Promise<boolean> {
  if (!N) return false;
  await N.cancelScheduledNotificationAsync(REMIND_ID).catch(() => {});
  if (!on) return false;
  const have = await N.getPermissionsAsync().catch(() => null);
  const perm = have?.granted ? have : await N.requestPermissionsAsync();
  if (!perm.granted) return false;
  if (os === "android") {
    await N.setNotificationChannelAsync(REMIND_CHANNEL, { name: "요리 기록 알림", importance: N.AndroidImportance.DEFAULT });
  }
  await N.scheduleNotificationAsync({
    identifier: REMIND_ID,
    content: { title: "오늘 요리도 기록해 볼까요?", body: "찍어 두면 레시피 카드가 만들어져요." },
    trigger: { type: N.SchedulableTriggerInputTypes.DAILY, hour: at.hour, minute: at.minute, channelId: REMIND_CHANNEL },
  });
  return true;
}

// Daily "record today's cooking" reminder on the phone (expo-notifications, local only; nothing goes to a server).
// The web build has no scheduled notifications, so reminders are phone-only.
// Loaded lazily: an Expo Go older than the package lacks one of its native modules and the import throws
// at startup, so a failed load only turns reminders off instead of stopping the whole app.
import { Platform } from "react-native";
import { doneNote, REMIND_ID, scheduleDaily } from "./remindcore";

// S15P31E109-909: the time (any hour and minute), the rules of the picker and the scheduling itself are in remindcore.ts, which has no device module and is unit tested
export { remindDue } from "./remindcore";

type N = typeof import("expo-notifications");
let Notifications = null as unknown as N;
if (Platform.OS !== "web") {
  try { Notifications = require("expo-notifications"); } catch { /* reminders stay off */ }
}

export const remindSupported = !!Notifications;
// S15P31E109-388 (진미리: the switch did nothing on the web): the web cannot ring at a set time, so there the reminder is
// kept as a choice and shown on the home screen when the app is opened after that hour with nothing recorded that day.
export const remindInApp = !remindSupported && Platform.OS === "web";
export const canRemind = remindSupported || remindInApp;
export const remindNote = remindSupported ? "매일 정한 시간에 알려 드려요." : remindInApp ? "정한 시간이 지나 앱을 열면 홈에서 알려 드려요." : "이 버전에서는 알림을 지원하지 않아요.";
/** the line after a reminder was set; clockText is the time as words ("오후 6시 30분") */
export const remindDone = (clockText: string) => doneNote(clockText, remindInApp);

if (remindSupported) {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: false, shouldSetBadge: false }),
  });
}

// S15P31E109-922: the daily reminder is gone from the app (no switch in 설정, no bell on 홈). A phone that had it on still has the
// notification scheduled by an older version: it is cancelled once at every start (cancelling one that is not there does nothing).
export function stopDailyReminder(): void {
  if (remindSupported) Notifications.cancelScheduledNotificationAsync(REMIND_ID).catch(() => {});
}

// true when the reminder is now scheduled for hour:minute every day (minute is :00 when not given, as saved reminders from before have it)
export async function setReminder(on: boolean, hour: number, minute = 0): Promise<boolean> {
  if (remindInApp) return on;
  if (!remindSupported) return false;
  return scheduleDaily(Notifications, Platform.OS, on, { hour, minute });
}

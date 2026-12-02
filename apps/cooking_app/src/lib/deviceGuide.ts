// S15P31E109-863 (B안, 기기별 안내): which notice the web app shows on top, decided without React so it is unit tested
// (tests/deviceGuide.test.ts). Recording, uploading in the background and the analysis-done notice only work in the phone app,
// so a PC visitor is told to open this page on a phone (QR) and an Android browser visitor is offered the app.
// iPhone/iPad use the web app as their real path (S15P31E109-804), so they get nothing; the installed app never calls this.
// A user agent alone is never trusted for "PC": the window must be wide AND the main pointer a mouse with no touch screen.

import { RAIL_MIN } from "./tabcore";

export type GuideKind = "pc" | "android" | null;
export type GuideEnv = {
  ua: string;
  maxTouchPoints: number;
  finePointer: boolean;   // matchMedia("(pointer: fine)")
  hover: boolean;         // matchMedia("(hover: hover)")
  width: number;          // CSS px of the window
};

export const APK_URL = "/app/recipick.apk";
export const DISMISS_KEY: Record<"pc" | "android", string> = {
  pc: "cooking-device-guide:pc:closed",
  android: "cooking-device-guide:android:closed",
};

/** iPhone, iPod, iPad — also an iPad in desktop mode, which reports itself as a Mac but has a touch screen */
export const isAppleMobile = (ua: string, maxTouchPoints: number) =>
  /iPhone|iPad|iPod/i.test(ua) || (/Macintosh/i.test(ua) && maxTouchPoints > 1);

export function guideKind(env: GuideEnv): GuideKind {
  if (isAppleMobile(env.ua, env.maxTouchPoints)) return null;
  if (/Android/i.test(env.ua)) return "android";
  if (env.width >= RAIL_MIN && env.finePointer && env.hover && env.maxTouchPoints === 0) return "pc";
  return null;
}

// S15P31E109-888 (QA 11/16: the notice about the screen going off is unnecessary): the Android notice says what the app does with the screen off, which
// only matters while something is going up. It was drawn above every screen all day; now it shows while a video is really being sent (an automatic
// split is running) and is gone otherwise. The PC notice (open this page on a phone) is a different message and stays as it was.
export function showGuide(kind: GuideKind, sending: boolean): boolean {
  return kind === "pc" || (kind === "android" && sending);
}

/** the address the phone should open: this page without its query or hash (a sign-in link can carry a one-time token there) */
export function phoneAddress(origin: string, pathname: string): string {
  return origin + pathname;
}

type Store = { getItem(k: string): string | null; setItem(k: string, v: string): void } | undefined;
/** whether this device closed the notice before; storage that is blocked or missing just means "not closed" */
export function wasClosed(store: Store, kind: "pc" | "android"): boolean {
  try { return store?.getItem(DISMISS_KEY[kind]) === "1"; } catch { return false; }
}
export function rememberClosed(store: Store, kind: "pc" | "android"): void {
  try { store?.setItem(DISMISS_KEY[kind], "1"); } catch { /* private mode or storage off: it shows again next visit */ }
}

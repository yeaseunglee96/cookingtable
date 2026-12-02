// S15P31E109-941: what the web app can do about the "분석이 끝났어요" notice, without touching the browser (tests run in node).
// An iPhone gets Web Push only in a web app opened from the Home Screen (iOS 16.4+), never in a Safari tab.

export type WebEnv = {
  ios: boolean;          // iPhone/iPad, including an iPad that says it is a Mac
  standalone: boolean;   // opened from the Home Screen icon
  push: boolean;         // serviceWorker + PushManager + Notification exist here
  permission: "default" | "granted" | "denied";
};

/** what the card shows:
 *  hidden            — the server sends no web notices, or this browser cannot get them at all
 *  home_screen_first — an iPhone in Safari: add to the Home Screen, open it from there, send from there
 *  ask               — it can ask now (button "완료 알림 켜기")
 *  on                — permission given; the subscription is kept fresh on every opening
 *  blocked           — the person said no; only the phone's settings can undo it */
export type WebPushView = "hidden" | "home_screen_first" | "ask" | "on" | "blocked";

export function webPushView(env: WebEnv, serverOn: boolean): WebPushView {
  if (!serverOn) return "hidden";
  if (env.ios && !env.standalone) return "home_screen_first";
  if (!env.push) return "hidden";
  if (env.permission === "denied") return "blocked";
  if (env.permission === "granted") return "on";
  return "ask";
}

export function isIos(userAgent: string, maxTouchPoints: number): boolean {
  return /iPhone|iPad|iPod/.test(userAgent) || (/Macintosh/.test(userAgent) && maxTouchPoints > 1);
}

export function base64UrlToBytes(value: string): Uint8Array {
  const b64 = value.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (value.length % 4)) % 4);
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

export function bytesToBase64Url(bytes: ArrayBuffer | Uint8Array | null | undefined): string {
  if (!bytes) return "";
  const view = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  let bin = "";
  for (let i = 0; i < view.length; i++) bin += String.fromCharCode(view[i]);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

/** the body the request service expects for a browser (AnalysisNotificationApi.Device, platform "web"); null when the subscription is incomplete */
export function webDeviceBody(sub: { endpoint?: string; keys?: Record<string, string | undefined> } | null | undefined):
  { platform: "web"; web_push: { endpoint: string; keys: { p256dh: string; auth: string } } } | null {
  const endpoint = sub?.endpoint, p256dh = sub?.keys?.p256dh, auth = sub?.keys?.auth;
  if (!endpoint || !p256dh || !auth) return null;
  return { platform: "web", web_push: { endpoint, keys: { p256dh, auth } } };
}

// Login with the team login service (진미리 services/auth-service, S15P31E109-284) for the web app (/app/, same origin).
//   GET  /api/auth/oauth2/authorization/kakao?return_to=/app/...  -> Kakao -> back to /app/... (or /app/?login=failed)
//   POST /api/auth/token/refresh   refresh token in the HttpOnly cookie robotable_rt -> {access_token, expires_in}
//   POST /api/auth/logout
// The refresh cookie is never visible to page scripts. Phone apps use auth.native.ts (deep link + PKCE, S15P31E109-318).
import { Platform } from "react-native";
import { abortAfter, REFRESH_WAIT_MS, tokenKeeper } from "./authcore";
import { finished, LOGOUT_WAIT_MS, RETRY_MS, type LogoutResult } from "./logoutcore";

export const loginSupported = Platform.OS === "web";
const root = () => `${location.origin}/api/auth`;

// The refresh cookie is HttpOnly, so the page cannot see whether it exists. A flag in localStorage remembers that this
// browser started a login or refreshed successfully; without it, there is nothing to refresh (S15P31E109-346: every page
// of a visitor who never logged in logged a 401 from /token/refresh).
const HINT = "recipick-web-login";
const hint = {
  get: () => { try { return localStorage.getItem(HINT) === "1"; } catch { return true; } },
  set: (on: boolean) => { try { if (on) localStorage.setItem(HINT, "1"); else localStorage.removeItem(HINT); } catch { /* storage off */ } },
};
// S15P31E109-766 (QA C-14): a logout that could not reach the server leaves the HttpOnly refresh cookie in this browser, a login that is
// still live on the server. This flag says the server is still to be told; the cookie goes with that request when the page is online.
const PENDING = "recipick-web-logout-pending";
const pendingLogout = {
  get: () => { try { return localStorage.getItem(PENDING) === "1"; } catch { return false; } },
  set: (on: boolean) => { try { if (on) localStorage.setItem(PENDING, "1"); else localStorage.removeItem(PENDING); } catch { /* storage off */ } },
};
let seed: { access_token: string; expires_in: number } | null = null;
const keeper = tokenKeeper(async () => {
  if (seed) { const current = seed; seed = null; return current; }
  if (!loginSupported || !hint.get()) return null;
  // S15P31E109-733: cut when no answer comes within REFRESH_WAIT_MS, so one stuck refresh cannot hold every request that needs a token (authcore.ts)
  const r = await abortAfter(REFRESH_WAIT_MS, (signal) => fetch(`${root()}/token/refresh`, { method: "POST", credentials: "same-origin", signal }));
  if (r.status === 401) { hint.set(false); return null; }
  if (!r.ok) throw new Error(`로그인 서버 오류(${r.status})`);
  return r.json();
});

// the access token for Authorization: Bearer, or null when not logged in (or the login server cannot be reached)
export async function accessToken(): Promise<string | null> {
  try { return await keeper.token(); } catch { return null; }
}

// true while this browser holds a login. accessToken() is null offline too (the token cannot be renewed without a connection), so only
// this tells "signed in, offline" from "logged out" (S15P31E109-715). The cookie itself is not visible: the flag above says so.
export async function hasLogin(): Promise<boolean> {
  return loginSupported && hint.get();
}

// a service answered 401: the token may have been revoked; try one shared refresh
export async function renewAfter401(): Promise<string | null> {
  keeper.forget();
  try { return await keeper.renew(); } catch { return null; }
}

// S15P31E109-935: the app has no email login or sign-up any more (Kakao and Google only). The links in verification and reset mail
// still land on app/email-action.tsx, which finishes them here.
export async function emailComplete(action: "verify" | "reset", token: string, password: string): Promise<boolean> {
  const r = await fetch(`${root()}/email/${action}`, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token, password }) });
  return r.status === 204;
}

// leaves the page for Kakao/Google; resolves false because the page is replaced (phones resolve true when logged in)
export async function login(provider: "kakao" | "google" = "kakao", to?: string): Promise<boolean> {
  const back = to ?? (location.pathname.startsWith("/app/") ? location.pathname : "/app/");
  await beforeLogin();
  hint.set(true);
  location.assign(`${root()}/oauth2/authorization/${provider}?return_to=${encodeURIComponent(back)}`);
  return false;
}

// Logs out in this browser at once, then ends the login on the server. "later" when the server could not be told now (S15P31E109-766):
// the failure used to be ignored, so the refresh cookie stayed a live login while the screen said "로그아웃했어요".
export async function logout(): Promise<LogoutResult> {
  hint.set(false);
  keeper.forget();
  const done = finished(await sendLogout());
  pendingLogout.set(!done);
  if (!done) laterAgain();
  return done ? "done" : "later";
}

// ---------- a logout still to reach the server (S15P31E109-766) ----------
// POST /logout with this browser's refresh cookie: the HTTP status, 0 when no answer came within LOGOUT_WAIT_MS
async function sendLogout(): Promise<number> {
  try { return (await abortAfter(LOGOUT_WAIT_MS, (signal) => fetch(`${root()}/logout`, { method: "POST", credentials: "same-origin", signal }))).status; }
  catch { return 0; }
}
let round: Promise<void> | null = null;
let retry: ReturnType<typeof setTimeout> | null = null;
function laterAgain() {
  if (!retry) retry = setTimeout(() => { retry = null; void finishLogouts(); }, RETRY_MS);
}
/** sends the logout this browser could not send before: when the page opens, comes back into view or goes online, and every RETRY_MS
 *  while it is left. A login started after it (the hint is set again) owns the cookie now, so then nothing is sent. */
export function finishLogouts(): Promise<void> {
  if (!round) {
    round = (async () => {
      if (!loginSupported || !pendingLogout.get() || hint.get()) return;
      if (finished(await sendLogout())) pendingLogout.set(false); else laterAgain();
    })().finally(() => { round = null; });
  }
  return round;
}
// a new login replaces the refresh cookie, and the old login could not be ended after that: end it first if it is still to be ended
async function beforeLogin() {
  if (pendingLogout.get() && !hint.get()) await finishLogouts();
}
if (loginSupported && typeof window !== "undefined" && typeof document !== "undefined") {
  void finishLogouts();
  window.addEventListener("online", () => { void finishLogouts(); });
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") void finishLogouts(); });
}

// 계정 삭제 (S15P31E109-365, 진미리 !280): also removes this person's Kakao/Naver/Google links and every device login on the login
// service, so logging in again starts a new user. Until that API is on the server (404/405) it falls back to logging out.
export async function deleteLogin() {
  hint.set(false);
  keeper.forget();
  const r = await fetch(`${root()}/me`, { method: "DELETE", credentials: "same-origin" }).catch(() => null);
  if (!r || r.status === 404 || r.status === 405) await fetch(`${root()}/logout`, { method: "POST", credentials: "same-origin" }).catch(() => {});
}

// "?login=failed" after coming back from Kakao
export const loginFailed = () => loginSupported && new URLSearchParams(location.search).get("login") === "failed";

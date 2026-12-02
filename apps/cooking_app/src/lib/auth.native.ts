// Phone-app login with the team login service (진미리 auth-service, deep link + PKCE, S15P31E109-318).
//   browser  GET  /api/auth/oauth2/authorization/{kakao|google}?app_redirect=cooking-record://auth&app_challenge=<S256>
//   back to  cooking-record://auth?code=...   (one-time, 60 s)   or ?error=login_failed
//   POST /api/auth/app/token      {code, code_verifier}  -> {access_token, expires_in, refresh_token}
//   POST /api/auth/token/refresh  {refresh_token}        -> new tokens (the refresh token rotates)
//   POST /api/auth/logout         {refresh_token}
// The refresh token lives only in the phone's secure storage (SecureStore); the access token only in memory.
// Same exports as auth.ts (the web version), so screens do not care which one they get.
import * as Crypto from "expo-crypto";
import * as SecureStore from "expo-secure-store";
import * as WebBrowser from "expo-web-browser";
import { AppState } from "react-native";
import { clearAuthLink, takeAuthLink } from "./authlink";
import { abortAfter, REFRESH_WAIT_MS, tokenKeeper, waitButKeep, type Fresh } from "./authcore";
import { addPending, finishAll, finished, LOGOUT_WAIT_MS, RETRY_MS, stillPending, type LogoutResult } from "./logoutcore";

export const loginSupported = true;
const ROOT = "https://k15e109.p.ssafy.io/api/auth";
const BACK = "cooking-record://auth";
const RT = "recipick-refresh-token";
const PENDING = "recipick-logout-pending";   // S15P31E109-766: refresh tokens whose server logout is still to be sent (secure storage only)

type Tokens = Fresh & { refresh_token?: string };
let seed: Fresh | null = null;   // the tokens from a login that just finished, handed to the keeper once

async function post(path: string, body: object): Promise<Tokens | null> {
  // S15P31E109-733: cut when no answer comes within REFRESH_WAIT_MS (the phone's fetch has no time limit; authcore.ts says why it matters here)
  const r = await abortAfter(REFRESH_WAIT_MS, (signal) => fetch(`${ROOT}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal }));
  if (r.status === 400 || r.status === 401) return null;
  if (!r.ok) throw new Error(`로그인 서버 오류(${r.status})`);
  return r.json();
}
async function keep(t: Tokens | null): Promise<Fresh | null> {
  if (!t) { await SecureStore.deleteItemAsync(RT).catch(() => {}); return null; }
  if (t.refresh_token) await SecureStore.setItemAsync(RT, t.refresh_token);
  return { access_token: t.access_token, expires_in: t.expires_in };
}

let lateRefresh: Promise<void> | null = null;   // -881: a refresh that ran past REFRESH_WAIT_MS and may still store a rotated token
const LATE_WAIT_MS = 60_000;

const keeper = tokenKeeper(async () => {
  if (seed) { const s = seed; seed = null; return s; }
  if (lateRefresh) await Promise.race([lateRefresh, new Promise((r) => setTimeout(r, LATE_WAIT_MS))]);
  const rt = await SecureStore.getItemAsync(RT).catch(() => null);
  if (!rt) return null;
  // -881: the refresh is not aborted; a late answer still stores the rotated token, so the next refresh does not send a retired one
  const run = waitButKeep(REFRESH_WAIT_MS, () => refreshOnce(rt), async (late) => {
    if (late?.refresh_token && (await SecureStore.getItemAsync(RT).catch(() => null)) === rt) await SecureStore.setItemAsync(RT, late.refresh_token);
  });
  const mine = run.settled.finally(() => { if (lateRefresh === mine) lateRefresh = null; });
  lateRefresh = mine;
  const t = await run.answer;
  if (!t) {
    // only forget the login when the token the server refused is still the one stored (a newer login may have replaced it meanwhile)
    if ((await SecureStore.getItemAsync(RT).catch(() => null)) === rt) await SecureStore.deleteItemAsync(RT).catch(() => {});
    return null;
  }
  return keep(t);
});
async function refreshOnce(rt: string): Promise<Tokens | null> {
  const r = await fetch(`${ROOT}/token/refresh`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: rt }) });
  if (r.status === 400 || r.status === 401) return null;
  if (!r.ok) throw new Error(`로그인 서버 오류(${r.status})`);
  return r.json();
}

export async function accessToken(): Promise<string | null> {
  try { return await keeper.token(); } catch { return null; }
}
export async function renewAfter401(): Promise<string | null> {
  keeper.forget();
  try { return await keeper.renew(); } catch { return null; }
}

// true while this phone holds a login (the refresh token in secure storage). accessToken() is null offline too (the short token lives in
// memory and cannot be renewed without a connection), so only this tells "signed in, offline" from "logged out" (S15P31E109-715)
export async function hasLogin(): Promise<boolean> {
  return !!(await SecureStore.getItemAsync(RT).catch(() => null));
}

const b64url = (b64: string) => b64.replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
let failed = false;

// opens Kakao/Google in an in-app browser and comes back with a one-time code; true when logged in
export async function login(provider: "kakao" | "google" = "kakao", _to?: string): Promise<boolean> {
  void finishLogouts();   // -766: the last person's offline logout reaches the server before (or while) the next one logs in
  failed = false;
  const bytes = Crypto.getRandomBytes(32);
  const verifier = b64url(btoa(String.fromCharCode(...bytes)));
  const challenge = b64url(await Crypto.digestStringAsync(Crypto.CryptoDigestAlgorithm.SHA256, verifier, { encoding: Crypto.CryptoEncoding.BASE64 }));
  const url = `${ROOT}/oauth2/authorization/${provider}?app_redirect=${encodeURIComponent(BACK)}&app_challenge=${challenge}`;
  clearAuthLink();
  const res = await WebBrowser.openAuthSessionAsync(url, BACK);
  // Google can return through the system as an app link, so the browser reports "dismiss"; use that link (S15P31E109-333)
  const back = res.type === "success" ? res.url : await takeAuthLink(1500);
  if (!back) return false;
  const code = new URL(back).searchParams.get("code");
  if (!code) { failed = true; return false; }
  const fresh = await keep(await post("/app/token", { code, code_verifier: verifier }).catch(() => null));
  if (!fresh) { failed = true; return false; }
  seed = fresh;
  keeper.forget();
  return !!(await accessToken());
}

// S15P31E109-935: the app has no email login or sign-up any more (Kakao and Google only). The links in verification and reset mail
// still land on app/email-action.tsx, which finishes them here.
export async function emailComplete(action: "verify" | "reset", token: string, password: string): Promise<boolean> {
  const r = await fetch(`${ROOT}/email/${action}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token, password }) });
  return r.status === 204;
}

// Logs out on this phone at once, then ends the login on the server. "later" when the server could not be told now (S15P31E109-766, QA C-14):
// in airplane mode the request failed, the failure was ignored and nothing sent it again, so the login stayed live on the server while the
// screen said "로그아웃했어요". The token is now kept in secure storage and sent by finishLogouts() when the phone is online.
export async function logout(): Promise<LogoutResult> {
  // stopping this login's analysis notifications needs the server too; on a network that never answers it waited without end and held the
  // logout with it, so it gets the same time limit. Offline it is not sent again (it needs this login's token, which is gone after this).
  try {
    await abortAfter(LOGOUT_WAIT_MS, async () => {
      const { revokeAnalysisNotifications, clearAnalysisNoticeResponse } = await import("./analysisNotifications");
      await revokeAnalysisNotifications(); await clearAnalysisNoticeResponse();
    });
  } catch { /* no remote notification configured, or no answer in time */ }
  const rt = await SecureStore.getItemAsync(RT).catch(() => null);
  keeper.forget();
  await SecureStore.deleteItemAsync(RT).catch(() => {});
  if (!rt) return "done";
  if (finished(await sendLogout(rt))) return "done";
  await editPending((list) => addPending(list, rt));
  laterAgain();
  return "later";
}

// ---------- logouts still to reach the server (S15P31E109-766) ----------
// POST /logout for one refresh token: its HTTP status, 0 when no answer came within LOGOUT_WAIT_MS (the phone's fetch has no limit of its own, authcore.ts)
async function sendLogout(rt: string): Promise<number> {
  try {
    const r = await abortAfter(LOGOUT_WAIT_MS, (signal) => fetch(`${ROOT}/logout`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: rt }), signal }));
    return r.status;
  } catch { return 0; }
}
async function pendingLogouts(): Promise<string[]> {
  try {
    const kept: unknown = JSON.parse((await SecureStore.getItemAsync(PENDING)) ?? "[]");
    return Array.isArray(kept) ? kept.filter((t): t is string => typeof t === "string" && t.length > 0) : [];
  } catch { return []; }
}
// one change to the kept list at a time: a logout can add a token while a round of sending is taking finished ones out
let editing: Promise<unknown> = Promise.resolve();
function editPending(change: (list: string[]) => string[]): Promise<void> {
  const next = editing.then(async () => {
    const list = change(await pendingLogouts());
    if (list.length) await SecureStore.setItemAsync(PENDING, JSON.stringify(list));
    else await SecureStore.deleteItemAsync(PENDING);
  }).catch(() => { /* kept as it was: tried again next time */ });
  editing = next;
  return next;
}

let round: Promise<void> | null = null;
let retry: ReturnType<typeof setTimeout> | null = null;
function laterAgain() {
  if (!retry) retry = setTimeout(() => { retry = null; void finishLogouts(); }, RETRY_MS);
}
/** sends the logouts this phone could not send before. Runs when the app starts, when it comes back to the screen, when a login starts
 *  and every RETRY_MS while some are left. The login service answers 204 for any token, so sending one again is harmless. */
export function finishLogouts(): Promise<void> {
  if (!round) {
    round = (async () => {
      const list = await pendingLogouts();
      if (!list.length) return;
      const { done, left } = await finishAll(list, sendLogout);
      if (done.length) await editPending((now) => stillPending(now, done));
      if (left.length) laterAgain();
    })().finally(() => { round = null; });
  }
  return round;
}
void finishLogouts();
AppState.addEventListener("change", (state) => { if (state === "active") void finishLogouts(); });

// 계정 삭제 (S15P31E109-365, 진미리 !280): removes the Kakao/Naver/Google links and every device login; until the API is on
// the server (404/405) it falls back to logging out
export async function deleteLogin() {
  try { const { revokeAnalysisNotifications,clearAnalysisNoticeResponse }=await import("./analysisNotifications"); await revokeAnalysisNotifications(); await clearAnalysisNoticeResponse(); } catch { /* no remote notification configured */ }
  const rt = await SecureStore.getItemAsync(RT).catch(() => null);
  keeper.forget();
  await SecureStore.deleteItemAsync(RT).catch(() => {});
  if (!rt) return;
  const send = (path: string, method: string) => fetch(`${ROOT}${path}`, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: rt }) }).catch(() => null);
  const r = await send("/me", "DELETE");
  if (!r || r.status === 404 || r.status === 405) await send("/logout", "POST");
}

// the last login came back without a usable code
export const loginFailed = () => failed;

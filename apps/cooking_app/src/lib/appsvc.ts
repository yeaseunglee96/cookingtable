import { RECRUITMENT_EVALUATION_MODE } from "./recruitmentMode";
import { isEvaluationRecord } from "./delivery";
// Client for the team app service (services/app-service, /api/app/v1): records, step edits, consent, missions, ranking.
// Off by default. When it is off or unreachable the app keeps working from the phone's own data (local missions/ranking).
// Logged in (web, S15P31E109-290): the login token goes as Authorization: Bearer and the server takes the user from it.
// Otherwise a test server identifies the user by an X-Owner-Id header (local test servers only).
import AsyncStorage from "@react-native-async-storage/async-storage";
import Constants from "expo-constants";
import { Platform } from "react-native";
import { accessToken, renewAfter401 } from "./auth";
import { noLoginError, retryAfter401 } from "./authcore";
import { createCashCache } from "./cashcache";
import { isRecordDeleted } from "./deleted";
import { refusal, signUp, tempNickname } from "./joincore";
import { draftBody, ratingBody, stepSourceOf, type RatingInput, type RatingStamp } from "./readtrail";
import type { InfoWire } from "./infosync";
import type { Rec } from "./types";
import type { Payout, PayoutMethod, RewardSubmitted, RewardsMe } from "./cashpoints";
import type { AdminBonus, AdminPayout, bonusBody, campaignBody, Evidence, Reconcile, ReviewRow } from "./rewardadmin";
import { parseParticipationRewards, type ParticipationRewards } from "./participationrewards";
import { parseWait, type ServerWait } from "./bgnotice";

export type SvcConfig = { enabled: boolean; base: string; ownerId: string; nickname: string; registered: boolean; accountBinding?: string };
const KEY = "cooking-app-service";

export async function svcConfig(): Promise<SvcConfig> {
  let c: Partial<SvcConfig> = {};
  try { c = JSON.parse((await AsyncStorage.getItem(KEY)) || "{}"); } catch { /* storage blocked */ }
  const shared = { enabled: !!c.enabled, base: c.base || "", ownerId: c.ownerId || "" };
  const token = c.accountBinding ? await accessToken() : null;
  const current = token ? tokenAccount(token) : shared.ownerId ? JSON.stringify(["dev-header", shared.ownerId]) : null;
  // Preserve legacy values on disk, but do not display or reuse unbound or another account's personal data.
  const matches = !!current && c.accountBinding === current;
  return { ...shared, nickname: matches ? c.nickname || "" : "", registered: matches && !!c.registered, ...(matches ? { accountBinding: c.accountBinding } : {}) };
}
export async function saveSvcConfig(c: SvcConfig) {
  try { await AsyncStorage.setItem(KEY, JSON.stringify(c)); } catch { /* storage blocked */ }
}

const root = (c: SvcConfig) => (c.base ? c.base.replace(/\/+$/, "") : Platform.OS === "web" ? `${location.origin}/api/app/v1` : "https://k15e109.p.ssafy.io/api/app/v1");
/** S15P31E109-912: the app service address (…/api/app/v1) the calls go to; the feed turns the media paths it gets into full addresses on the same server */
export const serviceRoot = async (): Promise<string> => root(await svcConfig());

// The backend verifies tokens; here their subject only helps recognize a normal refresh in this local guard.
// Opaque or malformed tokens compare exactly and therefore fail closed on change.
function tokenAccount(token: string | null): string | null {
  if (!token) return null;
  try {
    const parts = token.split(".");
    if (parts.length !== 3) return null;
    const b64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const claims = JSON.parse(atob(b64.padEnd(Math.ceil(b64.length / 4) * 4, "=")));
    return typeof claims.iss === "string" && typeof claims.sub === "string" && claims.sub ? JSON.stringify([claims.iss, claims.sub]) : null;
  } catch { return null; }
}
function sameTokenAccount(a: string | null, b: string | null): boolean {
  if (a === b) return true;
  const owner = tokenAccount(a);
  return owner !== null && owner === tokenAccount(b);
}

let rejoining = false;
// opts.onUpload (-534): how many bytes of a phone upload have left, so the short screen can show a percentage (the web fetch has no such event)
export async function call(path: string, init: RequestInit = {}, c?: SvcConfig, opts: { onUpload?: (sent: number, total: number) => void; raw?: boolean; expectedToken?: string | null } = {}) {
  const cfg = c || (await svcConfig());
  const token = cfg.enabled ? await accessToken() : null;
  if ("expectedToken" in opts && !sameTokenAccount(token, opts.expectedToken ?? null)) throw new Error("계정이 바뀌었어요. 다시 연결해 주세요");
  if (!cfg.enabled || (!token && !cfg.ownerId)) throw noLoginError();
  const headers = (t: string | null): Record<string, string> => ({
    // a FormData body (cafe photos, S15P31E109-391) sets its own multipart content type
    ...(init.body instanceof FormData ? {} : { "Content-Type": "application/json" }), ...(t ? { Authorization: `Bearer ${t}` } : { "X-Owner-Id": cfg.ownerId }), ...((init.headers as Record<string, string>) || {}) });
  // On the phone a FormData with files ({uri, name, type} parts: step photos, the short) goes through React Native's
  // XMLHttpRequest, which reads those local files; the global fetch (Expo's) does not, and the upload never left the
  // phone (S15P31E109-397, found on the device test)
  const send = (t: string | null) => Platform.OS !== "web" && init.body instanceof FormData
    ? xhr(init.method || "POST", root(cfg) + path, headers(t), init.body, opts.onUpload)
    : fetch(root(cfg) + path, { ...init, headers: headers(t) });
  // revoked or just expired: one shared refresh, then once more. S15P31E109-557: when the refresh gives no token the login is
  // gone, so the 401 stands (no retry with an empty X-Owner-Id, no joining again with "Bearer null") and `fresh` is null
  const first = await send(token);
  // A connection attempt must not renew or retry using a different login after its first response.
  if ("expectedToken" in opts && !sameTokenAccount(await accessToken(), opts.expectedToken ?? null)) throw new Error("계정이 바뀌었어요. 다시 연결해 주세요");
  const again = await retryAfter401(first, token, async () => {
    const fresh = await renewAfter401();
    if ("expectedToken" in opts && !sameTokenAccount(fresh, opts.expectedToken ?? null)) throw new Error("계정이 바뀌었어요. 다시 연결해 주세요");
    return fresh;
  }, send);
  let r = again.res;
  const fresh = again.token;
  // still 401 with a fresh token: this login has no account on the server (another login method, or the account was
  // deleted). The app thought it was registered and every server screen stayed empty; join again once and retry.
  if (r.status === 401 && fresh && cfg.registered && path !== "/users" && !rejoining) {
    rejoining = true;
    try {
      // -690: the nickname kept on this phone may be the previous login's; signUp picks a new one when the server says it is taken
      const post = async (nickname: string) => {
        const j = await fetch(root(cfg) + "/users", { method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${fresh}` }, body: JSON.stringify({ nickname }) });
        if (!j.ok) throw await refusal(j);
      };
      const joined = await signUp(post, cfg.nickname).then(() => true, () => false);   // could not join: the 401 stands
      if (joined) r = await send(fresh);
    } finally { rejoining = false; }
  }
  // -510: the reward API answers a refusal with {"error": "<code>"}; keep the code so the screen can say what to do
  if (!r.ok) throw await refusal(r);
  if (init.method && init.method !== "GET") {
    if (/^\/rewards\/(submissions|payout-method|payouts)$/.test(path)) cashCache.invalidate();
    if (path.startsWith("/records") || path === "/follows") summaryCache.invalidate();
  }
  if (opts.raw) return r;   // -692: the cover picture is bytes, not JSON
  return r.status === 204 ? null : r.json();
}

// -554: the guest reading, without a login. The server knows the guest only by this random device id (kept on the
// phone) and the address nginx sees; it stores keyed hashes of both, never the values.
const GUEST_KEY = "recipick-guest-id";
export async function guestId(): Promise<string> {
  try {
    const have = await AsyncStorage.getItem(GUEST_KEY);
    if (have && /^[A-Za-z0-9-]{16,64}$/.test(have)) return have;
  } catch { /* storage blocked: a new id this time */ }
  const id = `g-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}${Math.random().toString(36).slice(2, 12)}`;
  try { await AsyncStorage.setItem(GUEST_KEY, id); } catch { /* not kept */ }
  return id;
}
/** a guest request to the app service: no login, X-Guest-Id instead. Throws like call() (status, code) */
export async function guestCall(path: string, init: RequestInit = {}) {
  const cfg = await svcConfig();
  const headers: Record<string, string> = { ...(init.body instanceof FormData ? {} : { "Content-Type": "application/json" }), "X-Guest-Id": await guestId() };
  const r = Platform.OS !== "web" && init.body instanceof FormData
    ? await xhr(init.method || "POST", root(cfg) + path, headers, init.body)
    : await fetch(root(cfg) + path, { ...init, headers });
  if (!r.ok) {
    let code: string | undefined;
    try { code = (await r.json())?.error; } catch { /* not JSON */ }
    throw Object.assign(new Error(`앱 서비스 오류(${r.status})`), { status: r.status, code: typeof code === "string" ? code : undefined });
  }
  return r.json();
}

function xhr(method: string, url: string, headers: Record<string, string>, body: FormData, onUpload?: (sent: number, total: number) => void): Promise<{ ok: boolean; status: number; json: () => Promise<any> }> {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open(method, url);
    for (const [k, v] of Object.entries(headers)) x.setRequestHeader(k, v);
    if (onUpload) x.upload.onprogress = (e) => { if (e.lengthComputable) onUpload(e.loaded, e.total); };
    x.timeout = 5 * 60_000;   // a reel waits for Instagram to finish the video
    x.onload = () => resolve({ ok: x.status >= 200 && x.status < 300, status: x.status, json: async () => JSON.parse(x.responseText || "null") });
    x.onerror = () => reject(Object.assign(new Error("network"), { status: 0 }));
    x.ontimeout = () => reject(Object.assign(new Error("timeout"), { status: 0 }));
    x.send(body);
  });
}

let connectGeneration = 0;
let connectSaveTail: Promise<void> = Promise.resolve();

// first connection: create the user. -690 (QA C-06): 409 already_registered goes on; 409 nickname_taken means this login has no
// account yet (after changing accounts on this phone the nickname kept here is the previous login's), so join with a new one
export async function connect(c: SvcConfig): Promise<string> {
  const generation = ++connectGeneration;
  const originalToken = await accessToken();
  const check = async () => {
    if (generation !== connectGeneration || !sameTokenAccount(await accessToken(), originalToken) || generation !== connectGeneration)
      throw new Error("계정이 바뀌었어요. 다시 연결해 주세요");
  };
  await check();
  const request = (path: string, init: RequestInit = {}) => call(path, init, c, { expectedToken: originalToken });
  const post = async (nickname: string) => { await check(); const result = await request("/users", { method: "POST", body: JSON.stringify({ nickname }) }); await check(); return result; };
  await signUp(post, c.nickname);
  await check();
  let me;
  try {
    me = await request("/me");
  } catch (e) {
    // a server without the -690 codes answers a taken nickname with a bare 409, which looks like "already registered";
    // /me then says this login has no account: join once more with a new nickname
    if ((e as { status?: number }).status !== 401) throw e;
    await check();
    await signUp(post, tempNickname());
    await check();
    me = await request("/me");
  }
  // the server keeps the nickname I first registered (409 above when this login already has one): use that one here too,
  // otherwise screens that match "me" by nickname (ranking) would show me twice
  await check();
  const binding = originalToken ? tokenAccount(originalToken) : c.ownerId ? JSON.stringify(["dev-header", c.ownerId]) : null;
  // Unknown identities fail closed when the stored config is read back; never persist the token itself.
  const save = connectSaveTail.then(async () => { await check(); await saveSvcConfig({ ...c, nickname: me.nickname, registered: true, accountBinding: binding ?? "unresolved" }); await check(); });
  connectSaveTail = save.catch(() => {});
  await save;
  return `${me.nickname} · ${me.points.toLocaleString()}점 · 기록 ${me.records}편`;
}

// 기록 되살리기·닉네임·계정 삭제 (S15P31E109-351)
export type ServerStep = { label: string; start_s: number; end_s: number; wrong?: boolean; edited?: boolean; confirmed?: boolean };
// S15P31E109-972: `info` = the recipe info (인분·난이도 …) the server kept for the record (infosync.restoredInfo reads it); missing from a server that is not updated yet
export type ServerRecord = { client_id: string; record_id?: string; dish: string; recorded_on: string; duration_s: number; share_mark: boolean; train: boolean; step_revision: number; steps: ServerStep[]; has_cover?: boolean; evaluation_campaign_id?: string | null; created_at?: string | number; info?: unknown };
// `deleted` (S15P31E109-639): the ids of the records the person deleted on any phone; missing from a server that is not updated yet
export const serverRecords = (): Promise<{ records: ServerRecord[]; deleted?: string[] }> => call("/records");
// 기록 지우기 (S15P31E109-639): tells the server the person deleted this record, so no phone of the account brings it back or keeps it.
// The same id again answers 204 too, and so does an id the server never received. Errors throw like call() (status, code).
export const deleteRecordOnServer = async (clientId: string): Promise<void> => { await call(`/records/${encodeURIComponent(clientId)}`, { method: "DELETE" }); };
export async function rename(nickname: string): Promise<string> {
  const out = await call("/me", { method: "PATCH", body: JSON.stringify({ nickname }) });
  await saveSvcConfig({ ...(await svcConfig()), nickname: out.nickname });
  return out.nickname;
}
// deletes everything the team server keeps about me; this phone's records stay until the person removes them
export async function deleteAccount() {
  await call("/me", { method: "DELETE" });
  await saveSvcConfig({ ...(await svcConfig()), registered: false, nickname: "" });
}
// my points and badge ids on the team server (badges come back to a new phone too, S15P31E109-360)
// -744: and who "me" is, so the phone knows whose score it shows
export const myStanding = async (): Promise<{ user?: string; points: number; badges: string[] }> => { const me = await call("/me"); return { user: typeof me.user_id === "string" ? me.user_id : undefined, points: me.points ?? 0, badges: me.badges ?? [] }; };

// right after logging in (S15P31E109-334): turn the team service on and connect, with a temporary nickname for a new account
// (the server keeps the nickname an existing account already has)
export async function joinAfterLogin(): Promise<string> {
  const c = await svcConfig();
  const nickname = c.nickname.length >= 2 ? c.nickname : tempNickname();
  return connect({ ...c, enabled: true, nickname });
}

export type Awarded = { kind: string; title: string; points: number };

// where the steps came from and on what device (S15P31E109-309 v1 5절). There is no AI result yet: the app makes the split
// itself, so request_id/artifact_id stay null and the analyzer says so. Only model name, OS and app version: nothing that identifies the phone.
// capture is left out until the camera reports its size (fps is not given by Expo at all).
export function stepSource() {
  const model = Platform.OS === "android" ? String((Platform.constants as { Model?: string }).Model ?? "") || null : null;
  const os = Platform.OS === "web" ? "web" : `${Platform.OS} ${Platform.Version}`.slice(0, 20);
  return { analyzer: "app-placeholder", request_id: null, artifact_id: null, device: { model, os, app_version: Constants.expoConfig?.version ?? null } };
}

// a saved record and its confirmed steps; returns what the server newly awarded and the step revision it now has
export async function syncRecord(r: Rec): Promise<{ awarded: Awarded[]; stepRev: number }> {
  const out = await call(`/records/${encodeURIComponent(r.id)}`, {
    method: "PUT",
    body: JSON.stringify({ dish: r.dish, recorded_on: r.date, duration_s: Math.max(0.1, r.duration), share_mark: r.mark, request_id: r.upload?.request_id ?? null }),
  });
  let stepRev = r.stepRev ?? 0;
  const steps = r.steps.map((s) => ({ label: s.label, start_s: s.start, end_s: s.end, wrong: !!s.wrong, edited: !!s.edited, confirmed: !!s.confirmed }));
  // -527: a step save with read_id needs the draft registered first; a failed or unknown reading (404/422) sends without it
  const dropRead = r.readId ? !(await registerDraft(r)) : false;
  const st = await call(`/records/${encodeURIComponent(r.id)}/steps`, { method: "POST", body: JSON.stringify({ base_revision: stepRev, ...stepSource(), ...stepSourceOf(r, dropRead), confirm_mode: r.confirmMode ?? null, steps }) });
  stepRev = st.revision;
  if (!RECRUITMENT_EVALUATION_MODE) await call(`/records/${encodeURIComponent(r.id)}/consent`, { method: "PUT", body: JSON.stringify({ train: r.train }) });
  return { awarded: [...out.awarded, ...st.awarded], stepRev };
}

// S15P31E109-972: the recipe info of a record (infosync.ts), sent after the record itself so that logging in again brings it back. It is NOT a field of the record's
// PUT (that body is checked field by field and an unknown one is a 400), and it adds no step revision. Errors throw like call() (status): 404/405 = a server without this
// call yet, 410 = the record was deleted, 400/413/422 = refused for good (see infosync.infoFailure).
export const putInfo = async (clientId: string, info: InfoWire): Promise<void> => {
  await call(`/records/${encodeURIComponent(clientId)}/info`, { method: "PUT", body: JSON.stringify(info) });
};

// -527: the steps first shown, registered once on the reading (same again → 200, a different one already there → 409, both fine).
// false when the reading cannot take it (404 not mine / gone, 422 failed reading): then the steps go without read_id
export async function registerDraft(r: Rec, expectedToken?: string | null): Promise<boolean> {
  if (!r.readId || !r.firstSteps?.length) return false;
  try { await call(`/reads/${encodeURIComponent(r.readId)}/draft`, { method: "POST", body: JSON.stringify(draftBody(r)) }, undefined, expectedToken === undefined ? {} : { expectedToken }); return true; }
  catch (e) { const s = (e as { status?: number }).status; if (s === 409) return true; if (s === 404 || s === 422) return false; throw e; }
}

// -527: the rating modal calls this (S15P31E109-516 !410). The record must be on the server already (saved and sent).
// Make the stamp once when the person answers (ratingStamp()) and pass the same one on every retry: the same
// client_rating_id is stored once (200 duplicate), a new one would be a second rating
export async function sendRating(r: Rec, input: RatingInput, stamp: RatingStamp, expectedToken?: string | null): Promise<{ rating_id?: string; duplicate?: boolean }> {
  if (r.readId) await registerDraft(r, expectedToken);
  return call(`/records/${encodeURIComponent(r.id)}/ratings`, { method: "POST", body: JSON.stringify(ratingBody(r, input, Constants.expoConfig?.version ?? null, stamp.at, stamp.nonce)) }, undefined, expectedToken === undefined ? {} : { expectedToken });
}

export async function syncConsent(r: Rec, timeoutMs = 10000) {
  // S15P31E109-923: the recruitment evaluation records are used for training too (the server lifted its block)
  if (!isEvaluationRecord(r)) {
    await call(`/records/${encodeURIComponent(r.id)}/consent`, { method: "PUT", body: JSON.stringify({ train: r.train }) });
    return;
  }
  // 평가 동의 철회는 원 계정으로 서버가 수락해야 기기에 반영한다.
  const controller=new AbortController(); let timer: ReturnType<typeof setTimeout> | undefined;
  const check=()=>{if(controller.signal.aborted) throw new Error("서버 연결을 확인해 주세요");};
  try {
    await Promise.race([(async()=>{
      const cfg=await svcConfig(); check();
      const token=await accessToken(); check();
      if(!cfg.enabled || !token) throw new Error("로그인과 서버 연결을 확인해 주세요");
      const request=(path:string,init:RequestInit={})=>fetch(root(cfg)+path,{...init,signal:controller.signal,headers:{"Content-Type":"application/json",Authorization:`Bearer ${token}`}});
      if(r.upload?.ownerId) {
        const me=await request("/me"); check();
        if(!me.ok || (await me.json()).user_id!==r.upload.ownerId) throw new Error("원래 계정으로 다시 확인해 주세요");
      }
      check(); if(await accessToken()!==token) throw new Error("원래 계정으로 다시 확인해 주세요"); check();
      const response=await request(`/records/${encodeURIComponent(r.id)}/consent`,{method:"PUT",body:JSON.stringify({train:false})}); check();
      if(!response.ok) throw new Error("서버에서 동의 철회를 확인하지 못했어요");
    })(),new Promise<never>((_,reject)=>{timer=setTimeout(()=>{controller.abort();reject(new Error("서버 연결을 확인해 주세요"));},timeoutMs);})]);
  } finally { if(timer)clearTimeout(timer); }
}

// 로보터블에 보내기 (S15P31E109-562): tells the server which upload session will hold this record's video, right after the session
// is made and before any piece is sent. From then on a withdrawal (syncConsent train:false) or an account deletion finds the
// video and deletes it. The same session again answers 200; a newer session for the same record replaces the older one.
// Refusals carry .code: record_not_found (the record is not on the server yet), consent_off, upload_not_found,
// video_delivery_off (the server cannot take videos yet), request_service_unreachable / request_service_error.
export type RegisteredVideo = { upload_id: string; state: string; size_bytes: number; sha256: string };
export const registerVideo = (clientId: string, uploadId: string): Promise<RegisteredVideo> =>
  call(`/records/${encodeURIComponent(clientId)}/video`, { method: "PUT", body: JSON.stringify({ upload_id: uploadId }) });

// 대표 사진 (S15P31E109-692): one small JPEG per record, sent after the record itself and downloaded by a phone that restores it. The server
// takes at most 300 KB and checks the first bytes. Errors throw like call() (status): 410 the record was deleted, 413/415/422 refused for good (see cover.ts).
export const putCover = async (clientId: string, jpeg: Uint8Array): Promise<void> => {
  await call(`/records/${encodeURIComponent(clientId)}/cover`, { method: "PUT", headers: { "Content-Type": "image/jpeg" }, body: jpeg as BodyInit });
};
// S15P31E109-938: how many videos are before this record's analysis and when it should end, counted on the app server (AnalysisWaitApi);
// null when it cannot be asked (no login, an older server, no network). The notice then says only that it waits
export async function analysisWait(clientId: string): Promise<ServerWait | null> {
  try { return parseWait(await call(`/analysis/wait?record_id=${encodeURIComponent(clientId)}`)); } catch { return null; }
}
// the JPEG bytes, or null when the server has no cover for this record (404)
export async function getCover(clientId: string): Promise<Uint8Array | null> {
  try {
    const r = (await call(`/records/${encodeURIComponent(clientId)}/cover`, { headers: { Accept: "image/jpeg" } }, undefined, { raw: true })) as Response;
    return new Uint8Array(await r.arrayBuffer());
  } catch (e) {
    if ((e as { status?: number }).status === 404) return null;
    throw e;
  }
}

export type ServerMission = { id: string; title: string; hint: string; goal: number; points: number; my_progress: number; participants: number };
export const serverMissions = (): Promise<ServerMission[]> => cachedSummary("/missions/current");

// change: places moved since last week (+ up, - down, null = new this week); reward: points this place earns when the week ends
export type RankRow = { rank: number; nickname: string; score: number; records?: number; last_on?: string | null; change?: number | null; reward?: number };
export type ServerRanking = { week_start: string; top: RankRow[]; me: RankRow; rewards?: { from: number; to: number; points: number; title: string }[] };
// S15P31E109-889: 친구 기능을 앱에서 뺐다. 친구 순위(scope=friends)와 /friends 요청 코드를 지웠고, 서버의 친구 데이터와 API 는 그대로 둔다.
export const serverRanking = (): Promise<ServerRanking> => cachedSummary("/ranking/weekly?scope=all");
// S15P31E109-901: pull-to-refresh / 다시 불러오기: skip the 15 s memory copy and ask the server again (the answer is kept as usual)
export const serverRankingFresh = (): Promise<ServerRanking> => cachedSummary("/ranking/weekly?scope=all", true);

// 따라 했어요 (S15P31E109-328): tell the server I followed a card, and how many different people followed each one
export const followed = (cardKey: string) => call("/follows", { method: "POST", body: JSON.stringify({ card_key: cardKey }) });
export const followCounts = (): Promise<Record<string, number>> => cachedSummary("/follows/counts");

// 오류 보고: no login needed; never throws (a failing report must not break the screen that failed)
// S15P31E109-537: `more` says which making feature failed, on which record and with which HTTP code, so the admin
// dashboard can group it (the server keeps these since V11; an older server answers 400 and the report is dropped)
export type ErrorMore = { feature?: "short" | "card" | "post" | "read" | "publish"; recordId?: string; status?: number };
export async function reportError(where: string, message: string, more?: ErrorMore) {
  try {
    const c = await svcConfig();
    const extra = more ? { feature: more.feature, record_id: more.recordId?.slice(0, 80), status: more.status } : {};
    await fetch(root(c) + "/client-errors", { method: "POST", headers: { "Content-Type": "application/json" },
      // S15P31E109-968: the version of the build that sends the report (it said "0.4.9" for every build, so a report could not tell which build had the problem)
      body: JSON.stringify({ where: where.slice(0, 40), message: (message || "unknown").slice(0, 300), app_version: Constants.expoConfig?.version ?? null, platform: Platform.OS, ...extra }) });
  } catch { /* offline: drop it */ }
}

// one record for the retry queue: "conflict" when another device already sent newer steps (409), "gone" when the person deleted
// the record on another phone (410 record_deleted, S15P31E109-639); other errors throw
export async function sendForQueue(r: Rec): Promise<{ outcome: "sent" | "conflict" | "gone"; stepRev?: number }> {
  try {
    const { stepRev } = await syncRecord(r);
    return { outcome: "sent", stepRev };
  } catch (e) {
    if ((e as { status?: number }).status === 409) return { outcome: "conflict" };
    if (isRecordDeleted(e)) return { outcome: "gone" };
    throw e;
  }
}

// 포인트 (S15P31E109-484 reward server, shown by the 5060 screens -507 D9/D10): null when the server's rewards are off (503),
// the app service is not connected, or the call fails, so screens simply hide the money parts
// -556 QA: once the server says rewards are off (503 rewards_closed), stop asking for the rest of this session — every
// screen used to send the same failing request — and let the points screen say "준비 중" instead of "check your internet"
let rewardsClosed = false;
let closedAccount: string | null = null;
const cashCache = createCashCache<RewardsMe | null>();
const summaryCache = createCashCache<unknown>();
async function cashIdentity() {
  const cfg = await svcConfig();
  const token = await accessToken();
  const binding = token ? tokenAccount(token) : cfg.ownerId ? JSON.stringify(["dev-header", cfg.ownerId]) : null;
  return { cfg, token, key: cfg.enabled && cfg.registered && binding && binding === cfg.accountBinding ? JSON.stringify([root(cfg), binding]) : null };
}
export async function cashAccountKey(): Promise<string | null> { return (await cashIdentity()).key; }
async function cachedSummary<T>(path: string, force = false): Promise<T> {
  const { cfg, token, key } = await cashIdentity();
  if (!key) return call(path) as Promise<T>;
  if (force) summaryCache.invalidate(JSON.stringify([key, path]));
  return summaryCache.read(JSON.stringify([key, path]), () => call(path, {}, cfg, { expectedToken: token })) as Promise<T>;
}
export const rewardsAreClosed = () => rewardsClosed;
export async function fetchCashPoints(): Promise<RewardsMe | null> {
  const { cfg, token, key } = await cashIdentity();
  if (!key) { closedAccount = null; rewardsClosed = false; return null; }
  if (closedAccount !== key) { closedAccount = key; rewardsClosed = false; }
  if (rewardsClosed) return null;
  try { return await cashCache.read(key, () => call("/rewards/me", {}, cfg, { expectedToken: token }) as Promise<RewardsMe>); }
  catch (e) { if (closedAccount === key && (e as { status?: number }).status === 503) rewardsClosed = true; return null; }
}

// 모집 리워드 진행·지급 (S15P31E109-932): 영상마다 상태(AI 판독 중 → 확인 중 → 받을 예정 → 받음)와 받을 금액. 서버(-930·931)를 다른 사람이 동시에 만들고
// 있어서, 서버가 꺼져 있거나 아직 없거나(404·501) 모양이 다르면 null: 화면은 칩·금액을 조용히 숨긴다(오류 토스트 없음).
// 15초 기억은 /rewards/me와 같은 방식(cashcache.ts): 홈 → 내 요리 → 포인트로 빨리 옮겨 가도 한 번만 묻는다.
const participationCache = createCashCache<ParticipationRewards | null>();
export async function fetchParticipationRewards(): Promise<ParticipationRewards | null> {
  const { cfg, token, key } = await cashIdentity();
  if (!key) return null;
  try {
    return await participationCache.read(key, async () => parseParticipationRewards(await call("/participation/me/rewards", {}, cfg, { expectedToken: token })));
  } catch { return null; }
}

// 리워드 신청 (S15P31E109-510): the server reads the video's hash and length itself and judges the gates; offering the same
// record again answers the first offer, so a double tap is safe. Refusals throw with .code (upload_required, ...).
export const submitReward = (clientId: string): Promise<RewardSubmitted> =>
  call("/rewards/submissions", { method: "POST", body: JSON.stringify({ client_id: clientId }) });
// 받을 계좌: kept encrypted on the server only; changing it starts the operator's account check again. Nothing is stored here.
export const savePayoutMethod = (bank_code: string, account_number: string, holder_name: string): Promise<PayoutMethod> =>
  call("/rewards/payout-method", { method: "PUT", body: JSON.stringify({ bank_code, account_number, holder_name: holder_name.trim() }) });
// 받기: the key is made once per press and reused on a retry, so one press is one payout even if the answer is lost
export const requestPayout = (amount: number, key: string): Promise<Payout> =>
  call("/rewards/payouts", { method: "POST", headers: { "Idempotency-Key": key }, body: JSON.stringify({ amount }) });

// 리워드 운영 (S15P31E109-510, 484 /admin/rewards/*): only a login with the ADMIN role gets answers (others 403).
// isRewardAdmin asks once with a read-only call, so 설정 shows the way in only to operators.
const A = "/admin/rewards";
const post = (path: string, body?: unknown) => call(A + path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
// -550 (모진성 !452): GET /admin/rewards/me answers 200 {operator, rewards_enabled} to operators and 403 to others, also while
// rewards are off. A server from before !452 answers 404 there, so the old read-only check is kept as the fallback.
export async function isRewardAdmin(): Promise<boolean> {
  try { await call(`${A}/me`); return true; }
  catch (e) {
    if ((e as { status?: number }).status !== 404) return false;
    try { await call(`${A}/payouts?state=requested`); return true; } catch { return false; }
  }
}
export const adminReview = (): Promise<ReviewRow[]> => call(`${A}/review`);
export const adminApprove = (id: string): Promise<{ submission_id: string; points: number }> => post(`/submissions/${id}/approve`);
export const adminReject = (id: string, reason: string) => post(`/submissions/${id}/reject`, { reason });
export const adminRevoke = (id: string, reason: string) => post(`/submissions/${id}/revoke`, { reason });
export const adminPayouts = (state: string): Promise<AdminPayout[]> => call(`${A}/payouts?state=${encodeURIComponent(state)}`);
export const adminPayoutState = (id: string, to: "approve" | "cancel") => post(`/payouts/${id}/${to}`);
export const adminVerify = (userId: string, account: boolean, adult: boolean, reason: string): Promise<{ user_id: string; account_verified: boolean; adult_verified: boolean }> =>
  post(`/payout-methods/${userId}/verify`, { account, adult, reason });
export const adminBonuses = (state: string): Promise<AdminBonus[]> => call(`${A}/bonuses?state=${encodeURIComponent(state)}`);
export const adminGrantBonus = (body: ReturnType<typeof bonusBody>) => post("/bonuses", body);
export const adminRevokeBonus = (id: string, reason: string) => post(`/bonuses/${id}/revoke`, { reason });
export const adminEvidence = (userId: string): Promise<Evidence> => call(`${A}/users/${userId}/evidence`);
export const adminCampaign = (body: ReturnType<typeof campaignBody>) => post("/campaigns", body);
export const adminReleaseDue = (): Promise<Record<string, unknown>> => post("/release-due");
export const adminSendApproved = (): Promise<{ sent: number }> => post("/send-approved");
export const adminReconcile = (): Promise<Reconcile> => call(`${A}/reconcile`);

import { RECRUITMENT_EVALUATION_MODE } from "./recruitmentMode";
// Sends consented videos to the team request-service (services/request-service/MEDIA_API.md):
// POST /v1/inputs (multipart file) -> POST /v1/inputs/{id}/finalize -> POST /v1/requests {input_ref} -> GET status.
// Off by default. The password is kept in memory only and never written to records or storage.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { Platform } from "react-native";
import { uploadResumable, type ChunkTransport } from "./chunkcore";
import { httpTransport } from "./chunkhttp";
import { fileSource } from "./chunksource";
import { accessToken, renewAfter401 } from "./auth";
import { retryAfter401 } from "./authcore";
import { registerVideo } from "./appsvc";
import { deliveryMessage, NOT_RESUMABLE, registerFirst, registerWithRecovery, type RecoverCode } from "./delivery";
import { applyCaps, LIMITS, limitIssues, problems } from "./limits";
import { deviceError, limitError } from "./uploadfail";
import { checkLine, uploadLine } from "./uploadprogress";
import { isIntegrityFailure } from "./uploadfail";
import type { Rec, Upload } from "./types";
import { draftBody, stepSourceOf } from "./readtrail";
import { tokenSubject } from "./ratingcore";
import { analysisPointers, requestApi } from "./analysisTransport";
import { reconcilePointer, savePointer, type AnalysisPointer } from "./durableAnalysis";
import { bgTimer, bgWait } from "./bgwait";
import { FIRST_MS, putPiece, runtimeXhr } from "./pieceput";

export { LIMITS, problems } from "./limits";
// 모집 평가 요청은 학습용 전송 설정에서 조회하거나 표시하지 않는다.
export const trainingUploadAllowed = (upload?: Upload) => upload?.purpose !== "evaluation";

export type UploadConfig = { enabled: boolean; base: string; user: string; pass: string };
const KEY = "cooking-app-upload";
let pass = "";

export async function config(): Promise<UploadConfig> {
  let c: Partial<UploadConfig> = {};
  try { c = JSON.parse((await AsyncStorage.getItem(KEY)) || "{}"); } catch { /* storage blocked */ }
  return { enabled: !!c.enabled, base: c.base || "", user: c.user || "", pass };
}
export async function saveConfig(c: UploadConfig) {
  pass = c.pass;
  try { await AsyncStorage.setItem(KEY, JSON.stringify({ enabled: c.enabled, base: c.base.trim(), user: c.user.trim() })); } catch { /* storage blocked */ }
}

// empty base = the same server under /api (the team nginx proxies it); native apps need a full address
const root = (c: UploadConfig) => (c.base ? c.base.replace(/\/+$/, "") : Platform.OS === "web" ? `${location.origin}/api` : "https://k15e109.p.ssafy.io/api");

const MESSAGES: Record<number, string> = {
  401: "계정 또는 비밀번호가 맞지 않아요", 403: "이 계정으로는 올릴 수 없어요", 404: "서버에서 찾을 수 없어요",
  409: "아직 처리 중이거나 이미 다른 내용으로 보낸 영상이에요", 410: "올린 지 오래되어 만료됐어요. 다시 보내 주세요",
  413: "영상이 너무 커요", 415: "MP4 영상만 보낼 수 있어요", 422: "서버가 이 영상을 읽지 못했어요", 429: "서버가 바빠요. 잠시 뒤 다시 시도해 주세요",
  502: "서버(API)가 아직 켜져 있지 않아요", 503: "서버가 잠시 쉬고 있어요",
};
const b64 = (s: string) => (typeof btoa === "function" ? btoa(unescape(encodeURIComponent(s))) : Buffer.from(s).toString("base64"));

// the login token when logged in (request-service prod-jwt, S15P31E109-283); otherwise the local test account
async function authHeader(c: UploadConfig): Promise<Record<string, string>> {
  const t = await accessToken();
  if (t) return { Authorization: `Bearer ${t}` };
  return c.user ? { Authorization: "Basic " + b64(`${c.user}:${c.pass}`) } : {};
}

async function call(path: string, opts: RequestInit = {}) {
  const c = await config();
  if (!c.enabled) throw new Error("서버로 보내기가 꺼져 있어요");
  const headers: Record<string, string> = { ...((opts.headers as Record<string, string>) || {}), ...(await authHeader(c)) };
  let r: Response;
  try { r = await fetch(root(c) + path, { ...opts, headers }); } catch { throw new Error("서버에 연결할 수 없어요"); }
  if (!r.ok) throw new Error(MESSAGES[r.status] || `서버 오류(${r.status})`);
  return r.status === 204 ? null : r.json();
}

// numbered 16 MiB pieces once the server advertises resumable_upload (S15P31E109-281); otherwise one multipart request
let resumable = false;
let chunkMax = 0;

export async function check() {
  const cap = await call("/v1/capabilities");
  resumable = applyCaps(cap);
  chunkMax = Number(cap?.resumable_upload?.chunk_max_bytes) || 0;
  return LIMITS;
}

// a raw fetch with the same address and login, for the piece-by-piece transport (it reads status codes itself)
async function rawCall(path: string, init: RequestInit = {}) {
  const c = await config();
  const headers: Record<string, string> = { ...((init.headers as Record<string, string>) || {}), ...(await authHeader(c)) };
  return fetch(root(c) + path, { ...init, headers });
}

// one recording, start to request; the record keeps only ids and state
export async function send(rec: Rec, uri: string, onStage: (t: string) => void = () => {}): Promise<Upload> {
  if (RECRUITMENT_EVALUATION_MODE) throw new Error("모집 평가 중에는 학습 영상을 보내지 않아요");
  if (resumable) {
    const src = await fileSource(uri);
    const done = await uploadResumable(src, httpTransport(rawCall), {
      chunk: chunkMax || undefined,
      onHashing: (d, n) => onStage(`영상 확인 중… ${Math.floor((d / n) * 100)}%`),
      onProgress: (p) => onStage(`올리는 중… ${Math.floor((p.sent / p.size) * 100)}%${p.retries ? ` (다시 연결 ${p.retries}회)` : ""}`),
    });
    return request(rec, (done.result as { input_ref: string }).input_ref, onStage);
  }
  onStage("올리는 중…");
  const fd = new FormData();
  if (Platform.OS === "web") fd.append("file", new File([await (await fetch(uri)).blob()], "cooking.mp4", { type: "video/mp4" }));
  else fd.append("file", { uri, name: "cooking.mp4", type: "video/mp4" } as unknown as Blob);
  const up = await call("/v1/inputs", { method: "POST", body: fd });
  onStage("서버가 영상을 확인하는 중…");
  const fin = await call(`/v1/inputs/${encodeURIComponent(up.upload_id)}/finalize`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ expected_sha256: up.sha256, expected_size_bytes: up.size_bytes }),
  });
  return request(rec, fin.input_ref, onStage);
}

async function request(rec: Rec, inputRef: string, onStage: (t: string) => void): Promise<Upload> {
  onStage("처리 요청 중…");
  const req = await call("/v1/requests", {
    method: "POST", headers: { "Content-Type": "application/json", "Idempotency-Key": `cooking-app-${rec.id}` },
    body: JSON.stringify({ input_ref: inputRef }),
  });
  return { request_id: req.request_id, state: req.state, sent: new Date().toISOString() };
}

export async function status(requestId: string): Promise<string> {
  return (await call(`/v1/requests/${encodeURIComponent(requestId)}`)).state;
}

// ---------- 로보터블에 보내기 (S15P31E109-562) ----------
// What a normal logged-in person uses: the login token only. No developer switch, address, account or password, and no
// analysis request (the video is kept for 로보터블, not analysed here). Order matters for withdrawals: the server is told which
// upload session belongs to the record right after the session is made and BEFORE any piece is sent, so every byte that
// reaches the server is one it can find and delete again (consent off, account deletion, 30 days after hand-over).
const deliveryRoot = () => (Platform.OS === "web" ? `${location.origin}/api` : "https://k15e109.p.ssafy.io/api");

// one fetch with the login token; a revoked token is refreshed once. Without a login nothing is sent.
async function tokenFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const send = (t: string | null) => fetch(deliveryRoot() + path, { ...init, headers: { ...((init.headers as Record<string, string>) || {}), ...(t ? { Authorization: `Bearer ${t}` } : {}) } });
  const token = await accessToken();
  if (!token) throw Object.assign(new Error("로그인이 필요해요"), { status: 401 });
  return (await retryAfter401(await send(token), token, renewAfter401, send)).res;
}

export type DeliverHooks = {
  // the upload session is registered with the record: the server now holds (or will hold) this record's video
  onRegistered?: (uploadId: string) => void | Promise<void>;
  // the server says the record or the consent is not there yet (record_not_found / consent_off): make it so, then ask once more
  recover?: (code: RecoverCode) => Promise<void>;
};

// one recording, start to finished upload; the record keeps only the session id and when. Throws one short Korean message.
export async function deliver(rec: Rec, uri: string, onStage: (t: string) => void = () => {}, hooks: DeliverHooks = {}): Promise<{ upload_id: string; at: string }> {
  if (RECRUITMENT_EVALUATION_MODE) throw new Error("모집 평가 중에는 학습 영상을 보내지 않아요");
  let stage: "upload" | "register" = "upload";   // which server an error came from: the same status means different things
  try {
    onStage("서버 확인 중…");
    const capRes = await tokenFetch("/v1/capabilities");
    if (!capRes.ok) throw Object.assign(new Error(`HTTP ${capRes.status}`), { status: capRes.status });
    const cap = await capRes.json();
    if (!applyCaps(cap)) throw new Error(NOT_RESUMABLE);   // the old single-file server cannot take a long video
    const bad = problems({ mime: rec.mime, bytes: rec.bytes || 0, duration: rec.duration });
    if (bad.length) throw new Error("보낼 수 없어요: " + bad.join(", "));
    const src = await fileSource(uri);
    const base = httpTransport(tokenFetch);
    // registered with the record before the first piece is sent (registerFirst): if that fails nothing is uploaded
    const transport: ChunkTransport = registerFirst({ ...base, finalize: (id) => { onStage("서버가 영상을 확인하는 중…"); return base.finalize(id); } }, async (id) => {
      stage = "register";
      onStage("서버에 등록 중…");
      await registerWithRecovery(() => registerVideo(rec.id, id), hooks.recover);
      await hooks.onRegistered?.(id);
      stage = "upload";
    });
    const done = await uploadResumable(src, transport, {
      chunk: Number(cap?.resumable_upload?.chunk_max_bytes) || undefined,
      onHashing: (d, n) => onStage(`영상 확인 중… ${Math.floor((d / n) * 100)}%`),
      onProgress: (p) => onStage(`올리는 중… ${Math.floor((p.sent / p.size) * 100)}%${p.retries ? ` (다시 연결 ${p.retries}회)` : ""}`),
    });
    if (!(done.result as { input_ref?: string } | null)?.input_ref) throw new Error("서버가 영상을 확인하지 못했어요. 다시 보내 주세요");
    return { upload_id: done.id, at: new Date().toISOString() };
  } catch (e) { throw new Error(deliveryMessage(e, stage)); }
}


// S15P31E109-938: the limits below count on bgwait's clock, which also runs while the screen is off (a setTimeout did not fire then; bgwait.ts says why)
async function evaluationToken(timeoutMs = 10000): Promise<string | null> {
  let cancel: (() => void) | undefined;
  try { return await Promise.race([accessToken(),new Promise<never>((_,reject)=>{cancel=bgTimer(timeoutMs,()=>reject(new Error("계정을 확인하지 못했어요. 다시 확인해 주세요")));})]); }
  finally { cancel?.(); }
}

// 평가 업로드 상태를 기기에 남겨 응답 유실 뒤 같은 요청을 다시 확인한다.
type EvaluationPending = { ownerId: string; recordId: string; campaignId: string; uploadId: string; phase: "uploading" | "finalized" | "requested"; inputRef?: string; requestId?: string; state?: string };
const evaluationKey = (recordId: string, campaignId: string) => `evaluation-upload-v1:${campaignId}:${recordId}`;
const evaluationBusy = new Set<string>();
// 같은 기기 키의 저장·삭제는 이전 작업이 끝난 뒤에만 수행한다.
const evaluationStorageLocks = new Map<string, Promise<void>>();
async function evaluationStorage<T>(key: string, expired: () => boolean, operation: () => Promise<T>): Promise<T> {
  const prior=evaluationStorageLocks.get(key) ?? Promise.resolve();
  let release!: () => void;
  const done=new Promise<void>(resolve=>{release=resolve;});
  evaluationStorageLocks.set(key,done);
  try {
    await prior;
    if(expired()) throw new Error("전송 시간이 지났어요. 다시 확인해 주세요");
    return await operation();
  } finally {
    release();
    if(evaluationStorageLocks.get(key)===done) evaluationStorageLocks.delete(key);
  }
}
// 신청 POST 장부. 원본 고정 v2 이전의 결과 불명 요청은 재전송하지 않는다.
export type EvaluationSubmissionMarker = { ownerId: string; recordId: string; campaignId: string; actionId: string; phase: "prepared" | "started" | "confirmed"; submissionId?: string; state?: string; protocol?: "v1" | "v2"; requestId?: string; stepRevision?: number; inputFingerprint?: string; prior?: EvaluationSubmissionMarker };
const submissionKey = (recordId: string, campaignId: string) => `evaluation-submit-v1:${campaignId}:${recordId}`;
export async function readEvaluationSubmission(recordId: string, campaignId: string): Promise<EvaluationSubmissionMarker | null> {
  const key=submissionKey(recordId,campaignId);
  return evaluationStorage(key,()=>false,async()=>{ const raw=await AsyncStorage.getItem(key); return raw ? JSON.parse(raw) as EvaluationSubmissionMarker : null; });
}
export async function pendingV2Submissions(recordIds: string[]): Promise<EvaluationSubmissionMarker[]> {
  const ids=new Set(recordIds), keys=await AsyncStorage.getAllKeys(), found:EvaluationSubmissionMarker[]=[];
  for(const key of keys) {
    if(!key.startsWith("evaluation-submit-v1:") || key.includes(":history:")) continue;
    const raw=await evaluationStorage(key,()=>false,()=>AsyncStorage.getItem(key));
    if(!raw) continue;
    const marker=JSON.parse(raw) as EvaluationSubmissionMarker;
    if(key===submissionKey(marker.recordId,marker.campaignId) && ids.has(marker.recordId) && marker.protocol==="v2" && marker.phase==="started") found.push(marker);
  }
  return found;
}
export async function prepareEvaluationSubmission(marker: EvaluationSubmissionMarker, expired: () => boolean, replace?: EvaluationSubmissionMarker): Promise<void> {
  const key=submissionKey(marker.recordId,marker.campaignId);
  await evaluationStorage(key,expired,async()=>{
    const raw=await AsyncStorage.getItem(key);
    if(expired()) throw new Error("시간이 지났어요. 다시 확인해 주세요.");
    if(raw) {
      const old=JSON.parse(raw) as EvaluationSubmissionMarker;
      if (!replace || old.actionId!==replace.actionId || old.ownerId!==marker.ownerId || old.phase!=="confirmed" || old.state!=="screened_out" || !old.inputFingerprint || old.inputFingerprint===marker.inputFingerprint) throw new Error("이전 신청 결과를 먼저 확인해 주세요.");
      await AsyncStorage.setItem(`${key}:history:${old.actionId}`,raw);
      if(expired()) throw new Error("시간이 지났어요. 다시 확인해 주세요.");
    }
    await AsyncStorage.setItem(key,JSON.stringify(marker));
    if(expired()) throw new Error("시간이 지났어요. 다시 확인해 주세요.");
  });
}
export async function startEvaluationSubmission(marker: EvaluationSubmissionMarker, expired: () => boolean): Promise<void> {
  const key=submissionKey(marker.recordId,marker.campaignId);
  await evaluationStorage(key,expired,async()=>{
    const raw=await AsyncStorage.getItem(key);
    if(expired()) throw new Error("시간이 지났어요. 다시 확인해 주세요.");
    const existing=raw ? JSON.parse(raw) as EvaluationSubmissionMarker : null;
    if(!existing || existing.actionId!==marker.actionId || existing.ownerId!==marker.ownerId || existing.phase!=="prepared") throw new Error("신청 상태가 바뀌었어요. 다시 확인해 주세요.");
    await AsyncStorage.setItem(key,JSON.stringify({...marker,phase:"started"}));
    if(expired()) throw new Error("시간이 지났어요. 다시 확인해 주세요.");
  });
}
export async function confirmEvaluationSubmission(marker: EvaluationSubmissionMarker, submissionId: string, state: string, expired: () => boolean): Promise<void> {
  const key=submissionKey(marker.recordId,marker.campaignId);
  await evaluationStorage(key,expired,async()=>{
    const raw=await AsyncStorage.getItem(key);
    if(expired()) throw new Error("시간이 지났어요. 다시 확인해 주세요.");
    const existing=raw ? JSON.parse(raw) as EvaluationSubmissionMarker : null;
    if(!existing || existing.actionId!==marker.actionId || existing.ownerId!==marker.ownerId || existing.phase!=="started") throw new Error("신청 상태가 바뀌었어요. 다시 확인해 주세요.");
    await AsyncStorage.setItem(key,JSON.stringify({...marker,phase:"confirmed",submissionId,state}));
    if(expired()) throw new Error("시간이 지났어요. 다시 확인해 주세요.");
  });
}
// 현재 실행에서 POST가 시작되지 않았음이 확실한 경우만 사용한다.
export async function clearEvaluationSubmission(marker: EvaluationSubmissionMarker): Promise<void> {
  const key=submissionKey(marker.recordId,marker.campaignId);
  await evaluationStorage(key,()=>false,async()=>{
    const raw=await AsyncStorage.getItem(key), existing=raw ? JSON.parse(raw) as EvaluationSubmissionMarker : null;
    if(existing && existing.actionId===marker.actionId && existing.ownerId===marker.ownerId) {
      if(existing.prior) await AsyncStorage.setItem(key,JSON.stringify(existing.prior)); else await AsyncStorage.removeItem(key);
    }
  });
}
export async function verifyEvaluationPending(recordId: string, campaignId: string, check: () => void = () => {}): Promise<string | null> {
  check(); const key=evaluationKey(recordId,campaignId), raw=await evaluationStorage(key,()=>false,()=>AsyncStorage.getItem(key)); check();
  if (!raw) return null;
  const pending=JSON.parse(raw) as EvaluationPending;
  const token=await evaluationToken(); check();
  if(!token) throw new Error("원래 계정으로 다시 확인해 주세요");
  const response=await evaluationFetch("/app/v1/me",token,{},60000,Number.POSITIVE_INFINITY,check); check();
  if (!response.ok) throw new Error("원래 계정으로 다시 확인해 주세요");
  const owner=(await response.json()).user_id; check();
  const current=await evaluationToken(); check();
  if(owner!==pending.ownerId || current!==token) throw new Error("원래 계정으로 다시 확인해 주세요");
  return raw;
}
export async function clearEvaluationPending(recordId: string, campaignId: string, expired: () => boolean = () => false): Promise<void> {
  const expected=await verifyEvaluationPending(recordId,campaignId,()=>{if(expired()) throw new Error("시간이 지났어요. 다시 확인해 주세요.");});
  if(expired()) throw new Error("시간이 지났어요. 다시 확인해 주세요.");
  if(expected===null) return;
  const key=evaluationKey(recordId,campaignId);
  await evaluationStorage(key,expired,async()=>{
    if(await AsyncStorage.getItem(key)!==expected) throw new Error("저장 상태가 바뀌었어요. 다시 확인해 주세요");
    if(expired()) throw new Error("시간이 지났어요. 다시 확인해 주세요.");
    await AsyncStorage.removeItem(key);
  });
}

// 결과가 불명확한 요청은 같은 식별자로 다시 확인할 수 있도록 제한시간을 둔다.
export async function evaluationFetch(path: string, token: string, init: RequestInit = {}, timeoutMs = 60000, operationDeadline = Number.POSITIVE_INFINITY, check: () => void = () => {}): Promise<Response> {
  check(); const deadline=Math.min(Date.now()+timeoutMs,operationDeadline);
  if (await evaluationToken(Math.max(0,Math.min(deadline-Date.now(),10000))) !== token) throw new Error("계정이 바뀌었어요. 원래 계정으로 다시 확인해 주세요");
  check(); if (Date.now()>=deadline) throw new Error("연결 시간이 지났어요. 다시 확인해 주세요");
  const controller = new AbortController();
  let cancel: (() => void) | undefined;
  try {
    const response=await Promise.race([
      fetch(deliveryRoot()+path,{...init,signal:controller.signal,headers:{...((init.headers as Record<string,string>)||{}),Authorization:`Bearer ${token}`}}),
      new Promise<never>((_,reject)=>{cancel=bgTimer(Math.max(0,deadline-Date.now()),()=>{controller.abort();reject(new Error("연결 시간이 지났어요. 다시 확인해 주세요"));});}),
    ]);
    check(); return new Proxy(response,{get(target,prop) {
      if(prop === "json") return async()=>{
        check(); if(Date.now()>=deadline) throw new Error("응답을 확인하지 못했어요. 다시 확인해 주세요");
        let bodyCancel: (() => void) | undefined;
        try { const body=await Promise.race([target.json(),new Promise<never>((_,reject)=>{bodyCancel=bgTimer(Math.max(0,deadline-Date.now()),()=>{controller.abort();reject(new Error("응답을 확인하지 못했어요. 다시 확인해 주세요"));});})]); check(); return body; }
        finally { bodyCancel?.(); }
      };
      const value=Reflect.get(target,prop,target);return typeof value === "function" ? value.bind(target) : value;
    }});
  } finally { cancel?.(); }
}

type RecipeAnalysisPending = { owner: string; uploadId: string; inputRef?: string };
const PIECE_TIMEOUT_MS = FIRST_MS, FINALIZE_TIMEOUT_MS = 5 * 60 * 1000;
const PART_PATH = /\/parts\/\d+$/;
const recipeAnalysisBusy = new Set<string>();

/**
 * S15P31E109-869: gives up the upload kept for this record (그만두기, or a new video sent instead of a stopped one). The server empties the
 * unfinished session at once (DELETE /v1/uploads/{id}), so its pieces leave the account's quota; a finished one (input_ref kept) stays on the
 * server. The server's answer does not stop the cleanup here: an older server without the call, no connection or another account leave the
 * session to end on its own (24 hours), and the phone forgets it either way. Not while a send of this record is running.
 */
export async function abandonRecipeUpload(recordId: string): Promise<"emptied" | "kept" | "none"> {
  const key = `recipe-analysis-upload-v1:${recordId}`;
  if (recipeAnalysisBusy.has(key)) throw new Error("이 영상을 보내는 중이에요");
  let pending: RecipeAnalysisPending | null = null;
  try { const raw = await AsyncStorage.getItem(key); pending = raw ? JSON.parse(raw) as RecipeAnalysisPending : null; } catch { pending = null; }
  let out: "emptied" | "kept" | "none" = pending?.uploadId ? "kept" : "none";
  if (pending?.uploadId && !pending.inputRef) {
    try {
      const token = await evaluationToken();
      if (token && tokenSubject(token) === pending.owner) {
        const r = await evaluationFetch(`/v1/uploads/${encodeURIComponent(pending.uploadId)}`, token, { method: "DELETE" }, 15000);
        if (r.ok || r.status === 404 || r.status === 410) out = "emptied";
      }
    } catch { /* offline: queued below */ }
    // S15P31E109-914: 그만두기 works offline too; the server's pieces are emptied once the phone is online again (flushUploadPurges)
    if (out !== "emptied") await queueUploadPurge({ owner: pending.owner, uploadId: pending.uploadId }).catch(() => {});
  }
  await AsyncStorage.removeItem(key);
  return out;
}

// S15P31E109-914: server uploads given up while offline, emptied later. Kept per account; at most 20 (an old one simply expires on the server).
const PURGE_KEY = "recipick-upload-purge-queue-v1";
type PurgeItem = { owner: string; uploadId: string };
async function readPurges(): Promise<PurgeItem[]> {
  try { const v: unknown = JSON.parse((await AsyncStorage.getItem(PURGE_KEY)) ?? "[]"); return Array.isArray(v) ? v.filter((x): x is PurgeItem => !!x && typeof x.owner === "string" && typeof x.uploadId === "string") : []; }
  catch { return []; }
}
async function queueUploadPurge(item: PurgeItem): Promise<void> {
  const list = (await readPurges()).filter((x) => x.uploadId !== item.uploadId);
  await AsyncStorage.setItem(PURGE_KEY, JSON.stringify([...list, item].slice(-20)));
}
/** S15P31E109-914: empties the uploads given up while offline (home calls it when it reaches the server). Another account's stay for that account. */
export async function flushUploadPurges(): Promise<number> {
  const list = await readPurges();
  if (!list.length) return 0;
  const token = await evaluationToken().catch(() => null);
  const owner = tokenSubject(token);
  if (!token || !owner) return 0;
  let done = 0;
  const left: PurgeItem[] = [];
  for (const item of list) {
    if (item.owner !== owner) { left.push(item); continue; }
    try {
      const r = await evaluationFetch(`/v1/uploads/${encodeURIComponent(item.uploadId)}`, token, { method: "DELETE" }, 15000);
      // 409: finished on the server meanwhile (kept on purpose, see UploadSessions.abandon)
      if (r.ok || r.status === 404 || r.status === 409 || r.status === 410) done++; else left.push(item);
    } catch { left.push(item); }
  }
  await AsyncStorage.setItem(PURGE_KEY, JSON.stringify(left));
  return done;
}

/** Upload the original once, then create the durable 27B job with the same record id on every retry. */
export async function sendRecipeAnalysis(rec: Rec, uri: string, onStage: (message: string) => void = () => {}): Promise<AnalysisPointer> {
  const key = `recipe-analysis-upload-v1:${rec.id}`;
  if (recipeAnalysisBusy.has(key)) throw new Error("이미 이 영상을 전송하고 있어요");
  recipeAnalysisBusy.add(key);
  try {
    const token = await evaluationToken();
    const owner = tokenSubject(token);
    if (!token || !owner) throw new Error("로그인 후 다시 시도해 주세요");
    const xhr = runtimeXhr();
    const call = async (path: string, init: RequestInit = {}) => {
      // S15P31E109-882: a 16 MiB piece is one request, and the one minute the small requests get cut it off on a slow connection (below about 280 KB/s no piece ever
      // arrived, and every try began again from its start). A piece gets 3 minutes, which lets 100 KB/s through, and the server's check of the whole file at the end
      // (finalize) 5 minutes; a connection that moves nothing is still given up on.
      // S15P31E109-938: on a phone or in a browser a piece goes through pieceput.ts instead: no limit on the whole time while its bytes keep going out, given up
      // once they stand still (below 93 KB/s no piece got through in 3 minutes, so a long video with many pieces never finished)
      let response: Response;
      if (xhr && PART_PATH.test(path) && init.method === "PUT" && init.body instanceof Uint8Array) {
        if (await evaluationToken() !== token) throw new Error("계정이 바뀌었어요. 원래 계정으로 다시 확인해 주세요");
        response = await putPiece(xhr, deliveryRoot() + path, { ...((init.headers as Record<string, string>) || {}), Authorization: `Bearer ${token}` }, init.body) as unknown as Response;
      } else response = await evaluationFetch(path, token, init, PART_PATH.test(path) ? PIECE_TIMEOUT_MS : /\/finalize$/.test(path) ? FINALIZE_TIMEOUT_MS : 60000);
      if (tokenSubject(await accessToken()) !== owner) throw new Error("계정이 바뀌었어요. 원래 계정으로 다시 로그인해 주세요");
      return response;
    };
    const capResponse = await call("/v1/capabilities");
    // S15P31E109-882: the status goes with the error, so the person is told "로그인이 필요해요" or "서버가 바빠요" instead of one line for everything
    if (!capResponse.ok) throw Object.assign(new Error("분석 서버를 확인하지 못했어요"), { status: capResponse.status });
    const caps = await capResponse.json();
    if (caps.recipe_steps_available !== true || !Number.isFinite(caps.recipe_steps_verified_max_duration_s))
      throw new Error("현재 서버에서 이 길이의 27B 분석을 시작할 수 없어요");
    // the automatic split reads only videos up to the length the server has verified: said with that number, not as "cannot start"
    if (caps.recipe_steps_verified_max_duration_s < rec.duration)
      throw limitError([{ kind: "length", limit: caps.recipe_steps_verified_max_duration_s, actual: rec.duration, analysis: true }]);
    if (!applyCaps(caps)) throw new Error("현재 서버에서 이 길이의 27B 분석을 시작할 수 없어요");
    const bad = limitIssues({ mime: rec.mime, bytes: rec.bytes || 0, duration: rec.duration });
    if (bad.length) throw limitError(bad);
    const raw = await AsyncStorage.getItem(key);
    let pending: RecipeAnalysisPending | null = raw ? JSON.parse(raw) as RecipeAnalysisPending : null;
    if (pending && pending.owner !== owner) throw new Error("원래 계정으로 다시 로그인해 주세요");
    if (!pending?.inputRef) {
      const source = await fileSource(uri);
      // the file's own size beats the picker's: a video just filmed here has none, and the server refused it only after the whole file had been read
      if (!(source.size > 0)) throw deviceError("영상 파일을 읽지 못했어요");
      const tooBig = limitIssues({ mime: rec.mime, bytes: source.size, duration: rec.duration });
      if (tooBig.length) throw limitError(tooBig);
      const base = httpTransport(call);
      const transport: ChunkTransport = {
        ...base,
        create: async (size, sha) => {
          const session = await base.create(size, sha);
          pending = { owner, uploadId: session.id };
          await AsyncStorage.setItem(key, JSON.stringify(pending));
          return session;
        },
      };
      // S15P31E109-882: while the file is read for its fingerprint (a long time for a big video) the line says so; before, it said "올리는 중" with no number
      // for as long as that took. A session kept from an earlier try skips the reading and goes straight to the pieces.
      onStage(pending?.uploadId ? "멈춘 곳에서 이어서 올릴 준비 중…" : checkLine(0, source.size));
      const upload = (resumeId?: string) => uploadResumable(source, transport, {
        chunk: Number(caps.resumable_upload?.chunk_max_bytes) || undefined,
        resumeId,
        // S15P31E109-938: the wait before a dropped piece is tried again also runs while the screen is off (it stood still until the app was opened again)
        wait: bgWait,
        onHashing: (done, total) => onStage(checkLine(done, total)),
        onProgress: progress => onStage(uploadLine(progress)),
      });
      let done;
      try { done = await upload(pending?.uploadId); }
      catch (e) {
        // S15P31E109-869: the pieces on the server do not make the declared file (uploadfail.ts INTEGRITY explains why they cannot be patched). Empty that
        // upload and forget it, so 처음부터 다시 올리기 reads the file again and starts a new one; the error still goes to the screen.
        if (pending?.uploadId && isIntegrityFailure(e)) {
          await call(`/v1/uploads/${encodeURIComponent(pending.uploadId)}`, { method: "DELETE" }).catch(() => null);
          await AsyncStorage.removeItem(key);
          pending = null;
          throw e;
        }
        // the session of the earlier try is gone or too old (404 / 410): forget it and send the video again from the start, instead of failing on it for good
        const status = (e as { status?: number }).status;
        if (!pending?.uploadId || (status !== 404 && status !== 410)) throw e;
        await AsyncStorage.removeItem(key);
        pending = null;
        onStage(checkLine(0, source.size));
        done = await upload(undefined);
      }
      const inputRef = (done.result as { input_ref?: string } | null)?.input_ref;
      if (inputRef !== `media:${done.id}`) throw new Error("원본 영상 확인 결과가 달라요");
      pending = { owner, uploadId: done.id, inputRef };
      await AsyncStorage.setItem(key, JSON.stringify(pending));
    }
    if (!pending?.inputRef) throw new Error("원본 영상 전송 상태를 확인하지 못했어요");
    const pointer: AnalysisPointer = { owner, recordId: rec.id, uploadId: pending.uploadId, inputRef: pending.inputRef,
      durationSeconds: rec.duration, createdAt: new Date().toISOString(), dish: rec.dish, recordedOn: rec.date, mime: rec.mime, bytes: rec.bytes };
    await savePointer(analysisPointers, pointer);
    onStage("27B 분석 요청 중…");
    await reconcilePointer(analysisPointers, requestApi(owner), pointer, owner);
    await AsyncStorage.removeItem(key);
    return pointer;
  } finally { recipeAnalysisBusy.delete(key); }
}

export async function evaluationOwner(check: () => void = () => {}): Promise<string> {
  check(); const token=await evaluationToken(); check();
  if(!token) throw new Error("로그인 후 다시 확인해 주세요");
  const response=await evaluationFetch("/app/v1/me",token,{},60000,Number.POSITIVE_INFINITY,check); check();
  if(!response.ok) throw new Error("계정을 확인하지 못했어요");
  const owner=(await response.json()).user_id; check();
  const current=await evaluationToken(); check();
  if(typeof owner!=="string" || !owner || current!==token) throw new Error("계정을 확인하지 못했어요");
  return owner;
}

export async function evaluationStatus(requestId: string, expectedOwnerId: string, check: () => void = () => {}): Promise<string> {
  check(); const token=await evaluationToken(); check();
  if(!token) throw new Error("로그인 후 다시 확인해 주세요");
  const who=await evaluationFetch("/app/v1/me",token,{},60000,Number.POSITIVE_INFINITY,check); check();
  if(!who.ok || (await who.json()).user_id!==expectedOwnerId) throw new Error("원래 계정으로 다시 확인해 주세요"); check();
  const response=await evaluationFetch(`/v1/requests/${encodeURIComponent(requestId)}`,token,{},60000,Number.POSITIVE_INFINITY,check); check();
  if(!response.ok) throw new Error("처리 상태를 확인하지 못했어요. 다시 확인해 주세요");
  const state=(await response.json()).state; check();
  if(typeof state!=="string") throw new Error("처리 상태를 확인하지 못했어요");
  return state;
}

// 평가 자료가 등록된 이후에만 사람의 단계 이력을 저장한다.
export async function syncEvaluationSteps(rec: Rec, campaignId: string, check: () => void = () => {}): Promise<number> {
  check(); const token=await evaluationToken(); check();
  if(!token) throw new Error("로그인 후 다시 확인해 주세요");
  const call=async(path:string,init:RequestInit={})=>{ check(); const response=await evaluationFetch(path,token,init,60000,Number.POSITIVE_INFINITY,check); check(); return response; };
  const who=await call("/app/v1/me");
  if(!who.ok || !rec.upload?.ownerId || (await who.json()).user_id!==rec.upload.ownerId) throw new Error("원래 계정으로 다시 확인해 주세요");
  const steps=rec.steps.map(s=>({label:s.label,start_s:s.start,end_s:s.end,wrong:!!s.wrong,edited:!!s.edited,confirmed:!!s.confirmed}));
  const base=rec.stepRev ?? 0, mode=rec.confirmMode ?? null, readId=rec.readId ?? null;
  if(readId) {
    if(!rec.firstSteps?.length) throw new Error("기존 판독 근거를 확인할 수 없어요. 요리 기록을 확인해 주세요");
    const draft=await call(`/app/v1/reads/${encodeURIComponent(readId)}/draft`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(draftBody(rec))});
    if(!draft.ok) throw new Error("기존 판독 근거를 확인하지 못했어요. 요리 기록을 확인해 주세요");
  }
  const latest=async()=>{
    const response=await call("/app/v1/records");
    if(!response.ok) throw new Error("단계 저장 상태를 확인하지 못했어요");
    const records=(await response.json()).records;
    const row=Array.isArray(records) ? records.find((x:any)=>x.client_id===rec.id) : null;
    if(!row) throw new Error("서버에서 요리 기록을 찾지 못했어요");
    return row;
  };
  const same=(row:any)=>row.confirm_mode===mode && (row.read_id ?? null)===readId && Array.isArray(row.steps) && row.steps.length===steps.length && row.steps.every((v:any,i:number)=>{const w=steps[i]; return v.label===w.label && Number(v.start_s)===w.start_s && Number(v.end_s)===w.end_s && !!v.wrong===w.wrong && !!v.edited===w.edited && !!v.confirmed===w.confirmed;});
  const before=await latest(); check();
  if(before.step_revision!==base) {
    if(before.step_revision===base+1 && same(before)) return before.step_revision;
    throw new Error("다른 기기에서 단계가 바뀌었어요. 기록을 확인해 주세요");
  }
  if(base>0 && same(before)) return base;
  const body={base_revision:base,...stepSourceOf(rec),confirm_mode:mode,steps};
  try {
    const response=await call(`/app/v1/records/${encodeURIComponent(rec.id)}/evaluation-steps?campaign_id=${encodeURIComponent(campaignId)}`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    if(response.ok) { const result=await response.json(); check(); return result.revision; }
    if(response.status===409) throw new Error("다른 기기에서 단계가 바뀌었어요. 기록을 확인해 주세요");
    throw new Error("단계를 저장하지 못했어요. 다시 확인해 주세요");
  } catch(e) {
    check(); const after=await latest(); check();
    if(after.step_revision===base+1 && same(after)) return after.step_revision;
    throw e;
  }
}

export async function sendEvaluation(rec: Rec, uri: string, campaignId: string, onStage: (text: string) => void = () => {}, timeoutMs = 15*60*1000, cancelled: () => boolean = () => false): Promise<Upload> {
  const key=evaluationKey(rec.id,campaignId);
  if(evaluationBusy.has(key)) throw new Error("이미 영상을 보내고 있어요");
  evaluationBusy.add(key);
  let expired=false, timer: ReturnType<typeof setTimeout> | undefined;
  const deadline=Date.now()+timeoutMs;
  try {
    return await Promise.race([
      sendEvaluationWork(rec,uri,campaignId,onStage,deadline,()=>expired || cancelled()),
      new Promise<never>((_,reject)=>{timer=setTimeout(()=>{expired=true;reject(new Error("전송 시간이 지났어요. 다시 확인해 주세요"));},timeoutMs);}),
    ]);
  } finally { if(timer) clearTimeout(timer); evaluationBusy.delete(key); }
}
async function sendEvaluationWork(rec: Rec, uri: string, campaignId: string, onStage: (text: string) => void, deadline: number, expired: () => boolean): Promise<Upload> {
  const key=evaluationKey(rec.id,campaignId);
  let pending: EvaluationPending | null = null;
  const stage=onStage;
  onStage=(message)=>{if(!expired()) stage(message);};
  {
    const token=await evaluationToken();
    if (!token) throw new Error("로그인 후 다시 확인해 주세요");
    const guardedFetch = (path: string, init: RequestInit = {}) => {
      const remaining=deadline-Date.now();
      if(expired() || remaining<=0) throw new Error("전송 시간이 지났어요. 다시 확인해 주세요");
      return evaluationFetch(path,token,init,Math.min(60000,remaining),deadline,()=>{if(expired()) throw new Error("전송 시간이 지났어요. 다시 확인해 주세요");});
    };
    const identity=await guardedFetch("/app/v1/me");
    if(!identity.ok) throw new Error("계정을 확인하지 못했어요");
    const ownerId=(await identity.json()).user_id;
    if(typeof ownerId!=="string" || !ownerId) throw new Error("계정을 확인하지 못했어요");
    if(rec.upload?.purpose === "evaluation" && rec.upload.ownerId !== ownerId) throw new Error("원래 계정으로 다시 확인해 주세요");
    const raw=await evaluationStorage(key,expired,()=>AsyncStorage.getItem(key));
    if(raw) {
      pending=JSON.parse(raw) as EvaluationPending;
      if(pending.ownerId!==ownerId || pending.recordId!==rec.id || pending.campaignId!==campaignId)
        throw new Error("원래 계정으로 다시 확인해 주세요");
    }
    // 평가 영상 등록 전에 서버 기록이 없을 수 있어 현재 기록을 먼저 연결한다.
    const linked=await guardedFetch(`/app/v1/records/${encodeURIComponent(rec.id)}`,{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({dish:rec.dish,recorded_on:rec.date,duration_s:Math.max(0.1,rec.duration),share_mark:rec.mark,request_id:pending?.requestId ?? rec.upload?.request_id ?? null})});
    if(!linked.ok) throw new Error(linked.status===410 ? "삭제된 기록은 다시 보낼 수 없어요" : "요리 기록을 연결하지 못했어요. 다시 눌러 주세요");
    const cleanup = async (id: string) => {
      const response=await guardedFetch(`/app/v1/records/${encodeURIComponent(rec.id)}/evaluation-uploads/${encodeURIComponent(id)}`, {method:"DELETE"});
      if(!response.ok) throw new Error("이전 영상 정리를 확인하지 못했어요. 연결을 확인하고 다시 눌러 주세요");
    };
    // 중단된 조각 업로드는 먼저 정리한다. 정리 확인 전에는 새 세션을 만들지 않는다.
    if(pending?.phase === "uploading") { await cleanup(pending.uploadId); await evaluationStorage(key,expired,()=>AsyncStorage.removeItem(key)); pending=null; }
    if(!pending) {
      const capRes=await guardedFetch("/v1/capabilities");
      if(!capRes.ok || !applyCaps(await capRes.json())) throw new Error("이 서버에서는 평가 영상을 보낼 수 없어요");
      const bad=problems({mime:rec.mime,bytes:rec.bytes||0,duration:rec.duration});
      if(bad.length) throw new Error("보낼 수 없어요: "+bad.join(", "));
      const src=await fileSource(uri);
      const transport=registerFirst(httpTransport(guardedFetch),async id=>{
        if(expired()) throw new Error("전송 시간이 지났어요. 다시 확인해 주세요");
        pending={ownerId,recordId:rec.id,campaignId,uploadId:id,phase:"uploading"};
        await evaluationStorage(key,expired,()=>AsyncStorage.setItem(key,JSON.stringify(pending)));
        const response=await guardedFetch(`/app/v1/records/${encodeURIComponent(rec.id)}/video`,{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({upload_id:id,purpose:"evaluation",campaign_id:campaignId})});
        if(!response.ok) {
          let code=""; try { code=(await response.json()).error || ""; } catch { /* 응답 형식을 확인하지 못함 */ }
          if(code==="record_not_found") throw new Error("서버에 요리 기록을 먼저 연결해 주세요");
          if(code==="record_deleted") throw new Error("삭제된 기록은 다시 보낼 수 없어요");
          if(code==="evaluation_campaign_unavailable") throw new Error("지금은 평가 영상을 받을 수 없어요. 참여 안내 글을 확인해 주세요");
          throw new Error("평가 영상 등록을 확인하지 못했어요");
        }
      });
      onStage("영상 올리는 중…");
      try {
        const done=await uploadResumable(src,transport,{chunk:chunkMax||undefined,onProgress:p=>onStage(`영상 올리는 중… ${Math.floor(p.sent/p.size*100)}%`)});
        const inputRef=(done.result as {input_ref?:string}|null)?.input_ref;
        if(!inputRef) throw new Error("서버가 영상을 확인하지 못했어요");
        pending={ownerId,recordId:rec.id,campaignId,uploadId:done.id,phase:"finalized",inputRef};
        await evaluationStorage(key,expired,()=>AsyncStorage.setItem(key,JSON.stringify(pending)));
      } catch(e) {
        if(pending?.phase === "uploading") {
          try { await cleanup(pending.uploadId); await evaluationStorage(key,expired,()=>AsyncStorage.removeItem(key)); } catch { /* 다음 시도에서 정리부터 확인한다 */ }
        }
        throw e;
      }
    }
    if(pending.phase === "finalized") {
      onStage("처리 요청 중…");
      const response=await guardedFetch("/v1/requests",{method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":`evaluation-${pending.uploadId}`},body:JSON.stringify({input_ref:pending.inputRef})});
      if(!response.ok) throw new Error("처리 요청 결과를 확인하지 못했어요. 다시 눌러 확인해 주세요");
      const result=await response.json();
      if(typeof result.request_id!=="string") throw new Error("처리 요청 번호를 확인하지 못했어요");
      pending={...pending,phase:"requested",requestId:result.request_id,state:result.state};
      await evaluationStorage(key,expired,()=>AsyncStorage.setItem(key,JSON.stringify(pending)));
    }
    if(!pending.requestId) throw new Error("처리 요청을 확인하지 못했어요");
    const saved=await guardedFetch(`/app/v1/records/${encodeURIComponent(rec.id)}`,{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({dish:rec.dish,recorded_on:rec.date,duration_s:Math.max(0.1,rec.duration),share_mark:rec.mark,request_id:pending.requestId})});
    if(!saved.ok) throw new Error("기록 연결을 확인하지 못했어요. 다시 눌러 확인해 주세요");
    const out: Upload={request_id:pending.requestId,state:pending.state||"unknown",sent:new Date().toISOString(),purpose:"evaluation",campaign_id:campaignId,ownerId};
    return out;
  }
}

// S15P31E109-881: an upload of the original that the app was closed in the middle of (QA 11/16: "앱을 완전히 종료한 후 다시 실행하면
// 백그라운드에서 진행하던 영상 작업이 사라짐"). The split job (splitJobStore) lives only in memory, so a swipe-away lost it; the server
// card appears only after the whole video is up. This list keeps what is needed to send it again: the video copy stays in the app's
// folder under the record id and the upload session under recipe-analysis-upload-v1:<id>, so sending again continues where it stopped.
// S15P31E109-869: one stopped upload per account. A new send replaces the account's mark (the screens first ask about the stopped one and
// clear it); the mark also keeps where the video was picked from (the same video picked again continues it) and how much had gone up.
export type Unsent = {
  id: string; owner: string; name: string; duration: number; mime?: string; bytes?: number; savedAt: string;
  /** -869: the address the video was picked from (the copy kept under `id` is what a resume reads) */
  pickedUri?: string;
  /** -869: the last upload percent seen before the app was closed (the card says "40%까지 보냈어요") */
  sentPct?: number;
  /** -914: why it stopped, noted while the app still ran (absent: the app was closed) */
  failure?: { kind: string; title: string; retry: boolean; fresh?: boolean };
};
export type KV = { getItem(k: string): Promise<string | null>; setItem(k: string, v: string): Promise<void> };
export const UNSENT_KEY = "recipick-unsent-uploads-v1";
/** after this long an unsent upload is not offered again (the server upload session will have expired too) */
export const UNSENT_KEEP_MS = 3 * 24 * 60 * 60 * 1000;

async function read(kv: KV): Promise<Unsent[]> {
  try {
    const v: unknown = JSON.parse((await kv.getItem(UNSENT_KEY)) ?? "[]");
    return Array.isArray(v) ? v.filter((u): u is Unsent => !!u && typeof u.id === "string" && typeof u.owner === "string") : [];
  } catch { return []; }
}
/**
 * -869: the account's mark is this send only. Any other mark of the same account (an older build kept up to five) is dropped and
 * returned, so the caller can remove what it left behind. Other accounts' marks on this phone stay as they are.
 */
export async function rememberUnsent(kv: KV, u: Unsent): Promise<Unsent[]> {
  const before = await read(kv);
  const same = before.find((x) => x.id === u.id);
  const others = before.filter((x) => x.owner !== u.owner);
  await kv.setItem(UNSENT_KEY, JSON.stringify([...others, { ...u, sentPct: u.sentPct ?? same?.sentPct }]));
  return before.filter((x) => x.owner === u.owner && x.id !== u.id);
}
/** -869: how far the upload got, written only when it moved on by 5 points or more (a write per piece would be too many) */
export async function noteSentPct(kv: KV, id: string, pct: number): Promise<void> {
  const list = await read(kv);
  const u = list.find((x) => x.id === id);
  if (!u || !(pct >= (u.sentPct ?? 0) + 5)) return;
  await kv.setItem(UNSENT_KEY, JSON.stringify(list.map((x) => (x.id === id ? { ...x, sentPct: Math.min(99, Math.floor(pct)) } : x))));
}
export async function forgetUnsent(kv: KV, id: string): Promise<void> {
  const list = await read(kv);
  if (list.some((x) => x.id === id)) await kv.setItem(UNSENT_KEY, JSON.stringify(list.filter((x) => x.id !== id)));
}
/** this account's unsent uploads, newest last, without the one running now and without old ones */
export async function unsentFor(kv: KV, owner: string, runningId: string | null, now = Date.now()): Promise<Unsent[]> {
  return (await read(kv)).filter((u) => u.owner === owner && u.id !== runningId && now - Date.parse(u.savedAt) < UNSENT_KEEP_MS);
}
/** -869: the one stopped upload the screens offer (the newest, if an older build left more) */
export async function stoppedUnsent(kv: KV, owner: string, runningId: string | null, now = Date.now()): Promise<Unsent | null> {
  return (await unsentFor(kv, owner, runningId, now)).at(-1) ?? null;
}
/**
 * -869: is a newly picked video the stopped one? "address": the same address or the copy the app kept for it. "size": a file of exactly the same
 * byte size and length, which must then be confirmed by its bytes (sameBytes on the first and last piece). The gallery picker hands over a fresh
 * cache copy (a new address) at every pick, so the address alone never matches when the person picks the same video again (phone check 11-17);
 * size and length alone matched two different test files of equal size, and the upload then mixed them (the server refused it at finalize).
 */
export function samePick(u: Pick<Unsent, "id" | "pickedUri" | "bytes"> & { duration?: number }, uri: string | null | undefined, file?: { bytes?: number; duration?: number }): "address" | "size" | null {
  if (uri && ((!!u.pickedUri && uri === u.pickedUri) || uri.endsWith(`/videos/${u.id}.mp4`))) return "address";
  const b = Number(file?.bytes), d = Number(file?.duration);
  return !!u.bytes && b === u.bytes && d > 0 && !!u.duration && Math.abs(d - u.duration) <= 1 ? "size" : null;
}
/** -869: the bytes read from the same places of two files are the same */
export function sameBytes(a: Uint8Array[], b: Uint8Array[]): boolean {
  return a.length === b.length && a.every((x, i) => x.length === b[i].length && x.every((v, j) => v === b[i][j]));
}
/** -869: the words on the home card */
export function unsentCard(u: Pick<Unsent, "name" | "sentPct" | "bytes">): { title: string; sub: string } {
  const name = u.name || "오늘의 요리";
  const pct = u.sentPct ?? 0;
  const mb = u.bytes ? ` (${((u.bytes * pct) / 100 / 1e6).toFixed(1)} / ${(u.bytes / 1e6).toFixed(1)}MB)` : "";
  return {
    title: `${name} 영상 보내기가 멈췄어요`,
    sub: pct > 0 ? `${pct}%까지 보냈어요${mb}. 이어 보내기를 누르면 멈춘 곳부터 보내요.` : "앱이 닫혀서 멈췄어요. 이어 보내기를 누르면 멈춘 곳부터 보내요.",
  };
}
/** -869: the question when a different video is picked while one is stopped */
export function otherVideoAsk(u: Pick<Unsent, "name" | "sentPct">): { title: string; body: string } {
  const name = u.name || "오늘의 요리";
  const got = u.sentPct ? `${u.sentPct}%까지 보냈어요` : "보내다 멈췄어요";
  return { title: "보내다 멈춘 영상이 있어요", body: `${name} 영상을 ${got}. 새 영상을 보내면 멈춘 영상은 지워요(갤러리의 원래 영상은 그대로예요).` };
}

// ---- S15P31E109-914: the card also when the phone is offline, and why it stopped ----
// The card used to need the account from the login server (accessToken), which fails offline, so a stopped send vanished until the phone was
// online again. The account seen last while online is kept on the phone (LAST_OWNER_KEY) and used when the phone still holds a login but
// cannot reach the server. A failure (no connection, server busy, fingerprint mismatch, ...) is noted on the mark while the app still runs,
// so the card can say it after the app was closed; a mark with no failure stopped because the app was closed.
export const LAST_OWNER_KEY = "recipick-last-owner-v1";
/** what is kept of a failure: its kind and the screen's title, never the video or anything personal */
export type UnsentFailure = { kind: string; title: string; retry: boolean; fresh?: boolean };

export async function rememberOwner(kv: KV, owner: string): Promise<void> {
  if ((await kv.getItem(LAST_OWNER_KEY).catch(() => null)) !== owner) await kv.setItem(LAST_OWNER_KEY, owner);
}
export async function lastOwner(kv: KV): Promise<string | null> {
  try { return (await kv.getItem(LAST_OWNER_KEY)) || null; } catch { return null; }
}
/** -914: notes why this send stopped; a new send of the same id (rememberUnsent) clears it */
export async function noteUnsentFailure(kv: KV, id: string, f: UnsentFailure): Promise<void> {
  const list = await read(kv);
  if (!list.some((x) => x.id === id)) return;
  await kv.setItem(UNSENT_KEY, JSON.stringify(list.map((x) => (x.id === id ? { ...x, failure: { kind: f.kind, title: f.title, retry: f.retry, fresh: f.fresh } } : x))));
}

export type CardAction = "resume" | "fresh" | "login" | "pick" | "wait";
/** -914: what the stopped card says and its main button, from the mark and whether the phone is online. Pure, so it is unit tested. */
export function stoppedCardView(u: Pick<Unsent, "name" | "sentPct" | "bytes"> & { failure?: UnsentFailure }, online: boolean): { title: string; sub: string; why: string; button: string; action: CardAction } {
  const name = u.name || "오늘의 요리";
  const pct = u.sentPct ?? 0;
  const mb = u.bytes ? ` (${((u.bytes * pct) / 100 / 1e6).toFixed(1)} / ${(u.bytes / 1e6).toFixed(1)}MB)` : "";
  const f = u.failure;
  const cannot = !!f && f.retry === false;
  const title = cannot ? `${name} 영상을 보낼 수 없어요` : `${name} 영상 보내기가 멈췄어요`;
  const sub = f?.fresh ? "올린 부분을 서버에서 비웠어요" : pct > 0 ? `${pct}%까지 보냈어요${mb}` : "아직 올라간 부분이 없어요";
  if (!online && !cannot) return { title, sub, why: "인터넷에 연결되면 이어 보낼 수 있어요", button: "이어 보내기 · 연결을 기다리는 중", action: "wait" };
  if (!f) return { title, sub, why: "앱이 닫혀서 멈췄어요", button: "이어 보내기", action: "resume" };
  if (cannot) return { title, sub, why: f.title, button: "다른 영상 고르기", action: "pick" };
  if (f.kind === "login") return { title, sub, why: f.title, button: "로그인하고 이어서 올리기", action: "login" };
  if (f.fresh) return { title, sub, why: f.title, button: "처음부터 다시 올리기", action: "fresh" };
  return { title, sub, why: f.title, button: "이어 보내기", action: "resume" };
}

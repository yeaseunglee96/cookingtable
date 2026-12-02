import { PAPER_TEST_MODE } from "./paperTestPolicy";
import { RECRUITMENT_EVALUATION_MODE } from "./recruitmentMode";
// 로보터블에 영상 보내기 (S15P31E109-562): the words the person agrees to, who may send, what the screen says, and how a
// withdrawal has to reach the server. No React and no device APIs, so it is unit tested.
// Nothing here is automatic: a video goes to the team server only after the person presses 로보터블에 보내기 and answers the
// sheet below. The server (app-service + request-service) deletes the video when consent goes off, when the account is deleted,
// and 30 days after it was handed over to 로보터블.
import type { ChunkTransport } from "./chunkcore";
import { noAnswer } from "./netfail";
import type { Rec } from "./types";
import { NO_VIDEO_TITLE } from "./novideo";

// ---------- the words ----------
// the sheet shown before every send (settings.tsx). The same facts are in the privacy policy (legal/privacy.html)
export const SEND_TITLE = "이 영상을 로보터블에 보낼까요?";
export const SEND_BODY = PAPER_TEST_MODE ? "종이 안내문을 제출한 테스트 모집의 자료는 기간을 정하지 않고 보관해요. 앱에서 개인별 선택 이력을 만들지 않아요." : "요리 영상 원본과 단계 목록을 서버에 올리고, 조리 로봇과 분석 모델을 만드는 회사 '로보터블'에 전달해요.\n\n• 영상이 커서 와이파이에서 보내는 걸 권해요.\n• 전달한 지 30일이 지나면 서버에 둔 사본은 지워요.\n• 동의를 끄면 서버의 영상은 바로 지우고, 이미 전달한 영상은 로보터블에 빼 달라고 요청해요.\n자세한 내용은 개인정보처리방침에서 볼 수 있어요.";
export const SEND_CONFIRM = "보내기";
// "send all" asks once with the same text; only the title says how many
export const sendAllTitle = (n: number) => `동의한 영상 ${n}편을 로보터블에 보낼까요?`;

// the master switch in 설정 and the first question on the card (-510): they now say where a sent video goes
export const MASTER_NOTE = "켜면 앞으로 찍는 영상에도 적용돼요. 영상은 '로보터블에 보내기'를 눌러야만 서버로 가고, 그때 로보터블에 전달된다고 다시 물어봐요. 언제든 끌 수 있어요.";
export const FIRST_ASK_BODY = "단계를 더 정확하게 나누고 조리 로봇·분석 모델을 학습하는 데 써요.\n영상은 설정에서 '로보터블에 보내기'를 누를 때만 서버로 가요.\n앞으로 찍는 영상에도 똑같이 적용되고, 설정에서 언제든 끌 수 있어요.";

export const WITHDRAW_FAILED = "서버에 연결하지 못해서 아직 끌 수 없어요. 연결된 뒤 다시 눌러 주세요";
export const DELETE_BLOCKED = "서버에 연결하지 못해서 아직 지울 수 없어요. 연결된 뒤 다시 눌러 주세요";
export const NO_CONNECTION = "서버에 연결할 수 없어요. 인터넷을 확인해 주세요";
export const SENT_NOTE = PAPER_TEST_MODE ? "로보터블에 보냈어요 · 테스트 자료는 기간을 정하지 않고 보관해요" : "로보터블에 보냈어요 · 서버 사본은 전달 30일 뒤 지워져요";
export const STOPPED_NOTE = "보내다 멈췄어요 · 다시 보내 주세요";
export const CANCELLED_NOTE = "동의를 꺼서 보내지 않았어요";
export const NOT_RESUMABLE = "서버가 아직 큰 영상을 받을 준비가 안 됐어요. 나중에 다시 해 주세요";

// ---------- who may send ----------
export type Who = { loggedIn: boolean | null; registered: boolean; hasVideo: boolean };

// why this record cannot be sent (a short Korean reason), or null when it can: logged in, joined to the record server,
// consent on, a video of my own on this phone (not the example, not a recipe brought back from another phone)
// 서버에서 확인한 평가 목적만 병합하고 구버전 응답의 누락은 기존 값을 지우지 않는다.
export function mergeEvaluationCampaign<T extends Pick<Rec, "evaluationCampaignId">>(record: T, campaign: string | null | undefined): T {
  return campaign && campaign !== record.evaluationCampaignId ? {...record, evaluationCampaignId:campaign} : record;
}
export const isEvaluationRecord = (r: Pick<Rec, "upload" | "evaluationCampaignId">): boolean => !!r.evaluationCampaignId || r.upload?.purpose === "evaluation";
// 기존 동의 철회는 허용하되 평가 기록에서 학습 동의를 새로 켜지 않는다.
export const canChangeTrainingConsent = (r: Pick<Rec, "upload" | "evaluationCampaignId">, value: boolean, mode = RECRUITMENT_EVALUATION_MODE): boolean => !value || (!mode && !isEvaluationRecord(r));
export function deliverBlock(r: Pick<Rec, "train" | "sample" | "restored" | "upload" | "evaluationCampaignId">, who: Who, mode = RECRUITMENT_EVALUATION_MODE): string | null {
  if (isEvaluationRecord(r)) return "모집 평가 자료는 학습 영상으로 보내지 않아요";
  if (r.sample) return "예시 영상은 보내지 않아요";
  if (r.restored) return NO_VIDEO_TITLE;
  if (!who.loggedIn) return "로그인하면 보낼 수 있어요";
  if (!who.registered) return "서버에 기록이 연결되면 보낼 수 있어요";
  if (!r.train) return "학습에 동의한 영상만 보낼 수 있어요";
  if (!who.hasVideo) return "이 휴대폰에 영상이 없어요";
  if (mode) return "모집 평가 중에는 학습 영상을 보내지 않아요";
  return null;
}

// ---------- what the screen says ----------
// records whose video is on its way in this run of the app (memory only, like the upload itself). cancelled: the person took
// the consent back meanwhile, so what is still going up must not be recorded as sent, and the consent must not be given again
const sending = new Map<string, { cancelled: boolean }>();
export const isSending = (id: string) => sending.has(id);
export const isCancelled = (id: string) => !!sending.get(id)?.cancelled;
// false when it is already on its way: a second tap does nothing
export function startSending(id: string): boolean { if (sending.has(id)) return false; sending.set(id, { cancelled: false }); return true; }
// true when the consent was taken back while it was on its way
export function stopSending(id: string): boolean { const cancelled = isCancelled(id); sending.delete(id); return cancelled; }
export function cancelSending(id: string) { const s = sending.get(id); if (s) s.cancelled = true; }

// the line under a record: sent, or an upload that stopped half way (nothing while it is on its way: the progress shows then)
export function deliveryNote(r: Pick<Rec, "id" | "delivery">, busy = isSending(r.id)): string {
  if (!r.delivery) return "";
  if (r.delivery.done) return SENT_NOTE;
  return busy ? "" : STOPPED_NOTE;
}

// "로보터블에 보낸 영상 M / 동의한 영상 N편": N counts the videos this phone could send, M the ones the server has confirmed
export function deliverySummary(rs: readonly Pick<Rec, "train" | "sample" | "restored" | "delivery">[]) {
  const agreed = rs.filter((r) => r.train && !r.sample && !r.restored).length;
  const sent = rs.filter((r) => r.delivery?.done).length;
  return { sent, agreed, text: `로보터블에 보낸 영상 ${sent} / 동의한 영상 ${agreed}편` };
}

// ---------- progress notes ----------
// Progress is written to the record's uploadNote so it stays visible when the person leaves and comes back. It must not
// outlive the app: after a restart nothing is on its way, so a leftover "올리는 중… 37%" would be a lie.
const PROGRESS = /^(서버 확인 중|영상 확인 중|올리는 중|서버에 등록 중|서버가 영상을 확인하는 중|처리 요청 중)/;
export const isProgressNote = (n?: string) => !!n && PROGRESS.test(n);

// "could not reach the server" lines (S15P31E109-715). WITHDRAW_FAILED, DELETE_BLOCKED and NO_CONNECTION are written to uploadNote (under the
// video in 설정 > 영상별로 고르기) when the server could not be reached. They only say "try again once connected", so they are old news once
// the app starts again or the server answers again; kept, they stayed until the person pressed the switch once more (Galaxy S22, 2026-11-12).
// Only these lines go. What the server said ("서버가 바빠요", "MP4만 받아요") is another case, and "로보터블에 보냈어요" / "보내다 멈췄어요"
// are not kept here at all: deliveryNote makes them from rec.delivery, which is left alone.
const OFFLINE_NOTES: readonly string[] = [WITHDRAW_FAILED, DELETE_BLOCKED, NO_CONNECTION];
export const isOfflineNote = (n?: string) => !!n && OFFLINE_NOTES.includes(n);
export const hasOfflineNote = (rs: readonly Pick<Rec, "uploadNote">[]) => rs.some((r) => isOfflineNote(r.uploadNote));
export function clearOfflineNotes<T extends Pick<Rec, "uploadNote">>(rs: readonly T[]): T[] {
  return rs.map((r) => (isOfflineNote(r.uploadNote) ? { ...r, uploadNote: "" } : r));
}

// at app start: the progress text of a send the last run was in the middle of, and the "could not reach the server" lines
export function clearStaleNotes<T extends Pick<Rec, "id" | "uploadNote">>(rs: readonly T[], busy: (id: string) => boolean = isSending): T[] {
  return rs.map((r) => ((isProgressNote(r.uploadNote) || isOfflineNote(r.uploadNote)) && !busy(r.id) ? { ...r, uploadNote: "" } : r));
}

// ---------- errors ----------
const BY_CODE: Record<string, string> = {
  consent_off: "학습 동의가 꺼져 있어요. 동의를 켠 뒤 다시 보내 주세요",
  record_not_found: "기록이 서버에 아직 저장되지 않았어요. 잠시 뒤 다시 보내 주세요",
  upload_not_found: "서버가 올린 영상을 찾지 못했어요. 다시 보내 주세요",
  video_delivery_off: "서버가 아직 영상을 받을 준비가 안 됐어요. 나중에 다시 해 주세요",
  request_service_unreachable: "서버가 잠시 바빠요. 잠시 뒤 다시 시도해 주세요",
  request_service_error: "서버가 잠시 바빠요. 잠시 뒤 다시 시도해 주세요",
};
// what the upload server (request-service) answers while the pieces go up; the same wording as the developer path (upload.ts)
const BY_UPLOAD_STATUS: Record<number, string> = {
  401: "로그인이 끝났어요. 다시 로그인해 주세요", 403: "이 계정으로는 올릴 수 없어요", 404: "서버에서 찾을 수 없어요",
  409: "서버가 이미 다른 내용으로 받은 영상이에요. 다시 보내 주세요", 410: "올린 지 오래되어 만료됐어요. 다시 보내 주세요",
  413: "영상이 너무 크거나 서버 보관 한도를 넘었어요", 415: "MP4 영상만 보낼 수 있어요",
  422: "서버가 이 영상을 읽지 못했어요(720p 이하 MP4만 받아요)", 429: "서버가 바빠요. 잠시 뒤 다시 시도해 주세요",
  502: "서버가 아직 켜져 있지 않아요", 503: "서버가 잠시 쉬고 있어요", 507: "서버 저장 공간이 부족해요. 나중에 다시 해 주세요",
};
const HANGUL = /[가-힣]/;

// one short Korean line for whatever went wrong. `from` says which server answered: the same status means different things
// for the upload server ("upload") and the record server ("register"); a code ({"error": code}) is always the record server's
export function deliveryMessage(e: unknown, from: "upload" | "register" | "any" = "any"): string {
  const x = (e ?? {}) as { code?: unknown; status?: unknown; message?: unknown };
  if (typeof x.code === "string" && BY_CODE[x.code]) return BY_CODE[x.code];
  const status = typeof x.status === "number" ? x.status : undefined;
  if (status === 401) return BY_UPLOAD_STATUS[401];
  if (from === "upload" && status !== undefined && BY_UPLOAD_STATUS[status]) return BY_UPLOAD_STATUS[status];
  // no answer at all: fetch's TypeError, Expo's FetchError (the phone's fetch: it is not a TypeError, so a lost connection used to fall through to the
  // general line below and was not taken off as an old "cannot reach the server" note either, S15P31E109-733), or status 0
  if (noAnswer(e)) return NO_CONNECTION;
  if (status !== undefined && status >= 500) return BY_UPLOAD_STATUS[status] ?? "서버가 잠시 쉬고 있어요";
  // a message the app wrote itself (already Korean) is kept; anything else (English, "HTTP 404") is not shown to a person
  if (typeof x.message === "string" && HANGUL.test(x.message) && !/\(\d{3}\)/.test(x.message)) return x.message;
  return "영상을 보내지 못했어요. 잠시 뒤 다시 시도해 주세요";
}

// ---------- registering the upload ----------
export type RecoverCode = "record_not_found" | "consent_off";

// Registers the upload with the record. When the record server says the record or the consent is not there yet, `recover`
// makes it so and the registration is asked again, once. Any other refusal, and a second one, goes to the caller.
export async function registerWithRecovery(register: () => Promise<unknown>, recover?: (code: RecoverCode) => Promise<void>): Promise<void> {
  for (let again = false; ; again = true) {
    try { await register(); return; }
    catch (e) {
      const code = (e as { code?: string }).code;
      if (again || !recover || (code !== "record_not_found" && code !== "consent_off")) throw e;
      await recover(code);
    }
  }
}

// The upload session is registered with the record right after it is made and BEFORE the first piece is sent. If that fails
// the upload stops there, so no byte ever reaches the server without it being able to find the video again and delete it.
export function registerFirst(base: ChunkTransport, registered: (uploadId: string) => Promise<void>): ChunkTransport {
  return { ...base, create: async (size, sha256) => { const s = await base.create(size, sha256); await registered(s.id); return s; } };
}

// ---------- withdrawal ----------
export type Send = (r: Rec) => Promise<unknown>;
export type Withdrawn = { ok: true; patch: Partial<Rec> } | { ok: false; note: string };

// Turning a record's consent off. Most records keep today's behaviour: the switch goes off at once and the server is told
// when it can be (`enabled` = the record server is on). A record whose video is, or may be, on the team server (rec.delivery)
// is different: the server deletes the video only when it hears "train: false", and a lost message would leave the video there
// while the person believes it is gone. So the switch goes off only after the server accepted the withdrawal; otherwise it
// stays on and the person is told. The patch is what to store on success (the video is gone, so `delivery` is cleared too).
export async function withdraw(r: Rec, send: Send, enabled: boolean, failNote = WITHDRAW_FAILED): Promise<Withdrawn> {
  const off: Rec = { ...r, train: false };
  if (!r.delivery && !isEvaluationRecord(r)) {
    cancelSending(r.id);   // a send still hashing the file has not registered yet: it must stop there
    if (enabled) send(off).catch(() => {});
    return { ok: true, patch: { train: false } };
  }
  if (!enabled) return { ok: false, note: failNote };
  try { await send(off); } catch (e) {
    const note = (e as Error)?.message === "원래 계정으로 다시 확인해 주세요" ? "원래 계정으로 로그인한 뒤 다시 눌러 주세요" : failNote;
    return { ok: false, note };
  }
  cancelSending(r.id);
  return { ok: true, patch: { train: false, delivery: undefined, uploadNote: "" } };
}

// Before a record is deleted from the phone: one with a video on the server must first take the consent back there (the
// server then deletes the video), or the copy would stay without the person being able to reach it any more.
// null = go ahead and delete; a string = do not delete, say this
export async function beforeDelete(r: Rec, send: Send): Promise<string | null> {
  if (!r.delivery) return null;
  const w = await withdraw(r, send, true, DELETE_BLOCKED);
  return w.ok ? null : w.note;
}

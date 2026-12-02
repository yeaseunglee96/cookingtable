// S15P31E109-882 (QA 11/16: "실패 안내 없음", "최대 파일 크기 정책 확인"): what the person is told when sending the original video stops, in plain Korean.
// Until now the 분석 screen said "단계를 나누지 못했어요" whatever had happened and the reason went only to the error report. Pure, so it is unit tested.
// Errors reach this from four places: the phone's own fetch (no answer at all), the upload server (status and {"error": {"code"}}, see chunkhttp.ts), the app
// service (status) and the app itself (Korean messages, and `kind` on the errors made here).
import { noAnswer } from "./netfail";
import { fmtBytes, issueText, LIMITS, limitLine, span, type LimitIssue } from "./limits";

export type FailKind = "network" | "login" | "too_large" | "quota" | "busy" | "server" | "refused" | "device" | "other";
/** `retry`: sending again can work (the pieces already on the server are kept and go on from there); false = another video has to be chosen.
 *  `fresh` (S15P31E109-869): sending again starts over in a new server upload, because the pieces already there cannot be trusted (see INTEGRITY below). */
export type FailView = { kind: FailKind; title: string; why: string; retry: boolean; fresh?: boolean };

/**
 * S15P31E109-869: the server's whole-file fingerprint check failed, or a piece clashed with one it already kept. Why this does NOT go on from the pieces
 * already sent (the question "it is sent in pieces, so why not just send the bad piece again?"):
 *  1. The fingerprint of the WHOLE file (SHA-256) is fixed when the upload starts (POST /v1/uploads), from the file the phone read at that moment.
 *  2. Each piece is checked when it arrives (X-Part-Sha256), but that only proves the piece arrived as the phone sent it. It does not prove the piece is
 *     part of the file whose fingerprint was declared. The server keeps no list of what each piece of the original should be.
 *  3. So when the joined pieces do not give the declared fingerprint (finalize: input_integrity_error), the server cannot say which piece is wrong.
 *     Seen on the phone 11-17: two different videos of the same size were taken for the same one, and the second half of the upload came from the other file.
 *     A broken copy on the phone or a file replaced while it was sent ends the same way.
 *  4. The server also refuses to overwrite a piece it already accepted (409 part_conflict), on purpose: an accepted piece is never silently changed.
 *  5. Going on from the same upload would therefore fail the same way every time (the 11-16 build did exactly that). The one safe way is to empty that
 *     upload on the server (DELETE /v1/uploads/{id}), read the file again for a new fingerprint and send every piece again (about 10 s for 300 MB on Wi-Fi,
 *     a few minutes on mobile data).
 *  Not chosen: comparing the server's piece fingerprints with the phone's to resend only the differing pieces. It needs a new "replace piece" server call,
 *  and it still fails when the declared whole-file fingerprint came from a different file (case 3).
 */
const INTEGRITY_CODES = ["input_integrity_error", "part_sha256_mismatch", "part_size_mismatch", "part_conflict"];
export const isIntegrityFailure = (e: unknown): boolean => INTEGRITY_CODES.includes(String((e as { code?: unknown } | null)?.code ?? ""));

/** the limit check of a recording that cannot go to the server: carries the numbers, so the screen can state the limit */
export function limitError(issues: LimitIssue[]): Error {
  return Object.assign(new Error(`보낼 수 없어요: ${issues.map(issueText).join(", ")}`), { kind: "limit", issues });
}
/** the phone could not read or keep the video (a full phone, a file that is gone) */
export function deviceError(message: string, cause?: unknown): Error {
  return Object.assign(new Error(message), { kind: "device", cause });
}

const RESUME = "이미 올라간 부분은 다시 올리지 않고, 멈춘 곳부터 이어서 올려요.";
const AGAIN = "잠시 뒤 다시 시도해 주세요.";
const UNREADABLE = "영상 파일이 깨졌거나 지원하지 않는 형식일 수 있어요.\n휴대폰으로 찍은 다른 MP4 영상을 골라 주세요.";
const NO_FILE = "영상이 지워졌거나 휴대폰 저장 공간이 부족할 수 있어요.\n공간을 비우고 영상을 다시 골라 주세요.";
const EXPIRED = "이전에 올리던 부분은 서버에서 지워졌어요. 다시 시도하면 처음부터 올려요.";

function limitView(issues: LimitIssue[]): FailView {
  const size = issues.find((i) => i.kind === "size"), length = issues.find((i) => i.kind === "length"), type = issues.find((i) => i.kind === "type");
  if (size && size.kind === "size")
    return { kind: "too_large", retry: false, title: "영상이 너무 커요",
      why: `올릴 수 있는 영상은 ${fmtBytes(size.limit)} 이하예요. 이 영상은 ${fmtBytes(size.actual)}예요.\n짧게 줄이거나 다른 영상을 골라 주세요.` };
  if (length && length.kind === "length")
    return { kind: "too_large", retry: false, title: "영상이 너무 길어요",
      why: `${length.analysis ? "지금 자동으로 단계를 나눌 수 있는 영상" : "올릴 수 있는 영상"}은 ${span(length.limit)} 이하예요. 이 영상은 ${span(length.actual)} 길이예요.\n짧게 잘라서 다시 골라 주세요.` };
  if (type && type.kind === "type")
    return { kind: "refused", retry: false, title: "올릴 수 없는 영상 형식이에요", why: `${issueText(type)}.\n휴대폰으로 찍은 MP4 영상을 골라 주세요.` };
  return { kind: "refused", retry: false, title: "이 영상은 올릴 수 없어요", why: issues.map(issueText).join("\n") };
}

// the server's own codes (request-service Problem), for the answers whose status alone is not enough
function codeView(code: string): FailView | null {
  switch (code) {
    case "media_too_large":
      return { kind: "too_large", retry: false, title: "영상이 너무 커요", why: `서버가 받을 수 있는 영상은 ${fmtBytes(LIMITS.bytes)} 이하예요.\n짧게 줄이거나 다른 영상을 골라 주세요.` };
    case "media_limit_exceeded":
      return { kind: "too_large", retry: false, title: "영상이 서버 한도를 넘어요", why: `${limitLine()}. 화면 크기(최대 4K)와 길이를 확인해 주세요.` };
    case "media_retained_quota":
      return { kind: "quota", retry: true, title: "서버 보관 공간이 가득 찼어요", why: "예전에 올리다 멈춘 영상이 계정의 보관 공간을 쓰고 있어요.\n잠시 뒤 다시 해 봐도 안 되면 운영팀에 알려 주세요." };
    case "input_storage_full":
      return { kind: "server", retry: true, title: "서버 저장 공간이 부족해요", why: `지금은 영상을 받을 수 없어요. ${AGAIN}` };
    case "media_capacity_busy":
      return { kind: "busy", retry: true, title: "서버가 지금 바빠요", why: `${AGAIN} ${RESUME}` };
    case "upload_expired": case "upload_purged": case "input_expired": case "input_purged":
      return { kind: "refused", retry: true, title: "올린 지 오래되어 만료됐어요", why: EXPIRED };
    case "unsupported_media_content": case "unsupported_media_type": case "invalid_media": case "video_stream_required": case "empty_media":
    case "media_probe_failed": case "media_probe_timeout":
      return { kind: "refused", retry: false, title: "서버가 이 영상을 읽지 못했어요", why: UNREADABLE };
    case "input_integrity_error": case "part_sha256_mismatch": case "part_size_mismatch": case "part_conflict":
      // S15P31E109-869: not resumable (see INTEGRITY above); upload.ts has already emptied the server's pieces
      return { kind: "server", retry: true, fresh: true, title: "올리는 도중 데이터가 맞지 않았어요", why: "보낸 조각 중 일부가 원본과 달랐어요. 어느 조각이 다른지 알 수 없어서, 다시 시도하면 서버에 올린 부분을 비우고 처음부터 올려요." };
    default: return null;
  }
}

/** a short Korean title and the reason for whatever made the upload stop. Never an English message or a status code. */
export function failView(e: unknown, o: { bytes?: number } = {}): FailView {
  const x = (e ?? {}) as { kind?: unknown; issues?: unknown; status?: unknown; code?: unknown; message?: unknown; name?: unknown };
  if (x.kind === "limit" && Array.isArray(x.issues)) return limitView(x.issues as LimitIssue[]);
  if (x.kind === "device") return { kind: "device", retry: false, title: "영상 파일을 읽지 못했어요", why: NO_FILE };
  const status = typeof x.status === "number" ? x.status : undefined;
  const code = typeof x.code === "string" ? x.code : "";
  const text = typeof x.message === "string" ? x.message : "";

  const byCode = code ? codeView(code) : null;
  if (byCode) return byCode;
  if (status === 401 || (status === undefined && /로그인|계정/.test(text)))
    return { kind: "login", retry: true, title: "로그인이 필요해요", why: "로그인이 풀렸거나 계정이 바뀌었어요. 다시 로그인하면 이어서 올릴 수 있어요." };
  if (status === 413) {
    const own = o.bytes ? ` 이 영상은 ${fmtBytes(o.bytes)}예요.` : "";
    return { kind: "too_large", retry: false, title: "영상이 너무 커요", why: `${limitLine()}.${own}\n짧게 줄이거나 다른 영상을 골라 주세요.` };
  }
  if (status === 415 || status === 422) return { kind: "refused", retry: false, title: "서버가 이 영상을 읽지 못했어요", why: UNREADABLE };
  if (status === 410) return { kind: "refused", retry: true, title: "올린 지 오래되어 만료됐어요", why: EXPIRED };
  if (status === 429 || status === 502 || status === 503 || status === 504) return { kind: "busy", retry: true, title: "서버가 지금 바빠요", why: `${AGAIN} ${RESUME}` };
  if (status !== undefined && status >= 500)
    return { kind: "server", retry: true, title: "서버에서 문제가 생겼어요", why: `${AGAIN} ${RESUME}\n같은 일이 계속되면 운영팀이 볼 수 있게 기록을 남겼어요.` };
  if (status !== undefined && status > 0)
    return { kind: "refused", retry: true, title: "서버가 영상을 받지 않았어요", why: `${AGAIN} 같은 일이 계속되면 운영팀에 알려 주세요.` };
  // no answer at all: a lost connection, or a request that waited too long (the app's own time limits say so in Korean)
  if (noAnswer(e) || x.name === "AbortError" || /연결|시간이 지났|응답을 확인하지 못/.test(text))
    return { kind: "network", retry: true, title: "인터넷 연결이 끊겼어요", why: `와이파이나 데이터가 켜져 있는지 확인한 뒤 다시 시도해 주세요. ${RESUME}` };
  if (/ENOSPC|No space|EACCES|ENOENT|permission|denied|no such file|could not be read|Failed to copy/i.test(text))
    return { kind: "device", retry: false, title: "영상 파일을 읽지 못했어요", why: NO_FILE };
  if (/서버/.test(text)) return { kind: "server", retry: true, title: "서버에서 문제가 생겼어요", why: `${AGAIN} ${RESUME}` };
  return { kind: "other", retry: true, title: "영상을 보내지 못했어요", why: `${AGAIN} ${RESUME}\n같은 일이 계속되면 운영팀에 알려 주세요.` };
}

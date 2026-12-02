// 서버에 남은 내 기록 원본 영상 (S15P31E109-938): 순수한 부분(받은 답 읽기, 주소, 안내 문구). 보내고 받는 부분은 serveroriginal.ts.
// 로그아웃하면 휴대폰의 기록·영상을 지우고(-936) 다시 로그인하면 단계·제목·표지만 돌아온다. 판독을 위해 올린 원본은 서버에 있으니
// 숏폼처럼 영상이 필요한 기능은 GET /records/{clientId}/original 로 받을 주소를 얻어 휴대폰에 다시 받아 둔다.

export type ServerOriginal = { state: "ready"; url: string; size: number } | { state: "none" };

/** 서버 답을 읽는다. 주소가 상대 경로면 서비스 주소의 origin을 붙인다. 모르는 모양은 "none" */
export function readOriginal(json: unknown, origin: string): ServerOriginal {
  const r = (json ?? {}) as { state?: unknown; url?: unknown; size_bytes?: unknown };
  if (r.state !== "ready" || typeof r.url !== "string" || !r.url) return { state: "none" };
  const url = /^https?:\/\//i.test(r.url) ? r.url : origin + (r.url.startsWith("/") ? "" : "/") + r.url;
  return { state: "ready", url, size: typeof r.size_bytes === "number" && r.size_bytes > 0 ? r.size_bytes : 0 };
}

/** 받는 동안 보일 줄. 크기를 알면 MB로 함께. "서버"·"올리"·"장면"을 쓰지 않는다: 숏폼 진행 막대(shortJob.shortPhase)가 그 말로 단계를 고른다 */
export function fetchingText(size: number): string {
  return size > 0 ? `보관된 원본 영상을 받는 중… (${Math.max(1, Math.round(size / 1024 / 1024))}MB)` : "보관된 원본 영상을 받는 중…";
}

export const NOWHERE_TEXT = "이 휴대폰과 서버 모두에 영상이 없어 숏폼을 만들 수 없어요";
export const NOWHERE_PHOTOS_TEXT = "이 휴대폰과 서버 모두에 영상이 없어 움직이는 숏폼은 만들 수 없어요. 단계 사진으로 만들어요.";
export const RESTORE_FAILED_TEXT = "서버에서 원본 영상을 받지 못했어요. 인터넷 연결을 확인한 뒤 다시 해 주세요";

/** 숏폼 화면이 버튼 위에 보일 말: 영상이 휴대폰에 있거나 서버에서 받을 수 있으면 없음. 둘 다 없으면 사진으로 만들 수 있는지에 따라 */
export function shortSourceNote(o: { onPhone: boolean; onServer: boolean | null; photos: boolean }): { text: string; blocked: boolean } | null {
  if (o.onPhone || o.onServer !== false) return null;   // null = 아직 모름(묻는 중·오프라인): 막지 않고 누를 때 다시 본다
  return o.photos ? { text: NOWHERE_PHOTOS_TEXT, blocked: false } : { text: NOWHERE_TEXT, blocked: true };
}

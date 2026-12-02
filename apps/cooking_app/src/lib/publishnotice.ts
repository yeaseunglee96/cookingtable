// 외부 서비스가 끝나거나 한도가 찼을 때 사용자에게 보일 말 (S15P31E109-769). 서버가 보낸 값(상태·오류 코드)으로 문구만 고르는 순수 함수라서
// 단위 시험이 된다. 서버 쪽 규칙은 services/app-service 의 ProviderIssue·InstagramPublish 에 있고, 날짜별 점검표는 docs/ops/service-expiry-checklist.md.

// 인스타그램 연결 상태. 서버가 expired·reconnect_soon·expires_at 을 더했다(옛 서버는 connected·account·days_left 만 준다).
export type InstaState = { available?: boolean; connected: boolean; account?: string; days_left?: number; expired?: boolean; reconnect_soon?: boolean; expires_at?: string };

// kind: none = 할 말 없음, soon = 7일 안에 끝남("인스타그램 연결이 N일 뒤 끝나요 · 다시 연결"), expired = 이미 끝남
export type InstaNotice = { kind: "none" | "soon" | "expired"; text: string };

export const INSTA_AGAIN = "다시 연결";
export const INSTA_ENDED = "인스타그램 연결이 끝났어요";

export function instaNotice(st: InstaState | null | undefined): InstaNotice {
  if (!st) return { kind: "none", text: "" };
  if (st.expired) return { kind: "expired", text: INSTA_ENDED };
  if (!st.connected) return { kind: "none", text: "" };
  // 옛 서버는 reconnect_soon 이 없어 남은 날(days_left)이 7 미만이면 곧 끝나는 것으로 본다
  const soon = st.reconnect_soon ?? (typeof st.days_left === "number" && st.days_left < 7);
  if (!soon) return { kind: "none", text: "" };
  const n = Math.max(0, Math.floor(st.days_left ?? 0));
  return { kind: "soon", text: n <= 0 ? "인스타그램 연결이 오늘 끝나요" : `인스타그램 연결이 ${n}일 뒤 끝나요` };
}

// 계정 이름이 비어 있을 수 있다(S15P31E109-959): 서버는 연결 행에 @이름(target_url)이 없으면 account 를 "" 로 보낸다(데이터를 옮겨 만든 연결 등).
// 설정의 인스타그램 줄이 "연결됨 · " 처럼 점 뒤가 빈 채로 끝나지 않게, 있는 조각만 " · " 로 잇는다. 순수 함수라 단위 시험이 된다.
const accountOf = (st: InstaState | null | undefined): string => (st?.account ?? "").trim();
export function instaRowLine(st: InstaState, note: InstaNotice): string {
  const account = accountOf(st);
  if (st.connected) return ["연결됨", account, note.kind === "none" ? "릴스를 바로 올려요" : ""].filter(Boolean).join(" · ");
  if (note.kind === "expired") return [account, note.text].filter(Boolean).join(" · ");
  return "릴스를 바로 올려요";
}
// "○○에 올라가요" 처럼 문장 속에 넣는 계정 이름: 비었으면 "내 인스타그램"(그 앞에 점도 조사도 남지 않는다)
export const instaTarget = (st: InstaState | null | undefined): string => accountOf(st) || "내 인스타그램";

// 유튜브 올리기가 하루 한도에 걸렸다: 서버가 429 와 {"error": "youtube_quota"} 로 답한다(appsvc 의 오류에 code 로 들어온다)
export const YOUTUBE_QUOTA_TEXT = "오늘 유튜브 올리기 한도가 다 찼어요. 내일 다시 해 주세요.";
export const isYoutubeQuota = (e: unknown): boolean => (e as { code?: unknown } | null | undefined)?.code === "youtube_quota";

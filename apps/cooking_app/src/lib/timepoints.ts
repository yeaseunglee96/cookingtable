// 시간 비례 포인트 (S15P31E109-839, 사용자 결정 2026-11-16): 승인된 영상 길이만큼 쌓이는 포인트. 영상 1시간 = 1,000p,
// 초 단위 비례(21분 = 350p). 서버(V52__time_points.sql)가 소수 6자리까지 저장하고, 화면은 반올림해 "p"로만 보여 준다.
// 원화 환산 비율은 아직 정하지 않았다: 원(₩) 표시·출금·선물은 없다. 기존 "편당 원" 리워드(cashpoints.ts)와는 다른 장부다.
// Pure, so it is unit tested (tests/timepoints.test.ts).
import type { Campaign, RewardSubmission, RewardsMe } from "./cashpoints";

export const DEFAULT_POINTS_PER_HOUR = 1000;

// 어떤 디자인 안을 쓰는지 한곳에서 바꾼다. 시안: docs/handoffs/S15P31E109-839/design-options/ (요소마다 A·B·C).
// 사용자 선택(2026-11-16): 요약 C, 내역 줄 A, 환산 안내 B, 신청 안내 C.
export type DesignChoice = "A" | "B" | "C";
export const TIME_POINTS_DESIGN: { summary: DesignChoice; row: DesignChoice; note: DesignChoice; apply: DesignChoice } = {
  summary: "C", row: "A", note: "B", apply: "C",
};

export type TimeBalance = { pending: number; confirmed: number; video_seconds: number; exchange_rate?: number | null };

// numeric 은 JSON 에 숫자로 오지만 문자열로 와도 읽는다
const num = (v: unknown) => { const n = Number(v); return Number.isFinite(n) ? n : 0; };

export const isTimeCampaign = (c: Pick<Campaign, "reward_unit"> | null | undefined) => c?.reward_unit === "points_per_hour";
export const isTimeSubmission = (x: Pick<RewardSubmission, "reward_unit" | "time_points">) =>
  x.reward_unit === "points_per_hour" || x.time_points != null;

// 영상 길이(초) → 포인트. 서버와 같은 셈(round(초 × 비율 / 3600, 6)). 신청 전 미리보기용이며 최종값은 서버가 잰 길이로 정한다.
export function pointsFor(seconds: number, perHour: number = DEFAULT_POINTS_PER_HOUR): number {
  const p = (Math.max(0, num(seconds)) * num(perHour)) / 3600;
  return Math.round(p * 1e6) / 1e6;
}

// "350p", "1,384p": 화면에는 반올림한 정수만. 원 표시는 하지 않는다.
export const pointText = (n: number) => `${Math.round(num(n)).toLocaleString("ko-KR")}p`;

// 영상 시간: 2010 → "33분 30초", 3725 → "1시간 2분 5초", 45.4 → "45초". 소수 초는 반올림.
export function durationText(seconds: number): string {
  const t = Math.max(0, Math.round(num(seconds)));
  const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), s = t % 60;
  const parts = [h ? `${h}시간` : "", m ? `${m}분` : "", s ? `${s}초` : ""].filter(Boolean);
  return parts.length ? parts.join(" ") : "0초";
}

// "1시간에 1,000p, 1분에 약 17p"
export function rateText(perHour: number = DEFAULT_POINTS_PER_HOUR): string {
  return `영상 1시간에 ${pointText(perHour)}, 1분에 약 ${pointText(perHour / 60)}`;
}

// 서버가 아직 time_points 를 모르면(구버전) null: 화면은 시간 비례 칸을 그리지 않는다
export function timeBalance(me: RewardsMe | null | undefined): TimeBalance | null {
  const t = me?.time_points;
  if (!t) return null;
  return { pending: num(t.pending), confirmed: num(t.confirmed), video_seconds: num(t.video_seconds), exchange_rate: t.exchange_rate ?? null };
}

export type TimeSummary = { total: number; confirmed: number; pending: number; seconds: number; reviewCount: number; nextHourLeft: number };
export function summarizeTime(me: RewardsMe): TimeSummary | null {
  const b = timeBalance(me);
  if (!b) return null;
  const subs = (me.submissions ?? []).filter(isTimeSubmission);
  const rem = b.video_seconds % 3600;
  return {
    total: b.confirmed + b.pending, confirmed: b.confirmed, pending: b.pending, seconds: b.video_seconds,
    reviewCount: subs.filter((x) => x.state === "in_review").length,
    nextHourLeft: rem === 0 && b.video_seconds > 0 ? 0 : 3600 - rem,
  };
}

// 이 화면에 시간 비례 칸을 보일지: 지금 캠페인이 시간 비례이거나, 이미 시간 비례로 낸 영상이 있을 때
export function showsTimePoints(me: RewardsMe | null | undefined): boolean {
  if (!me || !timeBalance(me)) return false;
  return isTimeCampaign(me.campaign) || (me.submissions ?? []).some(isTimeSubmission);
}

// 원화(편당 금액) 칸을 계속 보일지: 원화가 남아 있거나 원화 캠페인 기록이 있을 때. 시간 비례만 쓰는 사람에게는 원을 보이지 않는다.
export function showsWon(me: RewardsMe | null | undefined): boolean {
  if (!me) return false;
  if (!showsTimePoints(me)) return true;   // 지금까지의 화면 그대로
  return num(me.available) > 0 || num(me.pending) > 0 || (me.payouts ?? []).length > 0 || (me.bonuses ?? []).length > 0
    || (me.submissions ?? []).some((x) => !isTimeSubmission(x) && x.state !== "screened_out")
    || (!!me.campaign && !isTimeCampaign(me.campaign));
}

export const TIME_STATE_LABEL: Record<string, string> = {
  in_review: "심사 중", approved: "확정 대기", released: "확정", rejected: "인정 안 됨", revoked: "취소됨", screened_out: "대상 아님",
};

export type TimeRow = { id: string; clientId: string; title: string; tag: string; at: string; until: string | null; seconds: number | null; points: number | null };
export function timeHistory(me: RewardsMe, dish: (clientId: string) => string): TimeRow[] {
  return (me.submissions ?? []).filter(isTimeSubmission).map((x) => ({
    id: x.submission_id, clientId: x.client_id, title: `${dish(x.client_id)} 영상`, tag: TIME_STATE_LABEL[x.state] ?? x.state, at: x.submitted_at,
    until: x.state === "approved" ? x.release_after ?? null : null,
    seconds: x.duration_s == null ? null : num(x.duration_s),
    // 심사 중·거절·대상 아님은 포인트가 없다. 회수된 것도 표시하지 않는다
    points: x.time_points != null && (x.state === "approved" || x.state === "released") ? num(x.time_points) : null,
  })).sort((a, b) => b.at.localeCompare(a.at));
}

// 환산 미정 안내. "나중에 돈으로 바꿔 준다"고 약속하지 않는다(조율 세션 결정 2026-11-16).
export const CONVERSION_TITLE = "포인트 가치는 아직 정해지지 않았어요";
export const CONVERSION_BODY = "포인트를 원으로 바꾸는 비율은 영상 데이터 판매가 시작되면 정해져요. 지금은 정해져 있지 않고, 포인트를 꺼내거나 다른 사람에게 줄 수 없어요.";

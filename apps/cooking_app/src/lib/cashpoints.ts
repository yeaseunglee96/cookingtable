// 포인트 (현금성 리워드, S15P31E109-484 서버) for the 5060 points screen, S15P31E109-507 D9-B / D10-B.
// The server keeps three steps: a video in review (no amount yet), an approved amount waiting until its date
// (account.pending), and an amount you can take (account.available, 1P = 1원, from min_payout up).
// The in-app 요리 점수 (badges, missions, ranking) is a different thing and is never shown in 원.
// S15P31E109-510 (handed over by 모진성, 11-09): applying a record, bonus rewards, the payout account and payouts.
// Pure, so it is unit tested; the network calls are in appsvc.ts.
import type { Rec } from "./types";

export type RewardCheck = { name: string; passed: boolean; value?: string | null };
export type RewardSubmission = {
  submission_id: string; client_id: string;
  state: "screened_out" | "in_review" | "approved" | "rejected" | "revoked" | "released" | string;
  points: number | null; reason?: string | null; submitted_at: string; release_after?: string | null; released_at?: string | null;
  checks?: RewardCheck[];
  // S15P31E109-839: the campaign's unit, the video's length the server measured and, for points_per_hour, the points (timepoints.ts)
  duration_s?: number | string | null; time_points?: number | string | null; reward_unit?: "won_per_video" | "points_per_hour" | string;
};
// the POST /rewards/submissions answer: like a /rewards/me row but without client_id (모진성, checked on the real server)
export type RewardSubmitted = Omit<RewardSubmission, "client_id"> & { campaign_id?: string };
export type RewardBonus ={ bonus_id: string; kind: string; points: number; state: string; decided_at: string; release_after?: string | null; released_at?: string | null };
export type Payout = { payout_id: string; amount: number; tax_withheld?: number; net_paid?: number; state: string; failure_code?: string | null; requested_at: string; settled_at?: string | null };
export type Campaign = { reward_unit?: "won_per_video" | "points_per_hour"; points_per_hour?: number | string | null; evaluation_expires_at?: string | null; consent_basis?: "legacy_train" | "recruitment_only"; id: string; base_points: number; min_duration_s: number; min_steps: number; daily_cap: number; monthly_cap: number; hold_days: number; ends_at: string };
export type PayoutMethod = { bank_code: string; account_verified: boolean; adult_verified: boolean };
export type RewardsMe = {
  pending: number; available: number; min_payout: number; submissions: RewardSubmission[];
  campaign?: Campaign | null; bonuses?: RewardBonus[]; payouts?: Payout[]; payout_method?: PayoutMethod | null;
  // S15P31E109-839: points by video length, a separate balance with no won value yet (absent on an older server)
  time_points?: { pending: number | string; confirmed: number | string; video_seconds: number | string; exchange_rate?: number | null } | null;
};

export type CashSummary = {
  reviewCount: number;            // videos still in review (their amount is not decided yet)
  waiting: number;                // approved, waiting until its date
  waitingUntil: string | null;    // the earliest date an approved amount becomes available (YYYY-MM-DD, local)
  available: number;              // can be taken now
  min: number;                    // smallest amount that can be taken
  left: number;                   // how much more is needed to reach min (0 when reached)
};

export const STATE_LABEL: Record<string, string> = {
  in_review: "심사 중", approved: "확정 대기", released: "받을 수 있음", rejected: "지급 안 됨", revoked: "취소됨", screened_out: "대상 아님",
};
// extra rewards an operator gives after checking (names from 모진성's note)
export const BONUS_LABEL: Record<string, string> = { streak_7d: "7일 달성", community_popular: "커뮤니티 인기", external_views: "SNS 조회수" };
export const PAYOUT_LABEL: Record<string, string> = {
  requested: "신청함", approved: "승인됨", sending: "보내는 중", paid: "받음", failed: "실패 · 포인트 돌려받음", cancelled: "취소",
};
// the server's automatic gates, said as what to do. G2 (the shortest video) is not here: its length is the campaign's, see failedGates
export const GATE_LABEL: Record<string, string> = {
  G0_campaign_open: "지금은 받는 기간이 아니에요", G1_consent: "이전 캠페인의 조건을 확인해 주세요", G1_recruitment_basis: "모집 참여 조건을 확인해 주세요",
  G3_first_video: "이미 낸 영상이에요",
  G4_steps: "단계를 하나씩 확인해 주세요", G5_caps: "오늘(또는 이번 달) 낼 수 있는 수를 넘었어요",
};
// the campaign's shortest video when the app has not heard it yet (the server's default, V11__reward.sql)
export const DEFAULT_MIN_DURATION_S = 60;

// a length as the campaign has it: 60 → "1분", 90 → "1분 30초", 45 → "45초". It used to be rounded to whole minutes, so a
// 90-second minimum read "2분"; a part of a second counts up, so the text never asks for less than the server does
export function lengthText(sec: number): string {
  const total = Math.max(0, Math.ceil(Number(sec) || 0));
  const m = Math.floor(total / 60), r = total % 60;
  return m && r ? `${m}분 ${r}초` : m ? `${m}분` : `${r}초`;
}
const ERROR_TEXT: Record<string, string> = {
  rewards_closed: "지금은 리워드를 받지 않아요", upload_required: "영상을 먼저 올려 주세요", upload_not_found: "올린 영상을 찾지 못했어요",
  upload_not_yours: "내가 올린 영상이 아니에요", record_not_found: "서버에 이 기록이 없어요. 잠시 뒤 다시 해 주세요",
  analysis_not_finished: "영상 분석이 끝나면 낼 수 있어요", no_open_campaign: "지금은 받는 기간이 아니에요", duplicate_video: "이미 낸 영상이에요",
  request_service_unreachable: "서버에 연결하지 못했어요. 잠시 뒤 다시 해 주세요", request_service_error: "서버에 연결하지 못했어요. 잠시 뒤 다시 해 주세요",
  payout_not_configured: "지금은 계좌를 등록할 수 없어요", below_minimum: "최소 금액부터 받을 수 있어요", insufficient_points: "받을 수 있는 포인트보다 많아요",
  payout_method_unverified: "계좌 확인이 끝나면 받을 수 있어요", adult_verification_required: "본인 확인(성인)이 끝나면 받을 수 있어요",
  budget_exhausted: "이번 리워드 예산이 모두 나갔어요",
  evaluation_video_unmatched: "신청할 평가 영상을 다시 확인해 주세요",
  quality_rating_required: "AI 결과의 구간·라벨링 품질 평가를 저장하고 다시 신청해 주세요",
};
// one message for a refused call; an unknown code (or a network failure) gets the general one
export function rewardError(code: string | undefined, min = 0): string {
  if (code === "below_minimum" && min) return `${won(min)}부터 받을 수 있어요`;
  return (code && ERROR_TEXT[code]) || "잠시 뒤 다시 해 주세요";
}

const day = (iso: string) => {
  const d = new Date(iso);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

export function summarize(me: RewardsMe): CashSummary {
  const subs = me.submissions ?? [];
  // approved bonuses wait for their date like approved videos (the amounts are already in account.pending)
  const waitingItems = [...subs.filter((x) => x.state === "approved"), ...(me.bonuses ?? []).filter((b) => b.state === "approved")];
  const dates = waitingItems.filter((x) => x.release_after).map((x) => day(x.release_after!)).sort();
  const available = Number(me.available) || 0, min = Number(me.min_payout) || 0;
  return {
    reviewCount: subs.filter((x) => x.state === "in_review").length,
    waiting: Number(me.pending) || 0,
    waitingUntil: dates[0] ?? null,
    available, min, left: Math.max(0, min - available),
  };
}

// the 내역 list: videos, bonuses and payouts together, newest first
export type HistoryRow = { id: string; kind: "video" | "bonus" | "payout"; title: string; tag: string; at: string; until?: string | null; amount: number | null; sign: 1 | -1 };
export function history(me: RewardsMe, dish: (clientId: string) => string): HistoryRow[] {
  const rows: HistoryRow[] = [
    ...(me.submissions ?? []).map((x): HistoryRow => ({ id: x.submission_id, kind: "video", title: `${dish(x.client_id)} 영상`, tag: STATE_LABEL[x.state] ?? x.state,
      at: x.submitted_at, until: x.state === "approved" ? x.release_after : null, amount: x.points, sign: 1 })),
    ...(me.bonuses ?? []).map((b): HistoryRow => ({ id: b.bonus_id, kind: "bonus", title: `추가 리워드 · ${BONUS_LABEL[b.kind] ?? b.kind}`, tag: STATE_LABEL[b.state] ?? b.state,
      at: b.decided_at, until: b.state === "approved" ? b.release_after : null, amount: b.points, sign: 1 })),
    ...(me.payouts ?? []).map((p): HistoryRow => ({ id: p.payout_id, kind: "payout", title: "받기", tag: PAYOUT_LABEL[p.state] ?? p.state,
      at: p.requested_at, until: null, amount: p.amount, sign: -1 })),
  ];
  return rows.sort((a, b) => b.at.localeCompare(a.at));
}

// 신청 전에 영상 업로드·길이·단계 확인을 살피며 모집 정책은 별도로 확인한다.
// The server still decides (G0, G3, G5 and the real video length are only known there).
export type Gate = { id: string; ok: boolean; label: string; fix: string };
export function applyChecks(r: Rec, c: Pick<Campaign, "min_duration_s" | "min_steps"> | null | undefined): Gate[] {
  const minDur = c?.min_duration_s ?? DEFAULT_MIN_DURATION_S, minSteps = c?.min_steps ?? 3;
  return [
    { id: "upload", ok: !!r.upload?.request_id, label: "영상을 서버에 올렸어요", fix: "영상을 먼저 올려 주세요" },
    { id: "G2", ok: r.duration >= minDur, label: `${lengthText(minDur)} 넘는 영상이에요`, fix: `${lengthText(minDur)} 넘는 영상만 받을 수 있어요` },
    { id: "G4", ok: r.steps.length >= minSteps && r.confirmMode === "step", label: `단계 ${minSteps}개 이상을 하나씩 확인했어요`,
      fix: r.steps.length < minSteps ? `단계가 ${minSteps}개 이상이어야 해요` : "'모두 맞아요' 대신 단계를 하나씩 확인한 기록만 받을 수 있어요" },
  ];
}

// gates a screened-out submission failed, said in words ("G4_steps,G1_consent" or checks[]). minDurationS: the campaign's shortest
// video (G2 says it in its own length, not a fixed "1분"); without it the default is used
export function failedGates(x: Pick<RewardSubmission, "reason" | "checks">, minDurationS?: number | null): string[] {
  const names = x.checks?.length ? x.checks.filter((c) => !c.passed).map((c) => c.name) : (x.reason ?? "").split(",").map((t) => t.trim()).filter(Boolean);
  return names.map((n) => (n === "G2_min_duration" ? `${lengthText(minDurationS ?? DEFAULT_MIN_DURATION_S)} 넘는 영상만 받을 수 있어요` : GATE_LABEL[n] ?? n));
}

// banks for the payout account (금융결제원 3-digit codes)
export const BANKS: [string, string][] = [
  ["004", "KB국민"], ["088", "신한"], ["020", "우리"], ["081", "하나"], ["011", "NH농협"], ["003", "IBK기업"],
  ["090", "카카오뱅크"], ["092", "토스뱅크"], ["089", "케이뱅크"], ["071", "우체국"], ["023", "SC제일"], ["045", "새마을금고"],
];
export const bankName = (code: string) => BANKS.find(([c]) => c === code)?.[1] ?? `은행 ${code}`;
export const validAccount = (bank: string, number: string, holder: string) =>
  /^[0-9]{3}$/.test(bank) && /^[0-9]{6,20}$/.test(number) && holder.trim().length >= 1 && holder.trim().length <= 40;

// "3,200원" — cash is always said in 원 (D10-B: '포인트 ○○원'), so it never reads like the 요리 점수
export const won = (n: number) => `${Math.round(n).toLocaleString("ko-KR")}원`;
// "11월 14일"
export const monthDay = (ymd: string) => `${Number(ymd.slice(5, 7))}월 ${Number(ymd.slice(8, 10))}일`;

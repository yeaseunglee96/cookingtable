// 리워드 운영 (S15P31E109-510, operator side of the 484 server /admin/rewards/*): review, payout approval, extra rewards and
// the books. Only a login with the ADMIN role gets answers; everyone else gets 403 and never sees the screen.
// Pure, so it is unit tested; the network calls are in appsvc.ts.
import { BONUS_LABEL, GATE_LABEL, won, type RewardCheck } from "./cashpoints";

export type ReviewRow = {
  submission_id: string; campaign_id: string; nickname: string; client_id: string; dish: string | null;
  request_id: string | null; duration_s: number | string | null; submitted_at: string; checks: RewardCheck[];
};
export type AdminPayout = {
  payout_id: string; user_id: string; amount: number; tax_withheld?: number | null; net_paid?: number | null; state: string;
  provider?: string | null; provider_ref?: string | null; failure_code?: string | null; requested_at: string; settled_at?: string | null;
};
export type AdminBonus = {
  bonus_id: string; campaign_id: string; nickname: string; user_id: string; kind: string; achievement_key: string;
  evidence_url?: string | null; evidence_metric?: number | null; evidence_note: string; points: number; state: string;
  decided_by: string; decided_at: string; release_after?: string | null;
};
export type Evidence = {
  best_streak_days: number; recent_record_days: string[];
  published_posts: { provider: string; target_url: string | null; created_at: string }[];
  bonuses: { bonus_id: string; kind: string; achievement_key: string; points: number; state: string; decided_at: string }[];
  community_metric: number | null;
};
export type Reconcile = { ok: boolean; mismatches: Record<string, unknown>[]; stuck_sending: { payout_id: string; requested_at: string }[] };
export type BonusKind = "streak_7d" | "community_popular" | "external_views";
export type BonusForm = {
  user_id: string; kind: BonusKind | ""; achievement_key: string; evidence_url: string; evidence_metric: string; evidence_note: string; points: string;
};
export type CampaignForm = {
  id: string; rules_version: string; base_points: string; budget: string; starts_at: string; ends_at: string; hold_days: string;
  daily_cap: string; monthly_cap: string;
};
// 2026-11-10 (진미리): the company must not be on the hook for an open-ended amount. The budget is the hard ceiling (the
// server refuses past it), and the per-person caps start low; the amount per video is the team's decision (11-09: 1,000P
// was the example), so the form has no default for it.
export const CAMPAIGN_DEFAULTS = { daily_cap: "1", monthly_cap: "4", hold_days: "7" };

// what a campaign can cost at most, said before it is made
export type CampaignCost = { perPersonMonth: number; maxVideos: number; budget: number };
export function campaignCost(f: CampaignForm): CampaignCost | null {
  const base = posInt(f.base_points), budget = posInt(f.budget), month = posInt(f.monthly_cap || CAMPAIGN_DEFAULTS.monthly_cap);
  if (!(base >= 1 && base <= 50_000) || !(budget >= base) || !(month >= 1)) return null;
  return { perPersonMonth: base * month, maxVideos: Math.floor(budget / base), budget };
}

export const BONUS_KINDS: BonusKind[] = ["streak_7d", "community_popular", "external_views"];
export const PAYOUT_TABS: [string, string][] = [["requested", "승인 기다림"], ["approved", "승인함"], ["sending", "보내는 중"], ["failed", "실패"], ["paid", "보냄"], ["cancelled", "취소함"]];

// one check result line for the review list: "통과 · 영상 길이 (95.2)"
export function checkLine(c: RewardCheck): string {
  const name = GATE_NAME[c.name] ?? GATE_LABEL[c.name] ?? c.name;
  return `${c.passed ? "통과" : "미달"} · ${name}${c.value != null && c.value !== "" ? ` (${c.value})` : ""}`;
}
const GATE_NAME: Record<string, string> = {
  G0_campaign_open: "리워드 기간", G1_consent: "학습 활용 동의", G1_recruitment_basis: "모집 참여 기준", G2_min_duration: "영상 길이", G3_first_video: "처음 낸 영상",
  G4_steps: "단계별 확인", G5_caps: "하루·한 달 제출 수",
};

export const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const posInt = (t: string) => /^[0-9]+$/.test(t.trim()) ? Number(t.trim()) : NaN;

// the bonus form says what is still missing before the server would take it (the same limits the server checks)
export function bonusProblems(f: BonusForm): string[] {
  const out: string[] = [];
  if (!UUID_RE.test(f.user_id.trim())) out.push("받을 사람의 사용자 ID(UUID)를 넣어 주세요");
  if (!BONUS_KINDS.includes(f.kind as BonusKind)) out.push("추가 리워드 종류를 골라 주세요");
  if (!f.achievement_key.trim() || f.achievement_key.trim().length > 200) out.push("달성 구분(예: 2026-11-03~09)을 넣어 주세요");
  if (f.evidence_url.trim() && !/^https:\/\/\S{1,500}$/.test(f.evidence_url.trim())) out.push("근거 주소는 https:// 로 시작해야 해요");
  if (f.evidence_metric.trim() && Number.isNaN(posInt(f.evidence_metric))) out.push("근거 수치는 0 이상 정수로 넣어 주세요");
  if (!f.evidence_note.trim() || f.evidence_note.trim().length > 500) out.push("무엇을 확인했는지 적어 주세요(500자까지)");
  const p = posInt(f.points);
  if (!(p >= 1 && p <= 50_000)) out.push("포인트는 1~50,000 사이로 넣어 주세요");
  return out;
}
export function bonusBody(f: BonusForm, bonusId: string) {
  return {
    bonus_id: bonusId, user_id: f.user_id.trim(), kind: f.kind, achievement_key: f.achievement_key.trim(),
    evidence_url: f.evidence_url.trim() || null, evidence_metric: f.evidence_metric.trim() ? posInt(f.evidence_metric) : null,
    evidence_note: f.evidence_note.trim(), points: posInt(f.points),
  };
}

// campaign: a new row fixes the rules (the server never edits one). Dates are typed as YYYY-MM-DD in Korean time.
export function campaignProblems(f: CampaignForm): string[] {
  const out: string[] = [];
  if (!/^[A-Za-z0-9_.-]{1,40}$/.test(f.id.trim())) out.push("캠페인 ID는 영문·숫자·_.- 40자까지예요");
  if (!f.rules_version.trim() || f.rules_version.trim().length > 40) out.push("기준 버전을 넣어 주세요");
  const base = posInt(f.base_points);
  if (!(base >= 1 && base <= 50_000)) out.push("영상 한 편 포인트를 1~50,000 사이로 넣어 주세요");
  if (!(posInt(f.budget) >= 1)) out.push("전체 예산을 넣어 주세요");
  else if (base >= 1 && posInt(f.budget) < base) out.push("예산이 영상 한 편 포인트보다 적어요");
  const day = posInt(f.daily_cap || CAMPAIGN_DEFAULTS.daily_cap), month = posInt(f.monthly_cap || CAMPAIGN_DEFAULTS.monthly_cap);
  if (!(day >= 1 && day <= 100)) out.push("하루에 낼 수 있는 수는 1~100편이에요");
  if (!(month >= 1 && month <= 1000)) out.push("한 달에 낼 수 있는 수는 1~1000편이에요");
  else if (day >= 1 && month < day) out.push("한 달 한도가 하루 한도보다 작아요");
  const s = kstStart(f.starts_at), e = kstStart(f.ends_at);
  if (!s || !e) out.push("기간은 YYYY-MM-DD로 넣어 주세요");
  else if (e < s) out.push("끝나는 날이 시작일보다 앞이에요");
  const h = f.hold_days.trim() ? posInt(f.hold_days) : 7;
  if (!(h >= 0 && h <= 90)) out.push("확정까지 기다리는 날은 0~90일이에요");
  return out;
}
export function campaignBody(f: CampaignForm) {
  return {
    id: f.id.trim(), rules_version: f.rules_version.trim(), base_points: posInt(f.base_points), budget: posInt(f.budget),
    starts_at: kstStart(f.starts_at), ends_at: kstDayAfter(f.ends_at), hold_days: f.hold_days.trim() ? posInt(f.hold_days) : 7,
    daily_cap: posInt(f.daily_cap || CAMPAIGN_DEFAULTS.daily_cap), monthly_cap: posInt(f.monthly_cap || CAMPAIGN_DEFAULTS.monthly_cap),
  };
}
// "2026-11-10" → "2026-11-10T00:00:00+09:00" (null when it is not a real date)
export function kstStart(ymd: string): string | null {
  const t = ymd.trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(t)) return null;
  const [y, m, d] = t.split("-").map(Number);
  const u = new Date(Date.UTC(y, m - 1, d));   // 2026-02-30 rolls over to March, so it is caught here
  return u.getUTCFullYear() === y && u.getUTCMonth() === m - 1 && u.getUTCDate() === d ? `${t}T00:00:00+09:00` : null;
}

// -510 review (모진성): the server keeps a campaign open while ends_at > now, so "끝나는 날 12-31" is sent as
// 2027-01-01 0시 and the last day can still be used. null when it is not a real date
export function kstDayAfter(ymd: string): string | null {
  if (!kstStart(ymd)) return null;
  const [y, m, d] = ymd.trim().split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + 1)).toISOString().slice(0, 10) + "T00:00:00+09:00";
}

// the payout row in words: "12,000원 · 세금 0원 · 실제 12,000원"
export function payoutLine(p: Pick<AdminPayout, "amount" | "tax_withheld" | "net_paid">): string {
  const parts = [won(p.amount)];
  if (p.tax_withheld != null) parts.push(`세금 ${won(p.tax_withheld)}`);
  if (p.net_paid != null) parts.push(`실제 ${won(p.net_paid)}`);
  return parts.join(" · ");
}
export const bonusKindLabel = (k: string) => BONUS_LABEL[k] ?? k;
// operator refusals that have their own words; the rest fall back to the code itself so nothing is hidden from the operator
const ADMIN_ERROR: Record<string, string> = {
  rewards_closed: "서버의 리워드 기능이 꺼져 있어요", campaign_exists: "같은 ID의 캠페인이 이미 있어요", no_open_campaign: "지금 열린 캠페인이 없어요",
  bonus_already_granted: "같은 사람·종류·달성 구분으로 이미 줬어요", no_payout_method: "이 사람은 계좌를 등록하지 않았어요",
  budget_exhausted: "예산이 모두 나갔어요", rule_violation: "규칙에 맞지 않아요(금액 상한·잔액을 확인해 주세요)", wrong_state: "이미 처리됐거나 지금 상태에서는 할 수 없어요",
  record_not_owned: "그 기록은 이 사람의 것이 아니에요", no_bonus: "추가 리워드를 찾지 못했어요", no_campaign: "캠페인을 찾지 못했어요",
  no_submission: "그 신청을 찾지 못했어요. ID를 확인해 주세요", no_payout: "그 출금 신청을 찾지 못했어요. ID를 확인해 주세요",
};
// -510 review: only the server's own refusals carry a code; a 400/500 from Spring puts words like "Bad Request" in `error`
const isCode = (c: unknown): c is string => typeof c === "string" && /^[a-z_]+$/.test(c);
export function adminError(e: unknown): string {
  const x = e as { code?: string; status?: number };
  if (x?.status === 403) return "운영자 로그인만 할 수 있어요";
  if (isCode(x?.code)) return ADMIN_ERROR[x.code] ?? `처리하지 못했어요 (${x.code})`;
  if (x?.status === 400) return "서버가 입력값을 받지 않았어요. 칸을 다시 확인해 주세요";
  if (x?.status === 404) return "찾지 못했어요. ID를 확인해 주세요";
  if (x?.status && x.status >= 500) return `서버에서 처리하지 못했어요 (${x.status}). 잠시 뒤 다시 해 주세요`;
  return "서버에 연결하지 못했어요. 잠시 뒤 다시 해 주세요";
}

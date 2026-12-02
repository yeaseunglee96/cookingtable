// 모집 리워드 진행·지급 (S15P31E109-932, 장효준 확정 A안). 모집에 신청한 사람에게 영상마다 지금 어디까지 왔는지와 받을 돈을 보여 준다.
// 서버(GET /participation/me/rewards, S15P31E109-930·931)가 영상마다 상태를 준다:
//   reading(AI 판독 중) → queue·held(운영자가 확인 중) → paid(운영자가 [지급], 받을 돈) → sent(운영자가 네이버페이로 보냄, "받음")
//   또는 rejected(지급 안 됨). 1편 1만 원, 1인 최대 3편.
//   단계가 끝내 나오지 않은 영상은 not_cooking(AI가 요리 영상이 아니라고 봄), read_failed(판독 실패·멈춤)로 따로 온다(S15P31E109-930 후속).
// 이 파일은 React Native 없이 돌아가는 순수 함수만 둔다(tests/participationrewards.test.ts). 네트워크는 appsvc.ts, 휴대폰 알림은 rewardNotice.ts.
import type { AnalysisPhase, AnalysisPointer, AnalysisView } from "./durableAnalysis";

export type RewardState = "reading" | "not_cooking" | "read_failed" | "queue" | "held" | "rejected" | "paid" | "sent";
/** dish: the record's name on the server (S15P31E109-938), for a record this phone does not have; null from an older server */
export type RewardItem = { client_id: string; state: RewardState; amount_won: number; decided_at: string | null; sent_at: string | null; dish: string | null };
export type ParticipationRewards = {
  enrolled: boolean;
  amount_won: number;
  max_per_person: number;
  totals: { paid_won: number; sent_won: number; reviewing: number; paid: number; sent: number };
  items: RewardItem[];
};

const STATES: readonly RewardState[] = ["reading", "not_cooking", "read_failed", "queue", "held", "rejected", "paid", "sent"];
const num = (v: unknown, fallback = 0) => (typeof v === "number" && Number.isFinite(v) ? v : typeof v === "string" && v.trim() && Number.isFinite(Number(v)) ? Number(v) : fallback);
const str = (v: unknown) => (typeof v === "string" && v ? v : null);

/** 서버 답을 화면이 믿고 쓸 모양으로 바꾼다. 모양이 다르면(옛 서버, 다른 응답) null: 화면은 리워드 표시를 조용히 숨긴다 */
export function parseParticipationRewards(raw: unknown): ParticipationRewards | null {
  if (!raw || typeof raw !== "object") return null;
  const r = raw as Record<string, unknown>;
  if (typeof r.enrolled !== "boolean") return null;
  const amount = num(r.amount_won, 10000);
  const items: RewardItem[] = (Array.isArray(r.items) ? r.items : []).flatMap((x): RewardItem[] => {
    if (!x || typeof x !== "object") return [];
    const i = x as Record<string, unknown>;
    const id = str(i.client_id), state = i.state as RewardState;
    if (!id || !STATES.includes(state)) return [];
    return [{ client_id: id, state, amount_won: num(i.amount_won, amount), decided_at: str(i.decided_at), sent_at: str(i.sent_at), dish: str(i.dish)?.trim() || null }];
  });
  const t = (r.totals && typeof r.totals === "object" ? r.totals : {}) as Record<string, unknown>;
  const count = (...s: RewardState[]) => items.filter((i) => s.includes(i.state)).length;
  const sumOf = (s: RewardState) => items.filter((i) => i.state === s).reduce((a, i) => a + i.amount_won, 0);
  return {
    enrolled: r.enrolled,
    amount_won: amount,
    max_per_person: num(r.max_per_person, 3),
    // totals가 없으면 items로 센다(서버가 같은 규칙으로 센 값이 있으면 그것을 쓴다)
    totals: {
      paid_won: num(t.paid_won, sumOf("paid")), sent_won: num(t.sent_won, sumOf("sent")),
      reviewing: num(t.reviewing, count("queue", "held")), paid: num(t.paid, count("paid")), sent: num(t.sent, count("sent")),
    },
    items: r.enrolled ? items : [],
  };
}

export type ChipTone = "plain" | "brand" | "green";
export type Chip = { label: string; tone: ChipTone };

/** 영상 한 편의 상태 칩 문구(A안). 모집 신청을 안 한 사람에게는 부르지 않는다 */
export function rewardChip(state: RewardState): Chip {
  switch (state) {
    case "reading": return { label: "AI 판독 중", tone: "plain" };
    case "not_cooking": return { label: "요리 영상 아님", tone: "plain" };
    case "read_failed": return { label: "판독 실패", tone: "plain" };
    case "queue": case "held": return { label: "확인 중", tone: "brand" };
    case "paid": return { label: "1만 원 받을 예정", tone: "green" };
    case "sent": return { label: "받음", tone: "plain" };
    case "rejected": return { label: "지급 안 됨", tone: "plain" };
  }
}

/** 기록 id → 요리 이름: 이 휴대폰의 기록 이름, 없으면 서버가 준 이름(S15P31E109-938), 그것도 없으면 "요리" */
export function rewardDish(r: ParticipationRewards | null, local: (clientId: string) => string | undefined): (clientId: string) => string {
  return (id) => local(id) ?? r?.items.find((i) => i.client_id === id)?.dish ?? "요리";
}

/** 기록 id → 칩. 모집 참여자가 아니거나 답이 없으면 빈 지도(칩 없음) */
export function chipsByRecord(r: ParticipationRewards | null): Map<string, Chip> {
  if (!r?.enrolled) return new Map();
  return new Map(r.items.map((i) => [i.client_id, rewardChip(i.state)]));
}

/** 포인트 화면의 큰 숫자 "받을 포인트" = 지급된 것 + 이미 보낸 것(원) */
export const receivableWon = (r: ParticipationRewards) => r.totals.paid_won + r.totals.sent_won;

/** 세 칸: 확인 중 / 보내 드릴 것(paid) / 받음(sent), 각각 편 수 */
export const rewardCounts = (r: ParticipationRewards) => ({ reviewing: r.totals.reviewing, toSend: r.totals.paid, received: r.totals.sent });

/** "방금"으로 보여 줄 기간: 운영자가 [지급]을 누른 지 이만큼 안 된 것 */
export const JUST_PAID_MS = 12 * 60 * 60 * 1000;

/** 포인트 화면의 초록 배지 "+10,000원 방금 · 제육볶음". 최근 JUST_PAID_MS 안에 지급된(아직 안 보낸) 것이 없으면 null */
export function justPaidLine(r: ParticipationRewards, now: number, dish: (clientId: string) => string, won: (n: number) => string): string | null {
  const recent = r.items
    .filter((i) => i.state === "paid" && i.decided_at && now - Date.parse(i.decided_at) <= JUST_PAID_MS && now - Date.parse(i.decided_at) >= -60_000)
    .sort((a, b) => Date.parse(b.decided_at!) - Date.parse(a.decided_at!));
  if (!recent.length) return null;
  const sum = recent.reduce((a, i) => a + i.amount_won, 0);
  return `+${won(sum)} 방금 · ${dish(recent[0].client_id)}${recent.length > 1 ? ` 외 ${recent.length - 1}편` : ""}`;
}

// ── 지급 알림 ──────────────────────────────────────────────────────────────────
// 앱이 앞으로 올 때(홈·내 요리·포인트) 서버에 묻고, 이 휴대폰이 아직 알리지 않은 paid가 있으면 휴대폰 알림을 하나 띄운다.
// 알린 paid 기록 id는 계정마다 휴대폰에 남긴다(rewardNotice.ts). 한 번 확인에 알림은 많아야 하나: 여러 편이면 묶는다.
// 이 휴대폰에서 처음 확인할 때(알린 목록이 없음: 설치 직후, 앱을 다시 깐 뒤, S15P31E109-936 로그아웃이 휴대폰을 비운 뒤 다시 로그인)는 이미 paid인 것을
// 알림 없이 "알린 것"으로 적기만 한다. 방금(FIRST_LOOK_MS 안) 지급된 것만 알린다. S15P31E109-938 (장효준 실기기 11/17): 10,000원을 이미 받은 사람이
// 로그아웃 뒤 다시 로그인했고, 운영자가 한 편 더 지급하자 "20,000원이 들어왔어요"가 왔다(새로 받은 것은 10,000원). 목록이 비어 예전 지급까지 더했기 때문이다.
// sent(이미 받음)·queue 등은 알리지 않고, 이미 알린 id는 나중에 다시 paid가 돼도 다시 알리지 않는다. 알림 금액은 이번에 새로 알리는 것의 합뿐이다.
export const SEEN_KEEP = 100;
/** 알린 목록이 없을 때 그래도 알리는 지급: 운영자가 [지급]을 누른 지 이만큼 안 된 것(로그인 직후 막 들어온 돈을 놓치지 않게) */
export const FIRST_LOOK_MS = 10 * 60 * 1000;
export type Notice = { title: string; body: string };
export type NoticePlan = { seen: string[]; notice: Notice | null; changed: boolean };

const paidWithin = (i: RewardItem, now: number, ms: number) => {
  const at = i.decided_at ? Date.parse(i.decided_at) : NaN;
  return Number.isFinite(at) && now - at <= ms && now - at >= -60_000;
};

/**
 * 같은 지급 하나를 가리키는 열쇠: 기록 id + 지급 결정 시각(decided_at). S15P31E109-938 (장효준 보고 11/17): 운영자가 지급을 되돌렸다가(reopen) 다시
 * 지급하면 알림이 올 때도 안 올 때도 있었다. 목록이 기록 id만 기억해, 첫 지급을 이미 알렸으면 다시 지급해도 같은 id라 조용했고, 되돌리기 전까지 앱이
 * 한 번도 묻지 않았으면 그 id를 몰라 알렸다. 다시 지급하면 서버가 decided_at을 새로 찍으므로 결정마다 한 번씩 알리고, 같은 결정은 두 번 알리지 않는다.
 * 기록 id에는 "@"가 없다(서버가 [A-Za-z0-9_-]만 받는다). 옛 목록의 항목(id만)은 지금 그 id의 결정을 알린 것으로 읽고 새 열쇠로 바꿔 적는다:
 * 업데이트 직후 예전 지급을 다시 알리지 않고, 그 뒤 다시 지급된 것은 알린다.
 */
export const paidKey = (i: Pick<RewardItem, "client_id" | "decided_at">) => `${i.client_id}@${decisionStamp(i.decided_at)}`;
/** the decision time to the second, the same from the server's old text ("2026-11-17 03:12:00.123", the server runs in UTC) and from ISO
 *  ("2026-11-17T03:12:00.123Z", this MR): the server's change of format must not make every payment look new */
export function decisionStamp(at: string | null): string {
  const m = /^(\d{4})-(\d\d)-(\d\d)[ T](\d\d):(\d\d):(\d\d)/.exec(at ?? "");
  return m ? m.slice(1).join("") : at ?? "";
}

/** known: 이 계정에서 이미 알린 지급 열쇠(paidKey, 옛 형식은 기록 id만. null = 이 휴대폰에서 처음 확인) */
export function paidNoticePlan(r: ParticipationRewards | null, known: readonly string[] | null, dish: (clientId: string) => string, won: (n: number) => string,
                               now = Date.now()): NoticePlan {
  const before = known ?? [];
  if (!r?.enrolled) return { seen: [...before], notice: null, changed: false };
  const paid = r.items.filter((i) => i.state === "paid");
  const legacy = new Set(before.filter((k) => !k.includes("@")));
  // an old entry (the id only) stands for the decision the server shows now: written again as a key, not told
  const upgraded = paid.filter((i) => legacy.has(i.client_id) && !before.includes(paidKey(i)));
  const unseen = paid.filter((i) => !legacy.has(i.client_id) && !before.includes(paidKey(i)));
  // no list yet: every paid one is written down, and only the ones paid just now are told
  const fresh = known === null ? unseen.filter((i) => paidWithin(i, now, FIRST_LOOK_MS)) : unseen;
  const dropped = new Set(upgraded.map((i) => i.client_id));
  const seen = [...before.filter((k) => !dropped.has(k)), ...upgraded.map(paidKey), ...unseen.map(paidKey)].slice(-SEEN_KEEP);
  if (!fresh.length) return { seen, notice: null, changed: known === null || unseen.length > 0 || upgraded.length > 0 };
  const sum = fresh.reduce((a, i) => a + i.amount_won, 0);
  const first = dish(fresh[0].client_id);
  const body = fresh.length === 1 ? `${first} 영상이 확인됐어요. 눌러서 포인트 보기` : `${first} 외 ${fresh.length - 1}편이 확인됐어요. 눌러서 포인트 보기`;
  return { seen, notice: { title: `${won(sum)}이 들어왔어요`, body }, changed: true };
}

/** 알림을 눌렀을 때: 지급 알림이면 포인트 화면으로 간다(판독 알림은 request_id로 따로 처리) */
export const REWARD_NOTICE_KIND = "participation-reward";
export function isRewardNotice(data: unknown): boolean {
  return !!data && typeof data === "object" && (data as Record<string, unknown>).kind === REWARD_NOTICE_KIND;
}

// ── 내 요리 맨 위 "AI 판독 중" 줄 ────────────────────────────────────────────────
// 아직 저장되지 않은 영상(서버가 판독 중이거나 결과 확인을 기다리는 것)은 지금까지 홈 진행 카드에만 나왔다. 홈과 같은 출처(휴대폰에 남긴 분석 주소
// analysisPointers + 서버 상태 requestApi)를 써서 내 요리 위쪽에 한 줄씩 보인다. 누르면 홈 카드와 같은 분석 상태 화면으로 간다.

/** 내 요리 위에 보일 분석: 아직 저장 안 됐고, 서버가 받았거나 올린 영상이 있고, 하루(홈 카드가 저절로 사라지는 시간) 안에 시작한 것, 최근 것부터 많아야 limit개 */
export const READING_LIMIT = 3;
export const READING_SHOW_MS = 24 * 60 * 60 * 1000;
export function readingPointers(pointers: readonly AnalysisPointer[], saved: ReadonlySet<string>, now: number, limit = READING_LIMIT): AnalysisPointer[] {
  const seen = new Set<string>();
  return pointers.slice().reverse().filter((p) => {
    if (seen.has(p.recordId)) return false;
    seen.add(p.recordId);
    return !saved.has(p.recordId) && (!!p.requestId || !!p.inputRef) && now - Date.parse(p.createdAt) <= READING_SHOW_MS;
  }).slice(0, limit);
}

const GOING: readonly AnalysisPhase[] = ["uploading", "queued", "analysing", "publishing", "awaiting_steps"];
/** 판독 줄의 칩. 진행 중이면 "AI 판독 중", 요리 영상이 아니라고 끝났으면 "요리 영상 아님", 단계가 나왔으면 확인해 달라고, 멈췄으면 멈췄다고 */
export function readingChip(view: Pick<AnalysisView, "phase" | "notCooking">): Chip | null {
  if (view.notCooking) return { label: "요리 영상 아님", tone: "plain" };
  if (GOING.includes(view.phase)) return { label: "AI 판독 중", tone: "plain" };
  if (view.phase === "ready") return { label: "단계 확인하기", tone: "brand" };
  if (view.phase === "failed") return { label: "판독 멈춤", tone: "plain" };
  return null;   // cancelled: 줄을 보이지 않는다
}

/** 이 휴대폰에서 나누는 중인 단계 나누기(splitJobs): 끝나지 않았으면 판독 중, 다 나눴으면 확인하기, 요리 영상이 아니면 그렇게. 서버로 넘어간(sent) 것은 서버 줄이 맡는다 */
export function jobChip(end: { kind: string } | null): Chip | null {
  if (!end) return { label: "AI 판독 중", tone: "plain" };
  if (end.kind === "done") return { label: "단계 확인하기", tone: "brand" };
  if (end.kind === "not_cooking") return { label: "요리 영상 아님", tone: "plain" };
  return null;
}

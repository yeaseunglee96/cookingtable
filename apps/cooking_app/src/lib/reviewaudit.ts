// 전송 순서와 요청 크기를 순수 함수로 정해 재시도에서도 같은 경계를 사용한다.
import { noAnswer } from "./netfail";
export function auditBatches<T>(changes: T[]): T[][] {
  const out: T[][] = [];
  for (let i = 0; i < changes.length; i += 100) out.push(changes.slice(i, i + 100));
  return out;
}
type Waitable = { completion?: { sent?: boolean }; feedback?: { sent?: boolean; relabel?: boolean; requestSent?: boolean }[]; pendingPreviousClientId?: string };
/** 서버에 아직 들어가지 않은 확인 완료, 불만족 사유, 다시 판독 요청이 남은 검수 */
export function isWaiting(row: Waitable): boolean {
  return !!((row.completion && !row.completion.sent) || row.pendingPreviousClientId || row.feedback?.some(v => !v.sent || (v.relabel && !v.requestSent)));
}
export function nextPending<T extends Waitable>(rows: T[]): T | undefined {
  return rows.find(isWaiting) ?? rows.at(-1);
}
/** S15P31E109-852: 기다리는 검수가 남은 기록과 판독을 처음 나온 순서대로 한 번씩 고른다. 판독이 없는 손님 판독은 기기에만 둔다. */
export function waitingReviews(rows: (Waitable & { recordId: string; readId?: string })[]): { recordId: string; readId: string }[] {
  const out: { recordId: string; readId: string }[] = [];
  for (const row of rows) {
    if (!row.readId || !isWaiting(row) || out.some(x => x.recordId === row.recordId && x.readId === row.readId)) continue;
    out.push({ recordId: row.recordId, readId: row.readId });
  }
  return out;
}

// ---------- S15P31E109-857: 자동 재전송의 간격, 실패의 종류, 후속 답변 ----------
// -852 는 기다리는 확인 완료를 별점이 다시 보내지는 자리에서 다시 보낸다. 그 위에 (1) 후속 답변과 다시 나누기 요청도 고르고, (2) 실패를 "서버에 닿지 못함 / 서버가
// 거절 / 앱이 스스로 보류"로 가르고, (3) 거절된 기록의 다음 시도 시각을 정한다. 모두 순수 함수이고 시계는 받아서 쓴다. 기기에 저장하는 것은 없다.

/** 서버가 거절한 기록을 자동으로 다시 보내기 전에 기다리는 시간(밀리초). 거절될 때마다 한 칸씩 늘고 마지막 값이 반복된다.
 * 기기에 저장하지 않아 앱을 다시 켜면 처음부터다. 2026-11-16 의 422 는 서버 결함이었고 뒤에 고쳐졌으므로 어떤 거절도 영구로 보지 않는다. */
export const RESEND_PAUSES_MS = [60_000, 5 * 60_000, 30 * 60_000, 2 * 60 * 60_000];
export const resendPause = (tries: number): number => RESEND_PAUSES_MS[Math.min(Math.max(tries, 1), RESEND_PAUSES_MS.length) - 1];
export type Refusal = { tries: number; until: number; status?: number; code?: string };
/** 거절된 적이 없거나 기다릴 시간이 지났으면 지금 보낸다. 시계를 뒤로 돌려도 가장 긴 간격보다 오래 기다리지 않는다. */
export const resendDue = (refusal: Refusal | undefined, now: number): boolean => !refusal || now >= refusal.until || refusal.until - now > resendPause(RESEND_PAUSES_MS.length);
export function refusedAgain(previous: Refusal | undefined, now: number, why: { status?: number; code?: string }): Refusal {
  const tries = (previous?.tries ?? 0) + 1;
  return { tries, until: now + resendPause(tries), ...(why.status ? { status: why.status } : {}), ...(why.code ? { code: why.code } : {}) };
}

/** 다시 보내다 실패한 까닭.
 * unreachable: 서버에 닿지 못했다(연결 없음, 시간 초과). 이번 차례를 멈추고 다음 기회에 다시 한다.
 * refused: 서버가 상태 코드로 거절했다. 그 기록만 간격을 두고 다른 기록은 계속 보낸다.
 * held: 상태 코드 없이 앱이 스스로 보류했거나(다른 기기가 먼저 연 첫 검수와 영상이 다름 등) 로그인·계정 문제(401·403)다. 그 기록만 건너뛰고 간격은 두지 않는다(로그인이 바뀌면 바로 풀린다). */
export type ResendVerdict = "unreachable" | "refused" | "held";
export function resendVerdict(e: unknown): ResendVerdict {
  const x = (e ?? {}) as { status?: unknown; name?: unknown };
  if (noAnswer(e) || x.name === "AbortError" || x.name === "TimeoutError") return "unreachable";
  const status = typeof x.status === "number" ? x.status : 0;
  return status > 0 && status !== 401 && status !== 403 ? "refused" : "held";
}

type Satisfaction = "satisfied" | "dissatisfied";
type SecondRound = {
  recordId: string; readId?: string; reviewId?: string; ownerId?: string;
  feedback?: { relabel?: boolean; requestSent?: boolean }[];
  followup?: { resultEventId: string; satisfaction: Satisfaction; sent?: boolean };
  followups?: { resultEventId: string; satisfaction: Satisfaction; sent?: boolean }[];
  repeatRequests?: { resultEventId: string; comment: string; requestEventId?: string }[];
};
/** 후속 답변과 다시 나누기 요청이 매달리는 검수: 같은 기록·판독의 마지막 줄 중 서버 검수가 열렸고 다시 판독 요청이 접수된 것이다(reviewqueue 의 reviewRow 와 같은 선택). */
export function secondRoundRow<T extends SecondRound>(rows: T[], recordId: string, readId?: string): T | undefined {
  return rows.filter(x => x.recordId === recordId && x.readId === readId && x.reviewId && x.ownerId && x.feedback?.some(v => v.relabel && v.requestSent)).slice(-1)[0];
}
export type WaitingFollowups = { recordId: string; readId: string; answers: { resultEventId: string; satisfaction: Satisfaction }[]; requests: { resultEventId: string; comment: string }[] };
/** 서버에 아직 들어가지 않은 후속 답변("맘에 들어요/아쉬워요")과 끝나지 않은 다시 나누기 요청이 있는 기록과 판독을 처음 나온 순서대로 한 번씩 고른다. */
export function waitingFollowups(rows: SecondRound[]): WaitingFollowups[] {
  const out: WaitingFollowups[] = [], seen = new Set<string>();
  for (const row of rows) {
    if (!row.readId || seen.has(`${row.recordId}\n${row.readId}`)) continue;
    seen.add(`${row.recordId}\n${row.readId}`);
    const last = secondRoundRow(rows, row.recordId, row.readId);
    if (!last) continue;
    const answers = (last.followups ?? (last.followup ? [last.followup] : [])).filter(x => !x.sent).map(({ resultEventId, satisfaction }) => ({ resultEventId, satisfaction }));
    const requests = (last.repeatRequests ?? []).filter(x => !x.requestEventId).map(({ resultEventId, comment }) => ({ resultEventId, comment }));
    if (answers.length || requests.length) out.push({ recordId: row.recordId, readId: row.readId, answers, requests });
  }
  return out;
}

export function recoveryState<T>(current: T, before: T, after: T): "current" | "restore" | "conflict" {
  const value = JSON.stringify(current);
  if (value === JSON.stringify(after)) return "current";
  if (value === JSON.stringify(before)) return "restore";
  return "conflict";
}

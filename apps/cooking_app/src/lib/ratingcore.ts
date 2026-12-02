// 평가 모달 (S15P31E109-528, 장효준 11-09 요청): "AI가 나눈 단계가 맘에 드세요?" once, right after the first save of
// a record whose steps the server read (origin "read"). The answer goes to POST /records/{id}/ratings (!410) through
// readtrail.ratingBody (S15P31E109-527 !420), with the read_id when there is one.
// A rating waits on the phone until the record is on the server (it needs the step revision) and is sent again with the
// SAME client_rating_id and time, so a retry is stored once (the server answers duplicate:true).
// No React, no device APIs, so it is unit tested; rating.ts keeps the queue and makes the calls.
import type { Rec } from "./types";
import type { ProblemStep, RatingInput } from "./readtrail";

// why it was not good — the four 장효준 proposed, in words a 50~60s cook uses. Codes are the server's reason format
// (lowercase, digits, _). "나눈 위치" is one code: early/late is hard to say from a phone, and the steps saved with the
// rating already show where the person moved a boundary.
export const REASONS: [code: string, label: string][] = [
  ["missing_step", "빠진 단계가 있어요"],
  ["label_wrong", "단계 이름이 틀려요"],
  ["boundary_wrong", "나눈 위치가 이상해요"],
  ["extra_step", "없는 단계가 들어갔어요"],
];

export const LIKE = 2, DISLIKE = 1, SCALE = 2 as const;

/** the modal is for steps the AI made; a split by hand or the sample has nothing to rate */
export function shouldAsk(r: Pick<Rec, "origin" | "sample" | "id">, asked: readonly string[]): boolean {
  return r.origin === "read" && !r.sample && !asked.includes(r.id);
}

/** what the person chose, as the server's rating input (2-point scale) */
export function toInput(like: boolean, reasons: string[], comment: string, problems: ProblemStep[] = []): RatingInput {
  const known = new Set(REASONS.map(([c]) => c));
  const note = comment.trim().slice(0, 500);
  return {
    score: like ? LIKE : DISLIKE, scale: SCALE,
    reasons: like ? [] : [...new Set(reasons)].filter((x) => known.has(x)),
    ...(note && !like ? { comment: note } : {}),
    ...(problems.length && !like ? { problem_steps: problems } : {}),
  };
}

/** the steps the person picked, by number and the seconds they cover now: steps that exist, once each, in order */
export function problemSteps(steps: readonly { start: number; end: number }[], picked: readonly number[]): ProblemStep[] {
  return [...new Set(picked)].filter((i) => Number.isInteger(i) && i >= 0 && i < Math.min(steps.length, 100) && steps[i].end > steps[i].start)
    .sort((a, b) => a - b).map((i) => ({ index: i, start_s: steps[i].start, end_s: steps[i].end }));
}

// one answer waiting to be sent; at + nonce fix the client_rating_id and rated_at, so every retry is the same rating
export type Pending = { recId: string; resultKey?: string; ownerSubject?: string; snapshot?: Pick<Rec, "id" | "readId" | "origin" | "steps" | "firstSteps" | "stepRev" | "made" | "postVer" | "readModel">; input: RatingInput; at: string; nonce: string; tries: number };
export type RatingState = { asked: string[]; pending: Pending[]; responses?: { resultKey: string; ownerSubject?: string; input: RatingInput; at: string }[] };
export const EMPTY: RatingState = { asked: [], pending: [] };
export const MAX_TRIES = 20;

export function answered(s: RatingState, recId: string, p?: Omit<Pending, "recId" | "tries">): RatingState {
  return {
    asked: s.asked.includes(recId) ? s.asked : [...s.asked, recId].slice(-500),
    pending: p ? [...s.pending.filter((x) => (x.resultKey ?? x.recId) !== (p.resultKey ?? recId)), { recId, ...p, tries: 0 }] : s.pending,
  };
}

/** what to do with a pending rating after a refused or failed try (a success is "sent") */
export type Outcome = "sent" | "wait" | "retry" | "drop";
export function outcomeOf(status: number): Outcome {
  // not logged in / no network (0), or the server does not know this route yet (404, before !410 is deployed):
  // try later, without counting it as a failed try
  if (status === 404 || status === 0) return "wait";
  // a rating the server will never take (bad score/steps, not mine): keep trying would only repeat the refusal
  if (status === 400 || status === 403 || status === 422) return "drop";
  return "retry";   // 401 (login renewing), 409, 429, 5xx
}

export function afterTry(s: RatingState, recId: string, o: Outcome): RatingState {
  const pending = s.pending.flatMap((x) => {
    if (x.recId !== recId) return [x];
    if (o === "sent" || o === "drop") return [];
    const tries = o === "retry" ? x.tries + 1 : x.tries;
    return tries >= MAX_TRIES ? [] : [{ ...x, tries }];
  });
  return { ...s, pending };
}

/** a rating can go once the record is on the server: the step revision came back from saving the steps */
export const ready = (r: Pick<Rec, "stepRev"> | undefined) => !!r?.stepRev;

/** 두 품질을 독립적으로 보존한다. 평균이나 무응답을 만족으로 만들지 않는다. */
export function qualityInput(segment: number, label: number): RatingInput {
  if (![segment, label].every(x => Number.isInteger(x) && x >= 1 && x <= 5)) throw new Error("각 품질을 1~5점으로 선택해 주세요.");
  return { rating_schema: "segment_label_v1", scale: 5, segment_score: segment, label_score: label };
}

export const resultRatingKey = (r: Pick<Rec, "id" | "readId">) => r.readId ? `${r.id}:${r.readId}` : r.id;
export const shouldAskResult = (r: Pick<Rec, "id" | "readId" | "origin" | "sample">, asked: readonly string[]) => r.origin === "read" && !!r.readId && !r.sample && !asked.includes(resultRatingKey(r));

// When the 구간·라벨링 품질 평가 sheet may open by itself (S15P31E109-760, 제품 책임자 11-13: it opened the moment the AI split came
// back, before the person had seen a single step). Never on arrival. Once the person moves on to the recipe card, and only when they
// looked at the steps (confirmed, fixed or marked at least one; a 확인하지 않고 계속 / 확인 없이 모두 맞아요 leaves nothing to judge)
// and the result was not rated or skipped yet. The button on the screen always opens it.
export type RatingMoment = "arrive" | "card" | "button";
export function ratingDue(moment: RatingMoment, r: Pick<Rec, "id" | "readId" | "origin" | "sample">, asked: readonly string[], looked: boolean): boolean {
  if (moment === "arrive") return false;
  if (moment === "button") return r.origin === "read" && !r.sample;
  return looked && shouldAskResult(r, asked);
}

/** 로컬 대기열의 계정 경계용 식별자다. 인증/권한 판단은 서버가 서명을 검증한다. 토큰은 보관하지 않는다. */
export function tokenSubject(token: string | null): string | undefined {
  try {
    if (!token) return;
    const encoded = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const value = JSON.parse(atob(encoded.padEnd(Math.ceil(encoded.length / 4) * 4, "=")));
    return typeof value.sub === "string" && /^[0-9a-f-]{36}$/i.test(value.sub) ? value.sub : undefined;
  } catch { return; }
}

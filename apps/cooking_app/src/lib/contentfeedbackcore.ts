// 완성된 결과물 피드백 (S15P31E109-539, 장효준 11-10 지시): on the share screen, under the short / SNS cards / blog post /
// cafe post the app made, "어땠어요?" — 좋아요 / 아쉬워요; when 아쉬워요, what was wrong (several may be chosen), at which steps,
// and an optional line. The answer goes to POST /records/{id}/content-feedback and shows up in the admin dashboard's
// 유저 피드백 screen by content kind and by problem.
// This is about the finished content. Whether the AI split the steps well is the other question (평가 모달, -528).
// No React, no device APIs, so it is unit tested; contentfeedback.ts keeps the queue and makes the calls.
import type { Rec } from "./types";

export type Channel = "video" | "sns" | "blog" | "cafe";
export const CHANNELS: Channel[] = ["video", "sns", "blog", "cafe"];
export const isChannel = (k: string): k is Channel => (CHANNELS as string[]).includes(k);

export const QUESTION: Record<Channel, string> = {
  video: "이 숏폼, 어땠어요?", sns: "이 카드, 어땠어요?", blog: "이 블로그 글, 어땠어요?", cafe: "이 카페 후기, 어땠어요?",
};

// what was wrong, in words a 50~60s cook uses. Codes are the server's reason format (lowercase, digits, _).
// The same code means the same thing on every tab, so the dashboard can add them up across kinds.
const STEP_MISSING: [string, string] = ["step_missing", "빠진 단계가 있어요"];
export const REASONS: Record<Channel, [code: string, label: string][]> = {
  video: [["cut_wrong", "장면이 엉뚱한 데서 잘려요"], STEP_MISSING, ["caption_wrong", "자막이 틀려요"], ["voice_bad", "목소리가 어색해요"], ["length_wrong", "길이가 안 맞아요"], ["look_bad", "모양이 마음에 안 들어요"]],
  sns: [["photo_wrong", "사진이 단계와 안 맞아요"], ["text_wrong", "글 내용이 틀려요"], STEP_MISSING, ["look_bad", "모양이 마음에 안 들어요"]],
  blog: [["text_wrong", "글 내용이 틀려요"], ["tone_off", "말투가 어색해요"], ["photo_wrong", "사진이 단계와 안 맞아요"], STEP_MISSING, ["length_wrong", "길이가 안 맞아요"]],
  cafe: [["text_wrong", "글 내용이 틀려요"], ["tone_off", "말투가 어색해요"], ["photo_wrong", "사진이 단계와 안 맞아요"], STEP_MISSING, ["length_wrong", "길이가 안 맞아요"]],
};

// S15P31E109-886 (진미리: 평가한 글이 계속 보이고, 같은 글을 또 평가할 수 있었다): one answer per piece of content, which is one tab of one record.
// Once answered, the question is not asked again for that record and tab, and its row leaves the screen at once. The list of answered tabs is kept
// apart from the waiting queue (contentfeedback.ts), so sending the queue can never write over it. The server keeps the first answer too.
export const MAX_ANSWERED = 500;
export const answeredKey = (recId: string, channel: Channel) => `${recId}|${channel}`;
export const hasAnswered = (keys: readonly string[], recId: string, channel: string) => keys.includes(`${recId}|${channel}`);
export function addAnswered(keys: readonly string[], recId: string, channel: Channel): string[] {
  const key = answeredKey(recId, channel);
  return (keys.includes(key) ? [...keys] : [...keys, key]).slice(-MAX_ANSWERED);
}
/** the stored list read back: only keys of the form "<record id>|<tab>", in case the stored value is damaged */
export const readAnswered = (v: unknown): string[] =>
  Array.isArray(v) ? v.filter((x): x is string => typeof x === "string" && CHANNELS.some((c) => x.endsWith(`|${c}`))).slice(-MAX_ANSWERED) : [];

/** nothing to ask for the sample video (it never goes to the server) or a record with no steps (no content is made from it) */
export const canAsk = (r: Pick<Rec, "sample" | "steps">, kind: string): kind is Channel => isChannel(kind) && !r.sample && r.steps.length > 0;

export type Made = { tone?: string; theme?: string; voice?: string };
export type Answer = { channel: Channel; like: boolean; reasons: string[]; steps: number[]; comment: string; made: Made };

/** what the person chose, cleaned: known reasons only, steps that exist, once each in order, a short note; 좋아요 carries none of them */
export function clean(a: Answer, stepCount: number): Answer {
  const known = new Set(REASONS[a.channel].map(([c]) => c));
  if (a.like) return { ...a, reasons: [], steps: [], comment: "" };
  return {
    ...a,
    reasons: [...new Set(a.reasons)].filter((x) => known.has(x)),
    steps: [...new Set(a.steps)].filter((i) => Number.isInteger(i) && i >= 0 && i < stepCount).sort((x, y) => x - y),
    comment: a.comment.trim().slice(0, 500),
  };
}

// one answer waiting to be sent. id and at are made once, when the person answers, so every retry is the same answer
// (the server keeps one row and says duplicate)
export type Pending = { id: string; recId: string; at: string; answer: Answer; tries: number };
export type State = { pending: Pending[] };
export const EMPTY: State = { pending: [] };
export const MAX_TRIES = 20, MAX_PENDING = 50, MAX_AGE_DAYS = 14;

export const feedbackId = (at: Date, nonce: string) => `cf-${at.getTime().toString(36)}-${nonce}`.slice(0, 64);

export function queued(s: State, p: Omit<Pending, "tries">): State {
  return { pending: [...s.pending.filter((x) => x.id !== p.id), { ...p, tries: 0 }].slice(-MAX_PENDING) };
}

/** the server's body. withSteps false = the step numbers did not fit the server's steps (edited since): send the rest */
export function body(p: Pending, r: Pick<Rec, "stepRev">, appVersion: string | null, withSteps = true) {
  const a = p.answer;
  const made = Object.fromEntries(Object.entries(a.made).filter(([, v]) => typeof v === "string" && v));
  return {
    client_feedback_id: p.id, channel: a.channel, verdict: a.like ? "good" : "bad", rated_at: p.at,
    ...(a.reasons.length ? { reasons: a.reasons } : {}),
    ...(withSteps && a.steps.length ? { step_indexes: a.steps } : {}),
    ...(withSteps && r.stepRev ? { step_revision: r.stepRev } : {}),
    ...(a.comment ? { comment: a.comment } : {}),
    ...(Object.keys(made).length ? { made_with: made } : {}),
    ...(appVersion ? { app_version: appVersion } : {}),
  };
}

/** what to do with a waiting answer after a refused or failed try (a success is "sent") */
export type Outcome = "sent" | "wait" | "retry" | "nosteps" | "drop";
export function outcomeOf(status: number): Outcome {
  // not logged in / team service off / no network (0), or the server does not know the record or the route yet (404:
  // the record is saved to the server a moment later, or the server is older than this app): try later, not a failed try
  if (status === 404 || status === 0) return "wait";
  if (status === 422) return "nosteps";   // the step numbers or revision do not fit: once more without them
  if (status === 400 || status === 403) return "drop";   // an answer the server will never take
  return "retry";   // 401 (login renewing), 409, 429, 5xx
}

export function afterTry(s: State, id: string, o: Outcome, now: Date): State {
  const old = now.getTime() - MAX_AGE_DAYS * 86400_000;
  const pending = s.pending.flatMap((x) => {
    if (x.id !== id) return [x];
    if (o === "sent" || o === "drop" || o === "nosteps") return [];
    if (new Date(x.at).getTime() < old) return [];   // waited two weeks: let it go
    const tries = o === "retry" ? x.tries + 1 : x.tries;
    return tries >= MAX_TRIES ? [] : [{ ...x, tries }];
  });
  return { pending };
}

// 판독 단계 (S15P31E109-432, from 장효준 S15P31E109-417·402·409). Instead of cutting the video into 3–6 equal parts with
// fixed names ("불 켜고 예열하기", "볶기·섞기" — which rarely match the scene), the steps come from reading the video:
//   1. a model reads one frame every 3 seconds: {t, verb, object, desc}  (402 prompt_v4f_e3)
//   2. a model groups that log into recipe steps: {start, end, step}     (402 prompt_recipe)
// This file is the part that needs no model: tidy those steps, decide whether to trust them, and pick each step's cut.
// The model calls themselves run on the server later (Sonnet/Haiku, decided by the team after the agy check).
import type { Step } from "./types";

export type Reading = { t: number; verb: string; object?: string; desc?: string };
export type RecipeStep = { start: number; end?: number; step: string };
export type ReadResult =
  | { ok: true; steps: Step[] }
  | { ok: false; reason: "single" | "repeat" | "empty" | "unread"; steps: [] };

// 409: a food-handling verb is where the step "shows"; idle/none/other frames show nothing
const FOOD = new Set(["cut", "peel", "tear", "grate", "stir", "mix", "whisk", "knead", "mash", "press_food", "flip", "coat", "season",
  "add", "pour", "wash_food", "soak", "drain", "transfer", "arrange"]);
const QUIET = new Set(["none", "idle", "other"]);
export const EVERY = 3;
// -468: a longer video is read every 6, 9 or 12 s so one reading stays about the same size (up to 160 frames).
// S15P31E109-779: cooking videos of 20 to 60 minutes are filmed too, so the widest gap (12 s) may carry the server's whole 320 frames
// (READ_MAX_FRAMES): 64 minutes. The shorter gaps keep 160, so a video of up to 32 minutes is read, sized and paid for exactly as before.
export const MAX_FRAMES = 320, MAX_EVERY = 12;
const FRAMES_BELOW_MAX_EVERY = 160;
/** the longest video (whole minutes) that is read: 320 frames, one every 12 s */
export const MAX_READ_MINUTES = Math.floor((MAX_FRAMES * MAX_EVERY) / 60);
/** the frame gap for a video of n seconds, or 0 when it is too long to read */
export function readEvery(n: number): number {
  for (let every = EVERY; every <= MAX_EVERY; every += EVERY) {
    if (Math.ceil(n / every) <= (every === MAX_EVERY ? MAX_FRAMES : FRAMES_BELOW_MAX_EVERY)) return every;
  }
  return 0;
}
export const MIN_STEP = 6;     // a step shorter than this (s) is folded into its neighbour (e.g. "heat oil" for 3 s at the start)
export const MAX_STEPS = 10;   // the short and the server renderer take at most 10 steps
export const MIN_UNIQUE = 0.6;
export const MIN_READ = 0.5;   // fewer readings than this share of the frames: the steps were not read from the video (432 d9d173a08b13) // fewer distinct names than this share of the steps = the reading went round in circles

// S15P31E109-467: is this a cooking video at all? A cooking video spends a good part of its frames on kitchen work
// (food verbs plus the stove, lids, tap and washing up); a screen recording, a game or a landscape reads as none/other
// nearly everywhere. Measured on the team's readings of 117 real cooking videos (2026-11-06): median 0.50, 1st
// percentile 0.25, and one video under 0.1 (0.04, no hands in 86% of its frames). Food verbs alone dipped to 0.01
// on kitchens with long washing-up, so they are not enough on their own.
const KITCHEN = new Set([...FOOD, "heat", "lid", "faucet", "wash_tool", "discard", "wipe", "inspect"]);
export const MIN_COOKING = 0.1;
export function cookingShare(readings: Reading[]): number {
  return readings.length ? readings.filter((r) => KITCHEN.has(String(r.verb))).length / readings.length : 0;
}

// S15P31E109-492: a reading model that could not open the frames sometimes still fills every row, with a placeholder
// action ("unknown", "unlabeled", "not visible") and a description saying it saw nothing. -470 (Claude, 11-06) got 18 such
// answers in 69. Counted as a reading, those rows made a real cooking video "not cooking" (no kitchen verbs) or one step.
// They are not readings: drop them before any rule looks at the frames.
const UNSEEN_VERB = /^(unknown|unlabeled|unlabelled|not visible|unseen|n\/a|unavailable)$/i;
const UNSEEN_DESC = /(image|frame|picture)s?\b[^.]{0,40}\b(not|n't|never)\b[^.]{0,20}\b(visible|available|attached|shown|provided|loaded)|cannot (see|view|label|open)|can't (see|view|label|open)|no (image|frame)s? (was |were )?(attached|provided|visible)|볼 수 없|보이지 않|첨부되지 않/i;
export function unseen(r: Reading): boolean {
  return UNSEEN_VERB.test(String(r.verb ?? "").trim()) || UNSEEN_DESC.test(String(r.desc ?? ""));
}
export const seenOnly = (readings: Reading[]) => readings.filter((r) => !unseen(r));

const norm = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N} ]/gu, "").replace(/\s+/g, " ").trim();

// 404 make_ref.clean: trust only each start, cover 0..n with no gaps, in time order
export function cleanSteps(steps: RecipeStep[], n: number): { start: number; end: number; step: string }[] {
  const rows = steps.filter((s) => s && Number.isFinite(Number(s.start))).sort((a, b) => Number(a.start) - Number(b.start));
  const out: { start: number; end: number; step: string }[] = [];
  for (const s of rows) {
    const a = Math.round(Number(s.start));
    if (a < 0 || a >= n || (out.length && a <= out[out.length - 1].start)) continue;
    out.push({ start: a, end: n, step: String(s.step || "").trim() });
  }
  if (out.length && out[0].start !== 0) out.unshift({ start: 0, end: n, step: out[0].step });
  out.forEach((s, i) => (s.end = i + 1 < out.length ? out[i + 1].start : n));
  return out;
}

// fold a step into its neighbour: the earlier one keeps its name unless it is the short one
function fold<T extends { start: number; end: number; step: string }>(a: T[], i: number): T[] {
  const s = a.slice();
  if (i + 1 < s.length && (i === 0 || s[i + 1].end - s[i + 1].start <= s[i - 1].end - s[i - 1].start)) {
    s[i + 1] = { ...s[i + 1], start: s[i].start };
  } else if (i > 0) {
    s[i - 1] = { ...s[i - 1], end: s[i].end };
  } else return s;
  s.splice(i, 1);
  return s;
}

// the most food-handling run inside a step, its middle second (409 pick_read); otherwise 60 % into the step
export function keyOf(s: { start: number; end: number }, lab: Map<number, Reading>, every = EVERY): number {
  const ts = [...lab.keys()].filter((t) => t >= s.start && t < s.end).sort((a, b) => a - b);
  const food = ts.filter((t) => FOOD.has(lab.get(t)!.verb));
  let ok: (t: number) => boolean;
  if (food.length) {
    const count = new Map<string, number>();
    for (const t of food) { const o = norm(lab.get(t)!.object || ""); count.set(o, (count.get(o) || 0) + 1); }
    const obj = [...count.entries()].sort((a, b) => b[1] - a[1])[0][0];
    ok = (t) => FOOD.has(lab.get(t)!.verb) && norm(lab.get(t)!.object || "") === obj;
  } else ok = (t) => !QUIET.has(lab.get(t)!.verb);
  let best: [number, number] | null = null, cur: [number, number] | null = null;
  for (const t of ts) {
    if (!ok(t)) { cur = null; continue; }
    cur = cur && t === cur[1] ? [cur[0], t + every] : [t, t + every];
    if (!best || cur[1] - cur[0] > best[1] - best[0]) best = cur;
  }
  if (!best) return Math.round((s.start + 0.6 * (s.end - s.start)) * 10) / 10;
  const b = Math.min(s.end, best[1]);
  return Math.min(s.end - 1, Math.max(s.start, best[0] + Math.floor((b - best[0]) / 2)));
}

/**
 * Reading + recipe steps → the app's steps, or a reason to keep the old split.
 * Rules from 417's losing cases: only one step (a short of one shot), or steps that repeat ("tear cabbage, plate,
 * tear cabbage, plate…") — both made the short harder to follow than the plain split.
 */
export function stepsFromReading(readings: Reading[], recipe: RecipeStep[], n: number, labels?: string[], every = EVERY): ReadResult {
  readings = seenOnly(readings);   // -492: rows that say the frame was not seen do not count as reading it
  // a reading that came back empty still let the grouping model invent tidy steps from nothing: never trust those
  if (readings.length < MIN_READ * Math.floor(n / every)) return { ok: false, reason: "unread", steps: [] };
  let s = cleanSteps(recipe.map((x, i) => ({ ...x, step: labels?.[i] || x.step })), n);
  if (!s.length) return { ok: false, reason: "empty", steps: [] };
  // same name twice in a row → one step
  for (let i = s.length - 1; i > 0; i--) if (norm(s[i].step) === norm(s[i - 1].step)) { s[i - 1] = { ...s[i - 1], end: s[i].end }; s.splice(i, 1); }
  // very short steps → neighbour
  for (let guard = 0; guard < 50; guard++) {
    const i = s.findIndex((x) => x.end - x.start < MIN_STEP);
    if (i < 0 || s.length < 2) break;
    s = fold(s, i);
  }
  while (s.length > MAX_STEPS) s = fold(s, s.reduce((m, x, i, a) => (x.end - x.start < a[m].end - a[m].start ? i : m), 0));
  if (s.length < 2) return { ok: false, reason: "single", steps: [] };
  const names = s.map((x) => norm(x.step));
  if (new Set(names).size / names.length < MIN_UNIQUE) return { ok: false, reason: "repeat", steps: [] };
  const lab = new Map(readings.filter((r) => Number.isFinite(Number(r.t))).map((r) => [Math.round(Number(r.t)), r]));
  return { ok: true, steps: s.map((x) => ({ label: x.step, start: x.start, end: x.end, key: keyOf(x, lab, every), edited: false, confirmed: false })) };
}

// -467: what one server reading means for the analyze screen (readserve.ts makes the call)
// -554: guest_limit = a guest used today's free reading(s); the screen offers the login that gives more
// S15P31E109-769: ai_blocked = the AI service refused (credit, billing or key: only the team can fix it), ai_busy = too many people (429·529)
export type Unread = "login" | "off" | "limit" | "guest_limit" | "long" | "failed" | "ai_blocked" | "ai_busy";
// -527: sent with the draft so the server knows which post-processing made it; change it when the rules above change
export const POSTPROCESS_VERSION = "readsteps@2026-11-09";
export type ReadOutcome = { kind: "steps"; steps: Step[]; readId?: string; ownerSubject?: string; model?: string | null } | { kind: "not_cooking"; share: number } | { kind: "unread"; why: Unread; perDay?: number; memberPerDay?: number };
export const UNREAD_TEXT: Record<Unread, string> = {
  login: "로그인하면 영상을 읽고 자동으로 나눠 드려요. 이번에는 직접 나눠 주세요.",
  off: "지금은 자동 단계 나누기가 꺼져 있어요. 직접 나눠 주세요.",
  limit: "오늘 자동 단계 나누기를 모두 썼어요. 직접 나눠 주세요.",
  guest_limit: "오늘 비회원 자동 나누기를 모두 썼어요. 로그인하면 더 나눌 수 있어요.",
  long: `${MAX_READ_MINUTES}분이 넘는 영상은 아직 자동으로 나누지 못해요. 직접 나눠 주세요.`,
  failed: "영상을 읽지 못했어요. 직접 나눠 주세요.",
  ai_blocked: "AI 분석이 잠시 막혔어요. 운영팀이 확인하고 있어요. 이번에는 직접 나눠 주세요.",
  ai_busy: "지금 사용자가 많아요. 잠시 뒤 다시 해 주세요.",
};

// S15P31E109-769: the server's provider_error.code (POST /read/steps answers 200 with ok:false) → why the video was not read.
// billing and key trouble are the team's to fix; 429 and 529 pass by themselves. Anything else (a server error, an unknown code)
// keeps the usual "could not read it" words, so an older app and a newer server stay compatible.
export function unreadFromProvider(code: unknown): Unread | null {
  switch (code) {
    case "provider_billing": case "provider_auth": return "ai_blocked";
    case "provider_rate_limited": case "provider_overloaded": return "ai_busy";
    default: return null;
  }
}

// S15P31E109-779: "하루 3번"; the service's daily limit is now 1,000,000 by default (no limit in practice), which reads as "더 많이"
// like a missing number does, not as "하루 1000000번"
export const perDayText = (n?: number) => (n && n > 0 && n < 1000 ? `하루 ${n}번` : "더 많이");

/** what the server reading says about this video, or why it could not read it */
export function judgeReading(readings: Reading[], frames: number, recipe: RecipeStep[] | undefined, seconds: number, ko?: string[], every = EVERY): ReadOutcome {
  // -492: an answer that did not see the frames is "could not read", never "not cooking"
  readings = seenOnly(readings);
  // only a reading that covers most of the video may call it "not cooking"
  if (readings.length >= MIN_READ * frames) {
    const share = cookingShare(readings);
    if (share < MIN_COOKING) return { kind: "not_cooking", share };
  }
  if (!recipe?.length) return { kind: "unread", why: "failed" };
  const out = stepsFromReading(readings, recipe, seconds, ko?.length ? ko : undefined, every);
  return out.ok ? { kind: "steps", steps: out.steps } : { kind: "unread", why: "failed" };
}

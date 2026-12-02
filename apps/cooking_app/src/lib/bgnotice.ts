// 알림창에 보이는 진행 상황 (S15P31E109-795). While the original video goes up and the server splits it, the phone shows one ongoing
// notification like a delivery app: a big expected finish time, the current stage of the four and a bar. This file only decides the words
// and numbers (pure, unit tested); bgSplit.ts feeds it and the native module (modules/split-keepalive) draws it.
//
// The finish time is an estimate and says so: the upload part comes from the speed seen so far, the reading part from READ_S (or the
// server's own eta_s when it sends one). S15P31E109-938 (vc5 QA 11/17): while waiting for the server it said "빠르면 오후 12:15쯤 · 약 1분" from
// 20 s per video minute; the 3 min 25 s video then waited 4 min 24 s behind another person's video and was read in 4 min 20 s. The reading
// time hardly follows the length, and the wait depends on the videos ahead. The app server now counts them (GET /analysis/wait, ServerWait):
// "2/4 서버 대기 · 앞에 1편이 있어요" and a range of times. Without that answer it says it waits, with no optimistic finish time.
import { type AnalysisPhase } from "./durableAnalysis";
import { homeLine, phaseRow, PIPE_STAGES, type SplitJob } from "./splitJob";
import { extraOf } from "./uploadprogress";

export type KeepAliveNotice = {
  title: string;
  body: string;
  /** small line beside the app name (the dish) */
  sub: string;
  /** 0-100, or -1 for no bar */
  progress: number;
  /** S15P31E109-796 (시안 A): the bar in four parts, one per stage of PIPE_STAGES: 100 = done, 0 = not yet, 0-100 = this stage's
   *  percent, -1 = this stage is running with no number (a moving part; never when 동작 줄이기 is on) */
  segments: number[];
  /** a moving bar; never set when the person turned on 동작 줄이기 */
  indeterminate: boolean;
  /** what a tap opens */
  url: string;
  /** epoch ms the running clock counts from; 0 = no clock (also when 동작 줄이기 is on) */
  since: number;
  /** shown if the app is swiped away while this notice is up: what really happens then */
  closeTitle: string;
  closeBody: string;
};
export type FinalNotice = { title: string; body: string; url: string };

export const POLL_MS = 10_000;
/** after the upload the phone follows the server for at most this long, then leaves it to the app and the home card.
 *  S15P31E109-954: 1 h → 3 h. When many videos arrive at once the 27B reader works through a queue, and the person who left the app after the
 *  upload should still get the "끝났어요" notice instead of "오래 걸리고 있어요" an hour in. */
export const FOLLOW_SERVER_MS = 3 * 60 * 60 * 1000;
/** the notification is redrawn at most this often while only the percent moves */
export const REDRAW_MS = 1500;

/** one reading of an original on the server, in seconds, when the server has given no count (AnalysisWaitApi.DEFAULT_READ_S): a fixed part of
 *  about 210 s, 40 s more for a portrait video and about 13 s for the steps after it. It hardly depends on the video's length */
export const READ_S = 263;

/** what the app server counts about the wait (GET /api/app/v1/analysis/wait, AnalysisWaitApi.java) */
export type ServerWait = {
  state: "waiting" | "reading" | "done" | "unknown";
  /** analysis requests not started that came before mine, and readings running now */
  ahead: number; readingNow: number;
  /** seconds from now until mine ends: from the fastest and the slowest of the last readings */
  finishAfterS: [number, number];
};
export function parseWait(x: unknown): ServerWait | null {
  if (!x || typeof x !== "object") return null;
  const o = x as Record<string, unknown>;
  const f = o.finish_after_s;
  const n = (v: unknown) => (typeof v === "number" && Number.isFinite(v) && v >= 0 ? v : null);
  if (!Array.isArray(f) || f.length !== 2 || n(f[0]) === null || n(f[1]) === null || (f[1] as number) < (f[0] as number)) return null;
  const state = o.state === "waiting" || o.state === "reading" || o.state === "done" || o.state === "unknown" ? o.state : null;
  if (!state || n(o.ahead) === null || n(o.reading_now) === null) return null;
  return { state, ahead: o.ahead as number, readingNow: o.reading_now as number, finishAfterS: [f[0] as number, f[1] as number] };
}

/** "오후 12:22~12:27쯤 끝나요 · 약 8~10분": a range from the server's own counts, never only the fastest */
export function rangeTitle(lowMs: number, highMs: number, now: number): string {
  if (highMs - now < 60_000) return "곧 끝나요";
  const a = clockText(lowMs), b = clockText(highMs);
  const lo = Math.max(1, Math.round((lowMs - now) / 60_000)), hi = Math.max(1, Math.round((highMs - now) / 60_000));
  const clock = a === b ? a : a.slice(0, 2) === b.slice(0, 2) ? `${a}~${b.slice(3)}` : `${a}~${b}`;
  const minutes = hi >= 60 ? minutesText((highMs - now) / 1000) : lo === hi ? `약 ${hi}분` : `약 ${lo}~${hi}분`;
  return `${clock}쯤 끝나요 · ${minutes}`;
}

/** the stage line's words while waiting: how many videos are before mine (the one being read counts) */
export function aheadText(w: ServerWait): string {
  const n = w.ahead + w.readingNow;
  return n > 0 ? `앞에 ${n}편이 있어요` : "곧 차례가 와요";
}

const SCHEME = "cooking-record://";
export function analyzeUrl(params: Record<string, string>): string {
  const q = Object.entries(params).filter(([, v]) => v !== undefined && v !== "").map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`).join("&");
  return `${SCHEME}analyze${q ? `?${q}` : ""}`;
}
export const statusUrl = (recordId: string) => `${SCHEME}analysis-status?recordId=${encodeURIComponent(recordId)}`;
/** S15P31E109-954: the "끝났어요" notice opens the step check (검수) straight away; the status screen still checks the result first */
export const stepsUrl = (recordId: string) => `${statusUrl(recordId)}&open=steps`;

/** what sendRecipeAnalysis is doing, read from its line ("원본 확인 중… 42%", "원본 영상 올리는 중… 42%", "분석 요청 중…") */
export function parseDetail(detail: string): { phase: "check" | "upload" | "request" | "other"; percent: number | null } {
  const m = /(\d{1,3})\s*%/.exec(detail);
  const percent = m ? Math.max(0, Math.min(100, Number(m[1]))) : null;
  if (/올리는/.test(detail)) return { phase: "upload", percent };
  if (/확인/.test(detail)) return { phase: "check", percent };
  if (/요청/.test(detail)) return { phase: "request", percent: null };
  return { phase: "other", percent };
}

/** "오후 3:42" in the phone's own time zone */
export function clockText(ms: number): string {
  const d = new Date(ms);
  const h = d.getHours(), m = d.getMinutes();
  return `${h < 12 ? "오전" : "오후"} ${h % 12 === 0 ? 12 : h % 12}:${String(m).padStart(2, "0")}`;
}
export function minutesText(seconds: number): string {
  const min = Math.max(1, Math.round(seconds / 60));
  return min >= 60 ? `약 ${Math.floor(min / 60)}시간${min % 60 ? ` ${min % 60}분` : ""}` : `약 ${min}분`;
}

/** the big line: when it should be done */
export function etaTitle(finishAt: number | null, now: number, early = false): string {
  if (finishAt === null) return "끝나는 시각을 계산하고 있어요";
  const left = (finishAt - now) / 1000;
  if (left < 60) return "곧 끝나요";
  return `${early ? "빠르면 " : ""}${clockText(finishAt)}쯤 끝나요 · ${minutesText(left)}`;
}

/** seconds left at the speed seen since (t0, p0); null until there is enough to measure */
export function remainingByRate(t0: number, p0: number, now: number, percent: number): number | null {
  const dp = percent - p0, dt = now - t0;
  if (dp < 2 || dt < 5000) return null;
  return ((100 - percent) * dt) / dp / 1000;
}

/** the four parts of the bar: the stages before are full, the ones after are empty, this one shows its percent (or moves) */
export function stageSegments(row: number, percent: number | null, reduceMotion: boolean): number[] {
  return PIPE_STAGES.map((_, i) => (i < row ? 100 : i > row ? 0 : percent !== null ? Math.max(0, Math.min(100, Math.round(percent))) : reduceMotion ? 0 : -1));
}

const stageLine = (row: number, extra = "") => `${row + 1}/${PIPE_STAGES.length} ${PIPE_STAGES[row]}${extra ? ` · ${extra}` : ""}`;
/** a bar for the whole run when nothing finer is known and nothing may move */
const stageBar = (row: number) => Math.round((row / PIPE_STAGES.length) * 100);

export type UploadInput = {
  dish: string; lengthS: number; detail: string; params: Record<string, string>; startedAt: number;
  now: number; reduceMotion: boolean;
  /** when the upload phase was first seen, and its percent then */
  uploadT0: number | null; uploadP0: number;
};
export function uploadNotice(i: UploadInput): KeepAliveNotice {
  const dish = i.dish || "오늘의 요리";
  const d = parseDetail(i.detail);
  const analysisS = READ_S;
  let finishAt: number | null = null;
  let extra = "";
  let progress = -1;
  // S15P31E109-869: reading the file for its fingerprint is not the upload. Its percent stays in the words and the bar moves without a number,
  // so the bar no longer fills to 100% here and drops to 0% when the pieces start going up (the bar shows only what is up on the server)
  if (d.phase === "check") { extra = d.percent !== null ? `영상 확인 ${d.percent}%` : "영상 확인 중"; progress = -1; }
  else if (d.phase === "upload") {
    // S15P31E109-882: how much of the file is up ("37% · 38.0 / 102.8MB") when the line says so
    const amount = extraOf(i.detail).amount;
    extra = d.percent !== null ? `${d.percent}%${amount ? ` · ${amount}` : ""}` : "";
    progress = d.percent ?? -1;
    const left = d.percent !== null && i.uploadT0 !== null ? remainingByRate(i.uploadT0, i.uploadP0, i.now, d.percent) : null;
    if (left !== null) finishAt = i.now + (left + analysisS) * 1000;
  } else if (d.phase === "request") { extra = "분석 요청 중"; progress = 100; finishAt = i.now + analysisS * 1000; }
  const indeterminate = progress < 0 && !i.reduceMotion;
  if (progress < 0 && i.reduceMotion) progress = stageBar(0);
  return {
    title: etaTitle(finishAt, i.now), body: stageLine(0, extra), sub: dish, progress, indeterminate,
    segments: stageSegments(0, d.phase === "request" ? 100 : d.phase === "other" || d.phase === "check" ? null : d.percent, i.reduceMotion),
    url: analyzeUrl(i.params), since: i.reduceMotion ? 0 : i.startedAt,
    closeTitle: `${dish} 영상 보내기가 멈췄어요`,
    closeBody: "앱을 닫으면 영상 보내기도 멈춰요. 앱을 열어 이어 보내기를 눌러 주세요",
  };
}

export type ServerInput = {
  dish: string; lengthS: number; recordId: string; phase: AnalysisPhase; percent: number | null; etaS?: number | null;
  now: number; startedAt: number; reduceMotion: boolean;
  /** when the analysing stage was first seen, and its percent then */
  analysingT0: number | null; analysingP0: number;
  /** S15P31E109-938: the app server's count of the wait (null: not asked, or no answer) */
  wait?: ServerWait | null;
};
/** the ongoing notice while the server works; null once the phase is an end (see serverFinal) */
export function serverNotice(i: ServerInput): KeepAliveNotice | null {
  const row = phaseRow(i.phase);
  if (row < 0 || row >= PIPE_STAGES.length) return null;
  const dish = i.dish || "오늘의 요리";
  const analysisS = READ_S;
  const w = i.wait ?? null;
  let finishAt: number | null;
  let title: string | null = null;
  if (row <= 1) {
    // the server's count when there is one; otherwise no finish time at all (it used to be "빠르면 …", which was the fastest case only)
    if (w && w.state === "waiting") { finishAt = i.now + w.finishAfterS[1] * 1000; title = rangeTitle(i.now + w.finishAfterS[0] * 1000, finishAt, i.now); }
    else { finishAt = null; title = "차례를 기다리고 있어요"; }
  }
  else if (row === 2) {
    if (typeof i.etaS === "number" && Number.isFinite(i.etaS) && i.etaS >= 0) finishAt = i.now + i.etaS * 1000;
    else if (w && w.state === "reading") { finishAt = i.now + w.finishAfterS[1] * 1000; title = rangeTitle(i.now + w.finishAfterS[0] * 1000, finishAt, i.now); }
    else {
      const byRate = i.percent !== null && i.analysingT0 !== null ? remainingByRate(i.analysingT0, i.analysingP0, i.now, i.percent) : null;
      finishAt = byRate !== null ? i.now + byRate * 1000 : i.analysingT0 !== null ? Math.max(i.now, i.analysingT0 + analysisS * 1000) : i.now + analysisS * 1000;
    }
  } else finishAt = i.now;
  const extra = row === 2 && i.percent !== null ? `${i.percent}%` : row === 1 ? (w && w.state === "waiting" ? aheadText(w) : `차례가 오면 ${minutesText(analysisS)}쯤 걸려요`) : "";
  let progress = row === 2 && i.percent !== null ? i.percent : -1;
  const indeterminate = progress < 0 && !i.reduceMotion;
  if (progress < 0 && i.reduceMotion) progress = stageBar(row);
  // past the estimate with nothing better from the server: say so instead of "곧" over and over
  const overdue = row === 2 && finishAt !== null && finishAt <= i.now;
  return {
    title: overdue ? "예상보다 조금 더 걸리고 있어요" : title ?? etaTitle(finishAt, i.now), body: stageLine(row, extra), sub: dish, progress, indeterminate,
    segments: stageSegments(row, row === 2 ? i.percent : null, i.reduceMotion),
    url: statusUrl(i.recordId), since: i.reduceMotion ? 0 : i.startedAt,
    closeTitle: `${dish} 진행 알림을 멈췄어요`,
    closeBody: "영상은 이미 서버에 있어서 분석은 계속돼요. 앱을 열면 결과를 확인할 수 있어요",
  };
}

/** the one notice when the server's part ends; null while it still runs */
export function serverFinal(phase: AnalysisPhase, dishName: string, recordId: string): FinalNotice | null {
  const dish = dishName || "오늘의 요리";
  const url = statusUrl(recordId);
  switch (phase) {
    case "ready": return { title: `${dish} 단계 나누기가 끝났어요`, body: "눌러서 나뉜 단계를 확인해 주세요", url: stepsUrl(recordId) };
    case "awaiting_steps": return { title: `${dish} 영상 분석이 끝났어요`, body: "요리 단계 결과는 아직 준비되지 않았어요. 눌러서 확인해 주세요", url };
    case "failed": return { title: `${dish} 단계를 나누지 못했어요`, body: "눌러서 다시 시도할 수 있는지 확인해 주세요", url };
    case "cancelled": return { title: `${dish} 분석이 취소됐어요`, body: "눌러서 상태를 확인해 주세요", url };
    default: return null;
  }
}

/** the phone stopped following the server (too long); the server still has the job */
export function followEndedFinal(dishName: string, recordId: string): FinalNotice {
  return { title: `${dishName || "오늘의 요리"} 분석이 오래 걸리고 있어요`, body: "알림 갱신은 멈췄지만 분석은 서버에서 계속돼요. 눌러서 지금 상태를 확인해 주세요", url: statusUrl(recordId) };
}

/** the upload part ended without reaching the server's analysis ("sent" goes on to the server notices instead) */
export function uploadFinal(j: Pick<SplitJob, "stage" | "end" | "dish" | "mode" | "detail" | "params">): FinalNotice | null {
  if (!j.end || j.end.kind === "sent") return null;
  const line = homeLine(j);
  return { title: line.title, body: line.sub, url: analyzeUrl(j.params) };
}

// Weekly ranking by the dishes saved this week (Monday–Sunday). S15P31E109-922: it was points (요리 점수); the score, missions and badges are gone.
// Ranking other people needs a server. A phone that is connected to the team server shows the server's ranking; one that is not (never
// signed in, service off) gets my real score among clearly labelled example players (isExample), never presented as real users. A
// connected phone whose ranking cannot be had says so (rankingFailure) instead of falling back to the examples (S15P31E109-715).
import { isNoLogin } from "./authcore";
import { weekStart } from "./missions";
import { noAnswer } from "./netfail";
import type { Rec } from "./types";

export type Row = { name: string; score: number; me?: boolean; isExample?: boolean; records?: number; lastOn?: string | null; change?: number | null; reward?: number };

// this week's count: the records saved this week (the sample record is not a dish of mine)
export function weeklyCount(records: Rec[], today = new Date()): number {
  const from = weekStart(today);
  return records.filter((r) => r.date >= from && !r.sample).length;
}

// example players so the screen can be tried before the server exists; 1–8 dishes a week
const EXAMPLES: Row[] = [
  { name: "예시 · 집밥러", score: 8 }, { name: "예시 · 자취요리왕", score: 6 }, { name: "예시 · 주말셰프", score: 5 },
  { name: "예시 · 볶음밥장인", score: 4 }, { name: "예시 · 찌개러버", score: 3 }, { name: "예시 · 요리초보", score: 1 },
].map((r) => ({ ...r, isExample: true }));

// rows sorted by score (ties: me first), with 1-based ranks
export function rankRows(myScore: number, others: Row[] = EXAMPLES): (Row & { rank: number })[] {
  const rows = [...others, { name: "나", score: myScore, me: true }].sort((a, b) => b.score - a.score || (a.me ? -1 : b.me ? 1 : 0));
  return rows.map((r, i) => ({ ...r, rank: i + 1 }));
}

// dishes needed to pass the next player above me (0 when I am first)
export function toNext(rows: (Row & { rank: number })[]): number {
  const i = rows.findIndex((r) => r.me);
  return i <= 0 ? 0 : rows[i - 1].score - rows[i].score + 1;
}

// time until this week's ranking closes (next Monday 00:00 local), as "2일 5시간 남음"
export function timeLeft(now = new Date()): string {
  const end = new Date(now); end.setHours(0, 0, 0, 0); end.setDate(end.getDate() + (8 - (end.getDay() || 7)));
  const h = Math.max(0, Math.floor((end.getTime() - now.getTime()) / 3600000));
  return h >= 24 ? `${Math.floor(h / 24)}일 ${h % 24}시간 남음` : `${h}시간 남음`;
}

// ---------- when the server's ranking cannot be had (S15P31E109-715) ----------
// With no internet the ranking screen used to fall back to the example players and showed "3위 · 560점" among made-up names with one small
// line at the bottom, which read like a real rank (Galaxy S22, 2026-11-12). Now it says what happened and offers a retry; the labelled
// examples stay only for a phone that is not connected to the team server.
export type RankingFailure = { kind: "offline" | "busy" | "login" | "other"; title: string; hint: string };

const OFFLINE: RankingFailure = { kind: "offline", title: "인터넷에 연결되지 않아 순위를 불러오지 못했어요", hint: "연결을 확인한 뒤 다시 시도해 주세요." };

/** one plain line for why the ranking could not be had, and what to do about it */
export function rankingFailure(e: unknown): RankingFailure {
  const x = (e ?? {}) as { status?: unknown };
  const status = typeof x.status === "number" ? x.status : undefined;
  // no answer at all: a lost connection (noAnswer: fetch's TypeError, Expo's FetchError on the phone, the XMLHttpRequest path's status 0,
  // withTimeout), or no login token to ask with (a signed-in phone cannot renew its token offline; the screen checks that a login exists
  // before it gets here)
  if (noAnswer(e) || (status === undefined && isNoLogin(e))) return OFFLINE;
  if (status === 401 || status === 403) return { kind: "login", title: "로그인이 끝나서 순위를 불러오지 못했어요", hint: "설정에서 다시 로그인한 뒤 확인해 주세요." };
  if (status === 429 || (status !== undefined && status >= 500)) return { kind: "busy", title: "서버가 잠시 바빠서 순위를 불러오지 못했어요", hint: "잠시 뒤 다시 시도해 주세요." };
  return { kind: "other", title: "순위를 불러오지 못했어요", hint: "잠시 뒤 다시 시도해 주세요." };
}

export const RANKING_WAIT_MS = 15_000;
/** a request that never answers (Wi-Fi without internet) fails after `ms` like a lost connection (status 0), so the screen says so instead of loading for ever */
export function withTimeout<T>(p: Promise<T>, ms: number): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const t = setTimeout(() => reject(Object.assign(new Error("timeout"), { status: 0 })), ms);
    p.then((v) => { clearTimeout(t); resolve(v); }, (e) => { clearTimeout(t); reject(e); });
  });
}

// What the screen is: still asking, the server's ranking, why it could not be had, or the labelled examples (not connected).
export type RankView = "loading" | "server" | "failed" | "sample";
export const rankView = (s: { ready: boolean; server: boolean; failed: boolean }): RankView => (!s.ready ? "loading" : s.failed ? "failed" : s.server ? "server" : "sample");

// the list to show: example players appear only in the "sample" view, never next to a failure
export function rankedRows(view: RankView, server: (Row & { rank: number })[] | null, myScore: number): (Row & { rank: number })[] {
  return view === "server" && server ? server : view === "sample" ? rankRows(myScore) : [];
}

// ---------- my place on the small lines (S15P31E109-733) ----------
// The 기록장 header ("이번 주 N위") and the recipe card ("주간 랭킹 N위 → …") show only my place, not the list. They ranked my phone's score against
// the example players whenever the server's ranking was not there (offline, an error, still asking) and, on the card, always: a made-up
// rank on a signed-in phone. They now follow the ranking screen: the server's rank when it comes, nothing rank-like when a signed-in
// phone cannot have it, and the example ranking only for a phone that is not connected to the team server (the ranking screen labels it).
export type Place = { rank: number | null; gap: number | null };   // gap: points to the place above me; 0 = I am first; null = not known

/** What a failed ranking call means for a screen: null for a phone that is not signed in (it gets the examples), else the failure to tell. */
export async function failureOrSample(e: unknown, hasLogin: () => Promise<boolean>): Promise<RankingFailure | null> {
  // "no login token to ask with" is what a signed-in phone has while offline and also what a logged-out one has: only the login itself tells them apart
  if (isNoLogin(e)) {
    let signedIn = false;
    try { signedIn = await hasLogin(); } catch { /* cannot tell: treated as not signed in, as the ranking screen always did */ }
    if (!signedIn) return null;
  }
  return rankingFailure(e);
}

/** My place from the server's answer. No rank while I have no points this week; the gap only when the place above me is in the list. */
export function serverPlace(r: { top: { rank: number; score: number }[]; me: { rank: number; score: number } }): Place {
  const me = r.me;
  if (!(me.score > 0)) return { rank: null, gap: null };
  if (me.rank <= 1) return { rank: me.rank, gap: 0 };
  const above = r.top.find((t) => t.rank === me.rank - 1);
  return { rank: me.rank, gap: above ? Math.max(above.score - me.score + 1, 1) : null };
}

/** What one ask for my place came to: the server's place, why there is none (a failure: shown as no rank), or the examples (not signed in). */
export type Asked = { view: "failed" } | { view: "sample" } | { view: "server"; place: Place };

/**
 * One ask for my place, for a screen that has no room for the reason. Never rejects.
 *  - not connected to the team server: the examples ("sample")
 *  - the server's ranking comes: its place ("server"); no answer in `waitMs` counts as a lost connection
 *  - it fails: nothing rank-like ("failed") on a signed-in phone, the examples on one that is not signed in (failureOrSample)
 */
export async function askPlace(d: {
  enabled: () => Promise<boolean>;
  ranking: () => Promise<{ top: { rank: number; score: number }[]; me: { rank: number; score: number } }>;
  hasLogin: () => Promise<boolean>;
  waitMs?: number;
}): Promise<Asked> {
  let connected: boolean;
  try { connected = await d.enabled(); } catch { return { view: "failed" }; }
  if (!connected) return { view: "sample" };
  try { return { view: "server", place: serverPlace(await withTimeout(d.ranking(), d.waitMs ?? RANKING_WAIT_MS)) }; }
  catch (e) { return (await failureOrSample(e, d.hasLogin)) ? { view: "failed" } : { view: "sample" }; }
}

/** My place among the labelled example players, for a phone that is not connected to the team server. */
export function samplePlace(myScore: number): Place {
  if (!(myScore > 0)) return { rank: null, gap: null };
  const rows = rankRows(myScore);
  return { rank: rows.find((r) => r.me)!.rank, gap: toNext(rows) };
}

/** The recipe card's one line about the week's ranking; with no place to show it is only the way into the ranking screen. */
export function cardRankLine(p: Place): string {
  if (!p.rank) return "주간 랭킹 보기 ›";
  return `주간 랭킹 ${p.rank}위${p.gap ? ` → ${p.rank - 1}위까지 ${p.gap}편 남았어요` : p.gap === 0 ? " · 1위예요!" : ""} ›`;
}

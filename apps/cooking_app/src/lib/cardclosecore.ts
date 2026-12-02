// Putting away the finished analysis card on home (S15P31E109-895). A server analysis that is over (the steps are ready, the steps are still
// missing, or it stopped: failed / not a cooking video) stayed on home for 6 hours whatever the person did, even after they had opened its
// result. Now:
//  - opening it (pressing the card, or opening the result from the status screen) or pressing its ✕ puts it away for good;
//  - a finished card nobody opened goes by itself after 24 hours;
//  - a running one (uploading, waiting, analysing, saving) is never put away by any of this.
// What was put away is kept per account as record ids (the pointer's recordId) in the phone's storage. Kept free of React Native so it is unit
// tested (tests/cardclose.test.ts); the storage is passed in, like lib/unsentcore.ts.
import type { AnalysisPhase } from "./durableAnalysis";

export type KV = { getItem(k: string): Promise<string | null>; setItem(k: string, v: string): Promise<void> };
export const CLOSED_KEY = "recipick-closed-analysis-cards-v1";
/** an unopened finished card goes by itself this long after the analysis was asked for (the pointer's createdAt; the server gives no finish time) */
export const FINISHED_SHOW_MS = 24 * 60 * 60 * 1000;
/** how many put-away record ids are kept for one account (the newest); an older one is past FINISHED_SHOW_MS anyway */
export const CLOSED_KEEP = 50;

/** an analysis that is over: its steps are ready, its steps are still missing, or it stopped (failed, or the video was not a cooking video) */
export function isFinishedPhase(phase: AnalysisPhase): boolean {
  return phase === "ready" || phase === "awaiting_steps" || phase === "failed";
}

/** true when the home card of this server analysis is not shown: it was cancelled, or it is over and was put away or is 24 hours old */
export function hideServerCard(o: { phase: AnalysisPhase; createdAt: string; now: number; closed: boolean }): boolean {
  if (o.phase === "cancelled") return true;
  if (!isFinishedPhase(o.phase)) return false;
  return o.closed || o.now - Date.parse(o.createdAt) > FINISHED_SHOW_MS;
}

type Closed = Record<string, string[]>;   // account → record ids, oldest first
async function read(kv: KV): Promise<Closed> {
  try {
    const v: unknown = JSON.parse((await kv.getItem(CLOSED_KEY)) ?? "{}");
    if (!v || typeof v !== "object" || Array.isArray(v)) return {};
    return Object.fromEntries(Object.entries(v).filter(([, ids]) => Array.isArray(ids))
      .map(([owner, ids]) => [owner, (ids as unknown[]).filter((x): x is string => typeof x === "string")]));
  } catch { return {}; }
}
// an account's own list; an account called "constructor" or "__proto__" must not read what every object has
const of = (all: Closed, owner: string): string[] => (Object.prototype.hasOwnProperty.call(all, owner) ? all[owner] : []);

// one change at a time: two puts-away that happen together (the ✕ and the status screen) must both stay
let tail: Promise<unknown> = Promise.resolve();
function change(kv: KV, owner: string, recordId: string, edit: (ids: string[]) => string[] | null): Promise<void> {
  if (!owner || !recordId) return Promise.resolve();
  const run = tail.then(async () => {
    const all = await read(kv);
    const next = edit(of(all, owner));
    if (next) await kv.setItem(CLOSED_KEY, JSON.stringify({ ...all, [owner]: next.slice(-CLOSED_KEEP) }));
  });
  tail = run.catch(() => {});
  return run;
}

/** the person opened this analysis's result or pressed ✕: its card does not come back */
export const closeCard = (kv: KV, owner: string, recordId: string) =>
  change(kv, owner, recordId, (ids) => (ids.includes(recordId) ? null : [...ids, recordId]));

/** the same record is being analysed again (분석 다시 시도), so its next finished card is shown again */
export const reopenCard = (kv: KV, owner: string, recordId: string) =>
  change(kv, owner, recordId, (ids) => (ids.includes(recordId) ? ids.filter((x) => x !== recordId) : null));

/** the record ids this account has put away */
export async function closedFor(kv: KV, owner: string): Promise<string[]> {
  await tail;
  return of(await read(kv), owner);
}

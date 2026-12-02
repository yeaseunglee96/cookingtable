// Records whose upload to the team app service failed wait here and are sent again later
// (app start, after connecting in settings, after the next successful save). Pure logic, unit tested;
// the caller passes in how to send one record and where to keep the list.
import type { Rec } from "./types";

export type Pending = { id: string; tries: number; lastError?: string };
// "gone" (S15P31E109-639): the server holds a deletion mark for the record, so the person deleted it on another phone
export type SendOutcome = "sent" | "conflict" | "retry" | "gone";

export const MAX_TRIES = 10;

export function enqueue(q: Pending[], id: string): Pending[] {
  return q.some((p) => p.id === id) ? q : [...q, { id, tries: 0 }];
}

// What one run did: the records it sent, and the ones it gave up on (the server refused them as a conflict, they were tried
// too often, or they are gone). A record that failed this time and waits for the next run is in neither list.
export type Run = { sent: string[]; dropped: string[] };

// sends every waiting record once, oldest first. "conflict" (another device already sent newer steps), "gone" (deleted on another
// phone) and records that are gone from this phone or tried too often leave the queue; network errors stay for next time.
export async function flush(
  q: Pending[],
  send: (id: string) => Promise<SendOutcome>,
  exists: (id: string) => boolean,
): Promise<{ queue: Pending[]; sent: string[]; dropped: string[] }> {
  const queue: Pending[] = [], sent: string[] = [], dropped: string[] = [];
  for (const p of q) {
    if (!exists(p.id)) { dropped.push(p.id); continue; }
    let outcome: SendOutcome;
    let err = "";
    try { outcome = await send(p.id); } catch (e) { outcome = "retry"; err = (e as Error).message; }
    if (outcome === "sent") sent.push(p.id);
    else if (outcome === "conflict" || outcome === "gone" || p.tries + 1 >= MAX_TRIES) dropped.push(p.id);
    else queue.push({ id: p.id, tries: p.tries + 1, lastError: err || undefined });
  }
  return { queue, sent, dropped };
}

// The live queue after a run (S15P31E109-557). A run sends the list it started with, which takes a while on the network,
// so a record queued in the meantime is not in its answer, and putting the answer in place of the live queue threw that
// record away: it was never sent, yet the person was told it was saved. Here the ones the run began with take its answer
// (sent and given-up ones leave, the ones that failed again carry their new try count) and anything queued after it began
// stays for the next run. A record removed from the live queue meanwhile (all records erased) is not brought back.
export function mergeRun(live: Pending[], started: Pending[], answer: Pending[]): Pending[] {
  const began = new Set(started.map((p) => p.id));
  const left = new Map(answer.map((p) => [p.id, p]));
  const out: Pending[] = [];
  for (const p of live) {
    if (!began.has(p.id)) out.push(p);
    else { const a = left.get(p.id); if (a) out.push(a); }
  }
  return out;
}

// ---------- a record that changed while it was being sent (S15P31E109-639) ----------
// A send puts the record on the server as it was when the send began. A new dish name typed while that send was on its way asked for
// a second send (RenameSheet → syncToService), but enqueue does nothing for a record that is still in the queue, and the run then took
// the record out as sent: the server kept the old name for good, and a consent switched off meanwhile could be put back on by the last
// call of the send. So a run remembers what each record looked like when it sent it, and in the same step that takes the sent
// records out it puts back the ones that are different now.

// the fields one send puts on the server (appsvc.syncRecord): the record, its steps and how they were confirmed, the consent and the upload it came from
export type Syncable = Pick<Rec, "dish" | "date" | "duration" | "mark" | "train" | "steps" | "confirmMode" | "readId" | "upload">;

// them in one string; two records with the same string put the same thing on the server (the server's step revision, notes and
// the recipe info and cover that stay on the phone are not in it)
export function syncStamp(r: Syncable): string {
  return JSON.stringify([r.dish, r.date, r.duration, !!r.mark, !!r.train, r.confirmMode ?? null, r.readId ?? null, r.upload?.request_id ?? null,
    r.steps.map((s) => [s.label, s.start, s.end, !!s.wrong, !!s.edited, !!s.confirmed])]);
}

// The live queue after a run, and the records among those the run sent or gave up on that are different now from when they were sent
// (they are queued again, with a fresh count of tries). `stampAtSend` is the syncStamp of each record taken when its send began;
// `stampNow` the stamp of the phone's record now (undefined when it is not on the phone any more: nothing to send).
export function settleRun(
  live: Pending[], started: Pending[], answer: { queue: Pending[]; sent: string[]; dropped: string[] },
  stampAtSend: Readonly<Record<string, string>>, stampNow: (id: string) => string | undefined,
): { queue: Pending[]; changed: string[] } {
  const changed = [...answer.sent, ...answer.dropped].filter((id) => {
    const then = stampAtSend[id], now = stampNow(id);
    return then !== undefined && now !== undefined && then !== now;
  });
  return { queue: changed.reduce((q, id) => enqueue(q, id), mergeRun(live, started, answer.queue)), changed };
}

// What to tell the person about one record once its turn in the queue is over. "서버에도 저장했어요" only when the record was
// really sent: it used to be said for every record that was no longer waiting, which also covered the ones the run gave up on.
export function syncNote(id: string, run: Run, waiting: boolean): string {
  if (run.sent.includes(id)) return "서버에도 저장했어요";
  if (waiting) return "인터넷이 연결되면 다시 저장할게요";
  return run.dropped.includes(id) ? "서버에는 저장하지 못했어요" : "";
}

// ---------- asking again until the server answers (S15P31E109-715) ----------
// What waits for the server, a deletion made offline that the server has not been told, was asked again only at the next app start (Galaxy S22,
// 2026-11-12: the record stayed on the other phone until the app was closed and opened). keepAsking asks when something may have changed
// (the app came back to the front, a browser went online, a record was just deleted) and, while the answer is "still waiting", again after a
// growing pause: a phone has no "the connection is back" event without a native module. One ask runs at a time (a poke during a run makes
// one more after it, so a deletion made just then is not missed), nothing is scheduled while nothing waits, and stop() cancels the pause.
export const ASK_PAUSES_MS = [15_000, 30_000, 60_000, 120_000];   // after the 1st, 2nd, ... ask that found something still waiting; the last repeats
export const askPause = (waited: number): number => ASK_PAUSES_MS[Math.min(Math.max(waited, 1), ASK_PAUSES_MS.length) - 1];

export type Timers = { set: (f: () => void, ms: number) => unknown; clear: (handle: unknown) => void };
const realTimers: Timers = { set: (f, ms) => setTimeout(f, ms), clear: (h) => clearTimeout(h as ReturnType<typeof setTimeout>) };

/** `ask` answers true when nothing waits any more and false when something still does; one that throws counts as still waiting */
export function keepAsking(ask: () => Promise<boolean>, timers: Timers = realTimers): { poke: () => Promise<void>; stop: () => void } {
  let current: Promise<void> | null = null;
  let again = false, stopped = false, waited = 0;
  let timer: unknown = null;
  const cancel = () => { if (timer !== null) { timers.clear(timer); timer = null; } };
  function poke(): Promise<void> {
    if (stopped) return Promise.resolve();
    if (current) { again = true; return current; }
    cancel();   // a poke now takes the place of the pause that was waiting
    again = false;
    current = (async () => {
      let done = false;
      try { done = await ask(); } catch { /* still waiting */ }
      waited = done ? 0 : waited + 1;
    })().finally(() => {
      current = null;
      if (stopped) return;
      if (again) { again = false; void poke(); return; }   // poked while it ran: ask once more now, whatever the answer was
      if (waited > 0) timer = timers.set(() => { timer = null; void poke(); }, askPause(waited));
    });
    return current;
  }
  return { poke, stop() { stopped = true; cancel(); } };
}

// Did the server answer at all, even with a refusal (a status)? An error without one is a connection that did not work. It tells a phone
// that is connected again from one that is still offline.
export function serverAnswered(e: unknown): boolean {
  const status = ((e ?? {}) as { status?: unknown }).status;
  return typeof status === "number" && status > 0;
}

// ---------- at app start (S15P31E109-972) ----------
// What the phone sends when the app starts. The order matters, so it is kept here, tested, instead of a line of calls in the component:
//  1. the queue's run and 기록 되살리기 start together, as they always did. The restore sorts the phone's records for the account that is logged in (ownercore): a record of another
//     account is put away and never sent, and what is compared below is only what this account's server list has;
//  2. only when both are through, the steps the server still misses are sent (stepcheck.missingSteps: a record the queue gave up on or never had, S22). The server is asked after the
//     queue sent what it had, so a revision the queue just made is not taken for steps fixed on another device;
//  3. then the recipe info (infosync) of the records that are on the server by now.
// Each part is told to run and none stops the next: no network, a busy server or a refusal in one is asked again at the next start. This never rejects.
export type StartIO = { queue: () => Promise<unknown>; restore: () => Promise<unknown>; steps: () => Promise<unknown>; infos: () => Promise<unknown> };
export async function afterStart(io: StartIO): Promise<void> {
  const quiet = async (part: () => Promise<unknown>): Promise<void> => { try { await part(); } catch { /* asked again at the next start */ } };
  await Promise.all([quiet(io.queue), quiet(io.restore)]);
  await quiet(io.steps);
  await quiet(io.infos);
}

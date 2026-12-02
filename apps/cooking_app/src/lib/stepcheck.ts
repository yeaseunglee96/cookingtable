// Are the person's saved steps on the team server? (S15P31E109-972, S22 0.4.11~0.4.12: a step renamed in the review came back with the AI's name after logging out and in.)
// A record's steps reach the server only through the send queue (state.retryOnce → appsvc.syncRecord), and the queue forgets a record it gave up on (the server refused it,
// or it was tried 10 times) and one that was never queued. What the person fixed then stayed on the phone alone, and the server kept the AI's reading (revision 1), which is
// exactly what logging out (which empties the phone) and in again brings back (GET /records answers the LATEST revision, so a save that arrived always comes back).
// Before the phone is emptied, state.settleForLogout asks the server what it has and sends what is missing. This decides, for one record, what that means.
// The same question is asked at every app start (syncqueue.afterStart): a record the queue gave up on, or never had, was only ever looked at again at logging out, and the fixed steps of a
// phone that was closed right after saving (S22: -958) stayed off the server for good while nothing told the person.
// Pure logic, unit tested (tests/stepcheck972.test.ts). The comparison is the one a send makes (syncqueue.syncStamp): label, times, and the wrong / edited / confirmed marks.
import { enqueue, type Pending } from "./syncqueue";
import type { Rec } from "./types";

type ServerStep = { label: string; start_s: number | string; end_s: number | string; wrong?: boolean; edited?: boolean; confirmed?: boolean };
export type ServerSteps = { steps: readonly ServerStep[]; step_revision: number };

const sig = (label: string, start: number, end: number, wrong?: boolean, edited?: boolean, confirmed?: boolean) => JSON.stringify([label, start, end, !!wrong, !!edited, !!confirmed]);
const phoneSteps = (r: Pick<Rec, "steps">): string[] => r.steps.map((s) => sig(s.label, s.start, s.end, s.wrong, s.edited, s.confirmed));
const serverSteps = (s: ServerSteps): string[] => s.steps.map((x) => sig(x.label, Number(x.start_s), Number(x.end_s), x.wrong, x.edited, x.confirmed));
const same = (a: readonly string[], b: readonly string[]) => a.length === b.length && a.every((x, i) => x === b[i]);

/**
 *  same      the server's latest steps are the phone's: nothing to send
 *  send      they differ and sending the phone's steps now cannot put them over anyone else's: the server's latest revision is the one this phone last knew
 *            (`stepRev`), or it is still the AI's reading as the phone first showed it (`firstSteps`, nobody has fixed it since). `base` is the revision to send on top of.
 *  conflict  they differ and the server has newer steps this phone never saw (fixed on another device): sending would replace them, so it is left to the person
 */
export type StepsVerdict = { kind: "same" } | { kind: "send"; base: number } | { kind: "conflict" };

export function stepsOnServer(local: Pick<Rec, "steps" | "stepRev" | "firstSteps">, server: ServerSteps): StepsVerdict {
  const mine = phoneSteps(local);
  const theirs = serverSteps(server);
  if (same(mine, theirs)) return { kind: "same" };
  if (server.step_revision === (local.stepRev ?? 0)) return { kind: "send", base: server.step_revision };
  // the AI's reading carries no marks, so "untouched" is the same labels and times with no mark set on the server either
  const first = (local.firstSteps ?? []).map((s) => sig(s.label, s.start, s.end));
  return first.length > 0 && same(first, theirs) ? { kind: "send", base: server.step_revision } : { kind: "conflict" };
}

/** which of the phone's records need what, given the server's list (records the server does not list, the sample, and ones the server has no steps for are left out) */
export function missingSteps(records: readonly Pick<Rec, "id" | "steps" | "stepRev" | "firstSteps" | "sample">[], serverList: readonly (ServerSteps & { client_id: string })[]): { send: { id: string; base: number }[]; conflict: string[] } {
  const out: { send: { id: string; base: number }[]; conflict: string[] } = { send: [], conflict: [] };
  const byId = new Map(serverList.map((s) => [s.client_id, s]));
  for (const r of records) {
    const s = byId.get(r.id);
    if (r.sample || !s || !s.steps.length || !r.steps.length) continue;
    const v = stepsOnServer(r, s);
    if (v.kind === "send") out.send.push({ id: r.id, base: v.base });
    else if (v.kind === "conflict") out.conflict.push(r.id);
  }
  return out;
}

/**
 * The phone's data with the missing steps queued (state.sendMissingSteps, at app start and before logging out): each record's `stepRev` is the revision to send on top of (what the
 * server has now: a send on a stale one is a 409), and its id is in the send queue once. The queue's own run then sends it like any other record (syncqueue.flush · settleRun).
 * The same object when there is nothing to send.
 */
export function queueMissing<D extends { records: Rec[]; pending: Pending[] }>(d: D, send: readonly { id: string; base: number }[]): D {
  if (!send.length) return d;
  const base = new Map(send.map((m) => [m.id, m.base]));
  return { ...d, records: d.records.map((r) => (base.has(r.id) ? { ...r, stepRev: base.get(r.id) } : r)), pending: send.reduce((q, m) => enqueue(q, m.id), d.pending) };
}

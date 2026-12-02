// The recipe info of a record on the team server (S15P31E109-972). 재료·인분·난이도·한 줄 소개·팁 (types.ts Info) lived only on the phone: the record's own send
// (appsvc.syncRecord) has no field for them, so logging out (which empties the phone, lib/logoutwipe.ts) and in again brought the record back with an empty
// recipe card. They now go to the server on their own call (PUT /records/{id}/info), and GET /records answers them again (`info`), which restore() puts back.
// It is a call of its own, not a field in the record's PUT: the server refuses a body with a field it does not know (fail-on-unknown-properties), so an app that
// sent one to a server that is not updated yet would break every send. An older server answers 404/405 to the new call; that is "not supported" and the phone
// just stops asking for the rest of the run (see infoFailure), and the info stays on the phone like before.
// Same shape as lib/cover.ts: which records still have to go, what a failed call means, and the loop that sends them. Pure logic, unit tested.
import type { Info, Rec } from "./types";

// the limits of the card's boxes (inputlimits.ts: recipe info 300 · 60 · 120) and of the chips; the server holds the same
export const INFO_MAX = { ingr: 300, serv: 20, level: 20, note: 60, tip: 120 } as const;

/** what goes over the wire: the five boxes and whether the person really chose 인분 / 난이도 (a default chip is not a choice, see domain.confirmedInfo) */
export type InfoWire = { ingr: string; serv: string; level: string; note: string; tip: string; serv_confirmed: boolean; level_confirmed: boolean };

const clip = (v: unknown, n: number): string => (typeof v === "string" ? v : "").slice(0, n);

export function infoWire(i: Info | null | undefined): InfoWire {
  return { ingr: clip(i?.ingr, INFO_MAX.ingr), serv: clip(i?.serv, INFO_MAX.serv), level: clip(i?.level, INFO_MAX.level), note: clip(i?.note, INFO_MAX.note), tip: clip(i?.tip, INFO_MAX.tip),
    serv_confirmed: !!i?.servConfirmed, level_confirmed: !!i?.levelConfirmed };
}

/** one string for what would be sent: the same string = the same thing on the server */
export const infoStamp = (i: Info | null | undefined): string => JSON.stringify(infoWire(i));

/** nothing typed or chosen (a box with only spaces counts as empty) */
export function infoIsEmpty(i: Info | null | undefined): boolean {
  const w = infoWire(i);
  return !w.ingr.trim() && !w.serv.trim() && !w.level.trim() && !w.note.trim() && !w.tip.trim();
}

/**
 * Does the server still need this record's info? The record must be on the server (it has a step revision from a send, or was restored from it).
 * A record that never had its info sent needs it only when there is something in it; one that had it sent needs it again when it changed, also when
 * the person emptied it (the server must not bring back what was taken away). What the server refused for good is not asked again for the same text.
 */
export function infoNeeded(r: Pick<Rec, "info" | "infoSent" | "infoBad" | "stepRev" | "sample">): boolean {
  if (r.sample || !(r.stepRev && r.stepRev > 0)) return false;
  const now = infoStamp(r.info);
  if (now === r.infoBad) return false;
  if (r.infoSent === undefined) return !infoIsEmpty(r.info);
  return now !== r.infoSent;
}

// What a failed call means:
//  gone        410: the record was deleted on another phone (the record's own send tells the phone, which removes it)
//  unsupported 404/405: a server without this call yet: not asked again for the rest of the run
//  refused     400/413/422, and 404 {"error": "record_not_found"}: the server will never take this text, or has no such record of this account (services/app-service RecordInfoApi):
//              not sent again until the text changes or the record is sent again (afterRecordSent)
//  stop        anything else (no network, not logged in, a busy or broken server): nothing more is tried now, the next run tries again
export type InfoFailure = "gone" | "unsupported" | "refused" | "stop";
export function infoFailure(e: unknown): InfoFailure {
  const { status, code } = (e ?? {}) as { status?: unknown; code?: unknown };
  if (status === 410) return "gone";
  // A server that has the call answers a record it does not have for this account with its own code; a server without the call answers a bare 404 (Spring's {"error": "Not Found"}, or nginx's page).
  // Told apart, one record the server does not know (another account's that is still on the phone, or one the server lost) does not end the run for every other record's info.
  if (status === 404 && code === "record_not_found") return "refused";
  if (status === 404 || status === 405) return "unsupported";
  if (status === 400 || status === 413 || status === 422) return "refused";
  return "stop";
}

export type InfoRun = {
  sent: Record<string, string>;      // record id -> the stamp that was sent
  refused: Record<string, string>;   // record id -> the stamp the server refused for good
  gone: string[];                    // records the server says were deleted
  unsupported: boolean;              // the server has no such call (yet)
  stopped: boolean;                  // the run ended early: the server could not be reached
};

/** Sends the infos that are needed, one record at a time. One failure that says the server is down or does not know the call ends the run. */
export async function runInfos(todo: readonly Rec[], send: (r: Rec, wire: InfoWire) => Promise<void>): Promise<InfoRun> {
  const run: InfoRun = { sent: {}, refused: {}, gone: [], unsupported: false, stopped: false };
  for (const r of todo) {
    if (!infoNeeded(r)) continue;
    const stamp = infoStamp(r.info);   // what this call carries, read before it starts: a change made meanwhile is another stamp and goes next time
    try {
      await send(r, infoWire(r.info));
      run.sent[r.id] = stamp;
    } catch (e) {
      const f = infoFailure(e);
      if (f === "gone") run.gone.push(r.id);
      else if (f === "refused") run.refused[r.id] = stamp;
      else if (f === "unsupported") { run.unsupported = true; break; }
      else { run.stopped = true; break; }
    }
  }
  return run;
}

/** the record with what a run found out written on it (only fields about the info change) */
export function afterInfoRun<T extends Pick<Rec, "id" | "infoSent" | "infoBad">>(r: T, run: InfoRun): T {
  const sent = run.sent[r.id], bad = run.refused[r.id];
  return sent !== undefined || bad !== undefined ? { ...r, ...(sent !== undefined ? { infoSent: sent } : {}), ...(bad !== undefined ? { infoBad: bad } : {}) } : r;
}

/**
 * The record after its own send went through (PUT /records + its steps): the server has the record now, so an info it refused before (maybe for want of the record, 404 record_not_found)
 * may be tried again. Same as the cover (cover.ts: coverBad cleared the same way). The same text refused for another reason is refused again, once per send, and marked again.
 */
export const afterRecordSent = <T extends Pick<Rec, "infoBad">>(r: T): T => (r.infoBad === undefined ? r : { ...r, infoBad: undefined });

/** the info a server record came with (GET /records `info`), as the phone keeps it; `infoSent` says the server has exactly this, so it is not sent back. Nothing for no or an empty info. */
export function restoredInfo(raw: unknown): Pick<Rec, "info" | "infoSent"> {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return {};
  const o = raw as Record<string, unknown>;
  const info: Info = { ingr: clip(o.ingr, INFO_MAX.ingr), serv: clip(o.serv, INFO_MAX.serv), level: clip(o.level, INFO_MAX.level), note: clip(o.note, INFO_MAX.note), tip: clip(o.tip, INFO_MAX.tip),
    ...(o.serv_confirmed === true ? { servConfirmed: true } : {}), ...(o.level_confirmed === true ? { levelConfirmed: true } : {}) };
  return infoIsEmpty(info) ? {} : { info, infoSent: infoStamp(info) };
}

/**
 * How many records still wait for the server: the ones in the send queue, the ones whose info has not gone yet, and `stuck` (records whose fixed steps the server does not have and
 * cannot be sent, stepcheck.missingSteps). Logging out empties the phone, so the question says this number.
 */
export function unsentCount(records: readonly Pick<Rec, "id" | "info" | "infoSent" | "infoBad" | "stepRev" | "sample">[], pending: readonly { id: string }[], stuck: readonly string[] = []): number {
  const ids = new Set([...pending.map((p) => p.id), ...stuck]);
  for (const r of records) if (infoNeeded(r)) ids.add(r.id);
  return ids.size;
}

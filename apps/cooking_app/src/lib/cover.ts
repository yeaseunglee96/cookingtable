// The record's cover picture on the team server (S15P31E109-692). After a record has been sent, one small JPEG of its cover is sent too
// (PUT /records/{id}/cover), so that a phone that restores the record (new install, another phone) gets a picture and not an empty
// square. Pure logic: which covers still have to go, what the server's answer means, and the loop that sends them. The file work (making the
// JPEG) and the network call are passed in; unit tested.
import { coverThumb } from "./domain";
import type { Rec } from "./types";

// the picture one cover is made from, and the limits the server holds it to (RecordCoverApi: a JPEG of at most 300 KB). A 480 px wide
// picture at 0.7 is usually 30-80 KB; the lower qualities are for a picture with a lot of detail.
export const COVER = { width: 480, qualities: [0.7, 0.5, 0.35], maxBytes: 300 * 1024 } as const;

/** a JPEG (first bytes FF D8 FF) the server will take: not empty, not over its limit */
export const coverFits = (b: Uint8Array): boolean => b.length >= 4 && b.length <= COVER.maxBytes && b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff;

/**
 * Does the server still need this record's cover? The record must be on the server (it has a step revision from a send, or was
 * restored from it), and what the cover is now must differ from the picture last sent or refused. So a cover is sent once, again when
 * the person changes it, and not at all for a record that has none.
 */
export function coverNeeded(r: Pick<Rec, "steps" | "cover" | "coverPhoto" | "coverSent" | "coverBad" | "stepRev" | "sample">): boolean {
  if (r.sample || !(r.stepRev && r.stepRev > 0)) return false;
  const c = coverThumb(r);
  return !!c && c !== r.coverSent && c !== r.coverBad;
}

/** should a phone ask the server for this record's cover? Only when the server has one and the phone has no picture to show. */
export const wantsServerCover = (serverHas: boolean | undefined, local: string | undefined, alive: (uri: string) => boolean): boolean =>
  !!serverHas && !(local && alive(local));

// What a failed send means for the cover:
//  gone    410: the record was deleted on another phone (the record's own send tells the phone, which removes it)
//  refused the server will never take this picture or this record's cover (400 bad id, 404 no such record, 409 over the person's limit, 413 too big,
//          415/422 not a JPEG): not tried again for the same picture
//  stop    anything else (no network, not logged in, a busy or broken server): nothing more is tried now, the next run tries again
export type Failure = "gone" | "refused" | "stop";
export function coverFailure(e: unknown): Failure {
  const status = ((e ?? {}) as { status?: unknown }).status;
  if (status === 410) return "gone";
  if (status === 400 || status === 404 || status === 409 || status === 413 || status === 415 || status === 422) return "refused";
  return "stop";
}

export type CoverRun = {
  sent: Record<string, string>;      // record id -> the picture that was sent
  refused: Record<string, string>;   // record id -> the picture the server refused for good
  gone: string[];                    // records the server says were deleted
  skipped: string[];                 // pictures that could not be made into a JPEG on this phone (tried again next time)
  stopped: boolean;                  // the run ended early: the server could not be reached
};

/**
 * Sends the covers that are needed, one record at a time. `send` makes the JPEG and sends it; it answers "skip" when no JPEG could be
 * made from the file (then the next record goes on) and throws what the server answered. One failure that says the network or the
 * server is down ends the run, so an offline phone makes one failed request, not one per record.
 */
export async function runCovers(todo: readonly Rec[], send: (r: Rec, picture: string) => Promise<"sent" | "skip">): Promise<CoverRun> {
  const run: CoverRun = { sent: {}, refused: {}, gone: [], skipped: [], stopped: false };
  for (const r of todo) {
    const picture = coverThumb(r);
    if (!picture || !coverNeeded(r)) continue;
    try {
      if ((await send(r, picture)) === "sent") run.sent[r.id] = picture; else run.skipped.push(r.id);
    } catch (e) {
      const f = coverFailure(e);
      if (f === "gone") { run.gone.push(r.id); run.refused[r.id] = picture; }   // not asked again; restore() removes the record when it hears of the deletion
      else if (f === "refused") run.refused[r.id] = picture;
      else { run.stopped = true; break; }
    }
  }
  return run;
}

/** the record with what a run found out written on it (only fields about the cover change) */
export function afterRun<T extends Pick<Rec, "id" | "coverSent" | "coverBad">>(r: T, run: CoverRun): T {
  const sent = run.sent[r.id], bad = run.refused[r.id];
  return sent || bad ? { ...r, ...(sent ? { coverSent: sent } : {}), ...(bad ? { coverBad: bad } : {}) } : r;
}

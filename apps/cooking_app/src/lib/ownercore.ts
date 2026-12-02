// Whose records are on this phone (S15P31E109-757 · QA C-10, -765 · C-13). Kept free of React Native so the test can run it.
// The phone keeps its records when the person logs out ("이 휴대폰의 기록은 그대로 남아요"), but nothing said which account made them.
// After another account logged in, the last account's records showed in its 기록장, and renaming one (RenameSheet → syncToService →
// PUT /records) made it the new account's record on the server, with the points (seen on two emulators and on a phone).
// Now, when an account is connected, the server's list of that account's records decides: a record on that list, or marked as
// that account's, is its own; one that never left the phone (made without a login) is taken on as before; one that was sent
// before but is not on that list is another account's. Those are kept on the phone apart (not shown, never sent) and come back
// when their account logs in again. This needs no account id on the older records, so phones from before this change sort too.

/** what the sorting needs to know about a record */
export type OwnedRec = { id: string; ownerOf?: string; stepRev?: number; restored?: boolean; guest?: boolean };
/** a waiting send of a record (syncqueue's Pending) */
export type WaitingSend = { id: string };
/** records of other accounts kept on this phone, by account ("" = an account the phone never knew the id of: records from before this change) */
export type Others<R, P> = Record<string, { records: R[]; pending: P[] }>;

export type Sorted<R, P> = {
  records: R[];        // shown: this account's, and the ones made without a login
  pending: P[];        // waiting sends of the shown records
  others: Others<R, P>;
  hidden: number;      // records this sorting put away
  back: number;        // records that came back to their account
  switched: boolean;   // records of another account were on show: the account on this phone changed (points follow the server, -765)
  changed: boolean;    // anything to save: records put away or back, or records newly marked as this account's
};

// a record of no account (made without a login, or kept after its account was deleted) never counts as sent
const sentBefore = (r: OwnedRec) => !r.guest && (!!r.ownerOf || (r.stepRev ?? 0) > 0 || !!r.restored);

/** sorts the phone's records for the account `me` (the server user id from /me), given the ids of that account's records on the server */
export function sortByAccount<R extends OwnedRec, P extends WaitingSend>(records: R[], pending: P[], others: Others<R, P> | undefined,
                                                                         me: string, serverIds: ReadonlySet<string>): Sorted<R, P> {
  const mine = (r: R) => r.ownerOf === me || serverIds.has(r.id) || !sentBefore(r);
  const kept: Others<R, P> = {};
  for (const [owner, box] of Object.entries(others ?? {})) kept[owner] = { records: [...box.records], pending: [...box.pending] };
  const shown: R[] = [];
  let hidden = 0, marked = 0;
  for (const r of records) {
    if (mine(r)) {
      if (r.ownerOf === me && !r.guest) shown.push(r);
      else { shown.push({ ...r, ownerOf: me, guest: undefined }); marked++; }
      continue;
    }
    const owner = r.ownerOf ?? "";
    (kept[owner] ??= { records: [], pending: [] }).records.push(r);
    hidden++;
  }
  // a waiting send goes with its record
  const hiddenIds = new Set(Object.values(kept).flatMap((b) => b.records.map((r) => r.id)));
  const waiting: P[] = [];
  for (const p of pending) {
    if (!hiddenIds.has(p.id)) { waiting.push(p); continue; }
    const owner = Object.entries(kept).find(([, b]) => b.records.some((r) => r.id === p.id))![0];
    kept[owner].pending.push(p);
  }
  // records kept for this account come back (an account whose id was not known gets back the ones on its server list)
  let back = 0;
  for (const [owner, box] of Object.entries(kept)) {
    const mineBack = box.records.filter((r) => owner === me || r.ownerOf === me || serverIds.has(r.id));
    if (!mineBack.length) continue;
    const ids = new Set(mineBack.map((r) => r.id));
    for (const r of mineBack) if (!shown.some((s) => s.id === r.id)) { shown.push({ ...r, ownerOf: me }); back++; }
    for (const p of box.pending) if (ids.has(p.id) && !waiting.some((w) => w.id === p.id)) waiting.push(p);
    box.records = box.records.filter((r) => !ids.has(r.id));
    box.pending = box.pending.filter((p) => !ids.has(p.id));
    if (!box.records.length) delete kept[owner];
  }
  return { records: shown, pending: waiting, others: kept, hidden, back, switched: hidden > 0, changed: hidden + back + marked > 0 };
}

/** the account was deleted (settings > 계정 삭제): the records stay on this phone, as the sheet says, but belong to no account now.
 *  The next login takes them on like records made without a login; they are new to that account's server, so no step revision is kept. */
export function detach<R extends OwnedRec>(records: readonly R[]): R[] {
  return records.map((r) => ({ ...r, ownerOf: undefined, stepRev: undefined, guest: true }));
}

/** whether a send may go now: the phone has sorted its records for the account the server says is logged in */
export const readyToSend = (sortedFor: string | undefined, me: string | undefined) => !me || sortedFor === me;

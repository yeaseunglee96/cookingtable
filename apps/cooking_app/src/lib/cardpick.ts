// Which record the card screen shows (S15P31E109-763, QA C-12). Pure and unit tested: no React, no device APIs.
// /card?id=… for a record this phone does not have used to fall back to the draft being made (`byId(id) || draft`), so a shared
// link or an old address showed someone's unsaved draft (on a phone used by several people, another person's) instead of
// "기록을 찾을 수 없어요". The draft is the card only when the address names no record, or names the draft itself.
// Saving is not affected: the record is on the phone (saveRecord resolved) before the address gets its ?id.

type HasId = { id: string };

/** the record (or draft) the card at /card?id=… starts from; undefined = nothing to show ("not found" with an id, home without) */
export function cardBase<R extends HasId>(id: string | undefined, records: readonly R[], draft: R | null | undefined, lastSaved: string | null): R | undefined {
  const byId = (k?: string | null) => (k ? records.find((r) => r.id === k) : undefined);
  const draftHere = draft && (!id || draft.id === id) ? draft : undefined;
  return byId(id) || draftHere || (!id ? byId(lastSaved) : undefined);
}

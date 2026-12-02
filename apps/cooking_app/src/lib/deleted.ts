// Records the person deleted (S15P31E109-557, 639). A record deleted on one phone must not come back on that phone, nor on any other
// phone of the same account. Pure, so it is unit tested.
//
// On this phone (557): the ids are kept with the rest of the phone's data and skipped at 기록 되살리기 (state.tsx restore, run at
// app start and after logging in).
// On the other phones (639): the team server keeps a deletion mark for a record deleted one by one (DELETE /records/{id}). It leaves
// the record out of GET /records, lists the ids as "deleted", and refuses to save such a record again (410 record_deleted). This phone
// tells the server (`deleting`, until the server has it), and a phone that still has the record removes its own copy when it hears.
// "이 기기의 기록 모두 지우기" is for this device only: its ids are skipped here (`deleted`) but are not told to the server.

// the ids with `more` added, each once
export function markDeleted(deleted: readonly string[] | undefined, more: readonly string[]): string[] {
  return [...new Set([...(deleted ?? []), ...more])];
}

// the server's records without the ones deleted here
export function withoutDeleted<T extends { client_id: string }>(server: readonly T[], deleted: readonly string[] | undefined): T[] {
  if (!deleted?.length) return [...server];
  const gone = new Set(deleted);
  return server.filter((r) => !gone.has(r.client_id));
}

// the parts of the phone's data a deletion touches (store.ts Data has them all)
export type Gone = { records: { id: string }[]; pending: { id: string }[]; deleted: string[]; deleting: string[] };

// What deleting one record does to the phone's data: the record and its place in the queue of records waiting to be sent go (a deleted
// record is never sent again), the id is kept so 기록 되살리기 skips it, and it is to be told to the server (`deleting`)
export function afterDelete<D extends Gone>(d: D, id: string): D {
  return { ...d, records: d.records.filter((r) => r.id !== id), pending: d.pending.filter((p) => p.id !== id),
    deleted: markDeleted(d.deleted, [id]), deleting: markDeleted(d.deleting, [id]) };
}

// What a pull (GET /records) says about deletions; `serverGone` is its "deleted" list (an older server has none: nothing changes):
//  - a record this phone still has that was deleted on another phone leaves, with its place in the queue; `removed` names them so
//    the caller can delete their videos too
//  - an id this phone was still telling the server is done once the server lists it
export function reconcileDeletes<D extends Gone>(d: D, serverGone: readonly string[] | undefined): { data: D; removed: string[] } {
  if (!serverGone?.length) return { data: d, removed: [] };
  const gone = new Set(serverGone);
  const removed = d.records.filter((r) => gone.has(r.id)).map((r) => r.id);
  const deleting = d.deleting.filter((id) => !gone.has(id));
  if (!removed.length && deleting.length === d.deleting.length) return { data: d, removed: [] };
  return {
    data: { ...d, records: d.records.filter((r) => !gone.has(r.id)), pending: d.pending.filter((p) => !gone.has(p.id)), deleted: markDeleted(d.deleted, removed), deleting },
    removed,
  };
}

// The server's answer to saving a record the person deleted on another phone: 410 with {"error": "record_deleted"}.
// (An account that was deleted answers 410 too, with another code.)
export function isRecordDeleted(e: unknown): boolean {
  const x = (e ?? {}) as { status?: unknown; code?: unknown };
  return x.status === 410 && x.code === "record_deleted";
}

// Is there nothing more to tell the server about a deletion once this call failed? Only for a refusal that can never succeed: 400 (an
// id the server does not store) and 410 (the account is gone). Anything else (offline, not signed in, a busy server, an older server
// without the call) is tried again at the next start, so a deletion made offline still reaches the other phones.
export function deleteSettled(e: unknown): boolean {
  const status = ((e ?? {}) as { status?: unknown }).status;
  return status === 400 || status === 410;
}

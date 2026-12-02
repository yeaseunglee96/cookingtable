export type ParticipationDocument = { campaign_id: string; version: string; sha256: string; items: string[]; capacity: number; reserved_count: number; remaining_count: number; closed: boolean };
export type ParticipationPledge = { id: string; document_version: string; document_sha256: string; checked: boolean[]; received_at: string };
export function validDocument(d: ParticipationDocument): boolean {
  return !!d && typeof d.campaign_id === "string" && !!d.campaign_id && typeof d.version === "string" && !!d.version && /^[a-f0-9]{64}$/.test(d.sha256) && Array.isArray(d.items) && d.items.length > 0 && d.items.every(x => typeof x === "string" && !!x.trim()) && Number.isInteger(d.capacity) && Number.isInteger(d.remaining_count) && typeof d.closed === "boolean";
}
export function pledged(d: ParticipationDocument, rows: ParticipationPledge[]): boolean {
  return Array.isArray(rows) && rows.some(p => p && Array.isArray(p.checked) && p.document_version === d.version && p.document_sha256 === d.sha256 && p.checked.length === d.items.length && p.checked.every(x => x === true));
}

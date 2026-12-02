// 판독 1회 ID로 초안·단계·평가를 잇기 (S15P31E109-527, 장효준 11-09 요청; server S15P31E109-526 !419).
// The server gives every reading a read_id. The app keeps it on the record, registers the steps first shown on screen
// (the draft, after readsteps.ts) once, and sends the read_id with the saved steps and with a rating, so a rating can be
// traced back to the reading that made it. Records without a reading (split by hand, the sample) send no read_id.
// No React, no device APIs, so it is unit tested; appsvc.ts makes the calls.
import type { Rec, Step } from "./types";

type Wire = { label: string; start_s: number; end_s: number };
const wire = (s: Pick<Step, "label" | "start" | "end">[]): Wire[] => s.map((x) => ({ label: x.label.slice(0, 60), start_s: x.start, end_s: x.end }));

// the steps as first shown, kept on the record so a rating can send them when there is no read_id
export function firstSteps(steps: Step[]): Rec["firstSteps"] {
  return steps.map((s) => ({ label: s.label, start: s.start, end: s.end }));
}

// where the steps came from, for POST /records/{id}/steps. With a read_id the server fills the analyzer from its own
// reading record; without one it is manual / sample (records from before -511 stay app-placeholder)
export function stepSourceOf(r: Pick<Rec, "readId" | "origin">, dropRead = false) {
  if (r.readId && !dropRead) return { analyzer: "read", read_id: r.readId, request_id: null, artifact_id: null };
  const analyzer = r.origin === "sample" ? "sample" : r.origin ? "manual" : "app-placeholder";
  return { analyzer, request_id: null, artifact_id: null };
}

// POST /reads/{read_id}/draft: the steps first shown, once; sending it again is safe (same → 200, different → 409)
export function draftBody(r: Pick<Rec, "id" | "firstSteps" | "postVer" | "made">) {
  return { steps: wire(r.firstSteps ?? []), postprocess_version: r.postVer ?? "unknown", record_id: r.id, ...(r.made ? { shown_at: r.made } : {}) };
}

export type ProblemStep = { index: number; start_s: number; end_s: number };
export type RatingInput = { score?: number; scale: 2 | 3 | 5; segment_score?: number; label_score?: number; rating_schema?: "segment_label_v1"; reasons?: string[]; comment?: string; problem_steps?: ProblemStep[] };
// one answer from the person = one stamp; keep it and pass it again on every retry so the server keeps one row (진미리 !421)
export type RatingStamp = { at: Date; nonce: string };
export const ratingStamp = (at = new Date()): RatingStamp => ({ at, nonce: Math.random().toString(36).slice(2, 10) });
export type RatingBody = {
  client_rating_id: string; score?: number; scale: 2 | 3 | 5; segment_score?: number; label_score?: number; rating_schema?: "segment_label_v1"; reasons: string[]; comment?: string; rated_at: string;
  rated_revision?: number; app_version?: string; read_id?: string; draft_steps?: Wire[]; analyzer?: string; problem_steps?: ProblemStep[];
};

// POST /records/{id}/ratings. read_id when the steps came from a reading (the server fills the draft and conditions);
// otherwise the draft as first shown. A new client_rating_id each time the person rates (resending the same body is once)
export function ratingBody(r: Pick<Rec, "id" | "readId" | "firstSteps" | "steps" | "stepRev" | "origin">, input: RatingInput, appVersion: string | null,
                           now = new Date(), nonce = Math.random().toString(36).slice(2, 10)): RatingBody {
  const id = `rate-${r.id}-${now.getTime().toString(36)}-${nonce}`.replace(/[^A-Za-z0-9_.:-]/g, "").slice(0, 64);
  const base = {
    client_rating_id: id, ...(input.score === undefined ? {} : { score: Math.round(input.score) }), scale: input.scale,
    ...(input.rating_schema ? { rating_schema: input.rating_schema, segment_score: input.segment_score, label_score: input.label_score } : {}),
    reasons: (input.reasons ?? []).filter((x) => /^[a-z0-9_]{1,40}$/.test(x)).slice(0, 10),
    ...(input.comment ? { comment: input.comment.slice(0, 1000) } : {}),
    ...(input.problem_steps?.length ? { problem_steps: input.problem_steps } : {}),
    rated_at: now.toISOString(),
    ...(r.stepRev ? { rated_revision: r.stepRev } : {}),
    ...(appVersion ? { app_version: appVersion } : {}),
  };
  if (r.readId) return { ...base, read_id: r.readId };
  return { ...base, draft_steps: wire(r.firstSteps?.length ? r.firstSteps : r.steps), analyzer: stepSourceOf(r).analyzer };
}

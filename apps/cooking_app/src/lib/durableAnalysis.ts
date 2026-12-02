// The server owns analysis work. This file keeps only the address needed to find it again.
// A phone timer can refresh the display while the app is open, but never decides that work finished.
import { failureText, type FailContext } from "./analysisfail";
export type AnalysisPhase = "uploading" | "queued" | "analysing" | "publishing" | "failed" | "cancelled" | "awaiting_steps" | "ready";
export type AnalysisPointer = {
  owner: string; recordId: string; uploadId: string; inputRef?: string; requestId?: string;
  durationSeconds: number; createdAt: string; dish?: string; recordedOn?: string; mime?: string; bytes?: number;
};
export type RequestStatus = {
  request_id: string; state: "queued" | "running" | "publishing" | "succeeded" | "failed" | "cancelled";
  revision: number; progress?: { stage_code?: string; completed_units?: number; total_units?: number; unit?: string; as_of?: string; eta_s?: number | null } | null;
  allowed_actions?: string[]; error?: { code?: string; retryable?: boolean } | null;
  result?: { analysis?: unknown } | null;
};
export type AnalysisView = { phase: AnalysisPhase; percent: number | null; retryable: boolean; stage: string; notCooking?: boolean };

// A request-service media-analysis-only result is not a cooking-step draft. The read_id and
// provenance must be established by the agreed pipeline before the result screen may open.
export function hasStepDraft(result: unknown, requestId?: string): boolean {
  if (!result || typeof result !== "object") return false;
  const r = result as Record<string, unknown>;
  return typeof r.read_id === "string" && /^[0-9a-f]{8}-[0-9a-f-]{27,}$/i.test(r.read_id)
    && (!requestId || r.source_request_id === requestId)
    && r.schema_version === "robotable.recipe-steps.v1" && r.kind === "recipe-steps-v1"
    && Array.isArray(r.steps) && r.steps.length > 0 && typeof r.analyzer === "string" && r.analyzer.length > 0;
}

export function stepDraft(result: unknown, pointer: AnalysisPointer, requestId: string): { readId: string; analyzer: string; steps: { label: string; start: number; end: number; wrong: false }[] } | null {
  if (!hasStepDraft(result, requestId)) return null;
  const r = result as Record<string, unknown>;
  if (r.input_ref !== `media:${pointer.uploadId}` || r.source_sha256 === undefined || typeof r.source_sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(r.source_sha256)) return null;
  const steps = (r.steps as unknown[]).map(x => {
    if (!x || typeof x !== "object") return null;
    const s = x as Record<string, unknown>;
    if (typeof s.label !== "string" || !s.label.trim() || typeof s.start_s !== "number" || typeof s.end_s !== "number" || !Number.isFinite(s.start_s) || !Number.isFinite(s.end_s) || s.start_s < 0 || s.end_s <= s.start_s || s.end_s > pointer.durationSeconds + 1) return null;
    return { label: s.label, start: s.start_s, end: s.end_s, wrong: false as const };
  });
  if (steps.some(x => x === null)) return null;
  return { readId: r.read_id as string, analyzer: r.analyzer as string, steps: steps as { label: string; start: number; end: number; wrong: false }[] };
}

/** `ctx` (S15P31E109-906) is what the phone knows about the video, so a failed analysis can say why (analysisfail.ts); a caller without it gets the plain reason */
export function viewStatus(status: RequestStatus | null, uploaded: boolean, ctx?: FailContext): AnalysisView {
  if (!status) return { phase: uploaded ? "queued" : "uploading", percent: null, retryable: false, stage: uploaded ? "분석 요청 확인 중" : "영상 올리는 중" };
  const p = status.progress;
  const percent = p && Number.isFinite(Number(p.completed_units)) && Number.isFinite(Number(p.total_units)) && (p.total_units ?? 0) > 0
    ? Math.max(0, Math.min(99, Math.floor((100 * (p.completed_units ?? 0)) / (p.total_units ?? 1)))) : null;
  switch (status.state) {
    case "queued": return { phase: "queued", percent: null, retryable: false, stage: "분석 대기 중" };
    case "running": return { phase: "analysing", percent, retryable: false,
      stage: p?.stage_code === "probe" ? "영상 정보 확인 중" : p?.stage_code === "decode" ? "영상 장면 분석 중"
        : p?.stage_code === "publish" ? "분석 결과 저장 중" : "영상 분석 중" };
    case "publishing": return { phase: "publishing", percent: null, retryable: false, stage: "결과 저장 중" };
    case "succeeded": return hasStepDraft(status.result?.analysis,status.request_id)
      ? { phase: "ready", percent: 100, retryable: false, stage: "단계 결과 확인 가능" }
      : { phase: "awaiting_steps", percent: null, retryable: false, stage: "영상 분석 결과를 확인했어요. 요리 단계 결과는 아직 준비되지 않았어요" };
    // S15P31E109-880: the server read the video and it is not a cooking video (not a failure to try again)
    case "failed": {
      if (status.error?.code === "recipe_not_cooking") return { phase: "failed", percent: null, retryable: false, notCooking: true,
        stage: "요리 영상이 아니에요. 요리하는 모습이 담긴 영상을 골라 주세요" };
      // S15P31E109-906: it used to be "분석에 실패했어요" and nothing else; now the reason (too long, unreadable, or "the server did not say") and what to do next
      const retryable = status.allowed_actions?.includes("retry") === true && status.error?.retryable === true;
      const why = failureText({ code: status.error?.code, retryable }, ctx);
      return { phase: "failed", percent: null, retryable, stage: `${why.title}. ${why.body}` };
    }
    case "cancelled": return { phase: "cancelled", percent: null, retryable: false, stage: "분석이 취소됐어요" };
  }
}

export type TimeEstimate = { analysisSeconds: number; lowSeconds: number; highSeconds: number; basis: "user_assumption" | "measured" };
// Upload speed and queue length are unknown until observed. The range is deliberately for the
// processing stage alone, so it cannot be mistaken for a promise of the total wait.
export function estimatedAnalysis(durationSeconds: number, measuredSecondsPerMinute?: { low: number; high: number }): TimeEstimate {
  const minutes = Math.max(0, durationSeconds) / 60;
  const valid = measuredSecondsPerMinute && measuredSecondsPerMinute.low > 0 && measuredSecondsPerMinute.high >= measuredSecondsPerMinute.low;
  const low = valid ? measuredSecondsPerMinute.low : 20;
  const high = valid ? measuredSecondsPerMinute.high : 20;
  return { analysisSeconds: Math.ceil(minutes * 20), lowSeconds: Math.ceil(minutes * low), highSeconds: Math.ceil(minutes * high), basis: valid ? "measured" : "user_assumption" };
}

export interface PointerStore { getItem(key: string): Promise<string | null>; setItem(key: string, value: string): Promise<unknown>; }
const STORAGE_KEY = "cooking-analysis-pointers-v1";
let tail: Promise<unknown> = Promise.resolve();
async function all(store: PointerStore): Promise<AnalysisPointer[]> {
  try { const data = JSON.parse((await store.getItem(STORAGE_KEY)) || "[]"); return Array.isArray(data) ? data.filter(validPointer) : []; }
  catch { return []; }
}
function validPointer(x: unknown): x is AnalysisPointer {
  if (!x || typeof x !== "object") return false;
  const p = x as Partial<AnalysisPointer>;
  return typeof p.owner === "string" && !!p.owner && typeof p.recordId === "string" && !!p.recordId
    && typeof p.uploadId === "string" && !!p.uploadId && typeof p.durationSeconds === "number"
    && typeof p.createdAt === "string";
}
export async function pointersFor(store: PointerStore, owner: string): Promise<AnalysisPointer[]> {
  await tail;
  return (await all(store)).filter(p => p.owner === owner);
}
export function savePointer(store: PointerStore, pointer: AnalysisPointer): Promise<void> {
  if (!validPointer(pointer)) return Promise.reject(new Error("분석 작업 주소가 올바르지 않아요"));
  const write = tail.then(async () => {
    const list = await all(store);
    const i = list.findIndex(p => p.owner === pointer.owner && p.recordId === pointer.recordId);
    if (i >= 0) {
      if (list[i].uploadId !== pointer.uploadId) throw new Error("다른 영상의 분석 작업이 이미 있어요");
      if (list[i].requestId && pointer.requestId && list[i].requestId !== pointer.requestId)
        throw new Error("분석 요청 주소가 달라졌어요");
      list[i] = { ...list[i], ...pointer, inputRef: pointer.inputRef ?? list[i].inputRef, requestId: pointer.requestId ?? list[i].requestId };
    } else list.push(pointer);
    await store.setItem(STORAGE_KEY, JSON.stringify(list));
  });
  tail = write.catch(() => {});
  return write;
}

export interface RequestApi {
  create(inputRef: string, idempotencyKey: string, recordClientId: string): Promise<RequestStatus>;
  status(requestId: string): Promise<RequestStatus>;
}
export function analysisKey(pointer: AnalysisPointer): string { return `cooking-analysis:${pointer.recordId}:${pointer.uploadId}`; }
// The pointer is saved before POST. If its response is lost, replaying the same key returns the
// existing server request; it cannot create another paid job for the same owner/input.
export async function reconcilePointer(store: PointerStore, api: RequestApi, pointer: AnalysisPointer, currentOwner: string): Promise<RequestStatus | null> {
  if (pointer.owner !== currentOwner) return null;
  if (pointer.requestId) return api.status(pointer.requestId);
  if (!pointer.inputRef || pointer.inputRef !== `media:${pointer.uploadId}`) return null;
  await savePointer(store, pointer);
  const status = await api.create(pointer.inputRef, analysisKey(pointer), pointer.recordId);
  if (!status || typeof status.request_id !== "string" || !status.request_id) throw new Error("분석 요청 번호를 확인하지 못했어요");
  await savePointer(store, { ...pointer, requestId: status.request_id });
  return status;
}

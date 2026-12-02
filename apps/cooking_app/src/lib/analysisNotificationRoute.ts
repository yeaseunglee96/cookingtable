import { hasStepDraft, type AnalysisPointer, type RequestStatus } from "./durableAnalysis";

// Push payloads carry only a request ID. A tap is a hint to fetch the server again,
// never a result or an authorization to show a previous account's work.
export function requestFromNotice(data: unknown, owner: string, pointers: readonly AnalysisPointer[]): string | null {
  if (!data || typeof data !== "object") return null;
  const value = (data as Record<string, unknown>).request_id;
  if (typeof value !== "string" || !/^[0-9a-f]{8}-[0-9a-f-]{27,}$/i.test(value)) return null;
  return pointers.some(p => p.owner === owner && p.requestId === value) ? value : null;
}

/** S15P31E109-954: a "끝났어요" notice (kind "ready", or an older server's notice without a kind) opens the step check; "failed" opens the status */
export function noticeOpensSteps(data: unknown): boolean {
  if (!data || typeof data !== "object") return true;
  return (data as Record<string, unknown>).kind !== "failed";
}

/** S15P31E109-954: the status screen opens the step check by itself only when it was asked to (a notice tap or its link) and the analysis is
 *  ready with its video on this phone, once per screen. Opening a screen nobody asked for is what QA 11/16 (-891) reported, so nothing else does.
 *  S15P31E109-964: `saved` = is this record in 내 요리 already? true = yes, null = the records are still being read, false = no. Only false opens the step
 *  check: a saved record has no step check to open (reviewsave.statusReady sends its button to the saved card), and a new draft made from the AI's first
 *  steps would show it as unchecked ("0/6 확인"). */
export function shouldAutoOpenSteps(o: { open?: string | string[]; phase: string; hasVideo: boolean | null; busy: boolean; already: boolean; saved: boolean | null }): boolean {
  const open = Array.isArray(o.open) ? o.open[0] : o.open;
  return open === "steps" && o.phase === "ready" && o.hasVideo === true && !o.busy && !o.already && o.saved === false;
}

export function canOpenNotificationResult(status: RequestStatus): boolean {
  return status.state === "succeeded" && hasStepDraft(status.result?.analysis,status.request_id);
}

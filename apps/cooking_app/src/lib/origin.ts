// Where a record's steps came from, and the draft kept on the phone while it is being fixed (S15P31E109-511,
// 장효준 11-06 시연 부탁 1·3번). No React, no device APIs, so it is unit tested.
import type { Rec, StepOrigin } from "./types";

// read: the server read the video (-457) · manual: one step over the whole video, the person splits it (by choice or
// because reading failed, -467) · sample: the bundled sample video's steps, made in advance
export function originOf(o: { sample: boolean; read: boolean }): StepOrigin {
  return o.sample ? "sample" : o.read ? "read" : "manual";
}

// one short line under the result title; an unknown origin (records from before -511) shows nothing
export function originLine(r: Pick<Rec, "origin" | "steps">): string {
  const fixed = r.steps.filter((s) => s.edited).length;
  const tail = fixed ? ` · ${fixed}단계 고침` : "";
  if (r.origin === "read") return `AI가 영상을 읽고 나눈 단계예요${tail}`;
  if (r.origin === "sample") return `미리 분석해 둔 예시 단계예요${tail}`;
  if (r.origin === "manual") return `직접 나누는 단계예요. 단계를 눌러 나눠 주세요${tail}`;
  return "";
}

// the draft kept on the phone: the record being fixed and its video
export type KeptDraft = { rec: Rec; uri: string; at: string; deferred?: boolean };

// a kept draft is worth reopening only when it still has steps and its video is still on the phone
export function reopenable(k: KeptDraft | null | undefined, videoExists: (uri: string) => boolean): k is KeptDraft {
  return !!k && !!k.rec && Array.isArray(k.rec.steps) && k.rec.steps.length > 0 && !k.rec.sample && !!k.uri && videoExists(k.uri);
}

export function autoReopen(k: KeptDraft): boolean { return !k.deferred; }

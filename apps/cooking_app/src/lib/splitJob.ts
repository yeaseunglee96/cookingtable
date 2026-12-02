// 단계 나누기를 화면 밖에서도 이어 가기 (S15P31E109-792). The upload of the original (and a split by hand or the sample) used to live inside the
// analyze screen: leaving the screen dropped it, so a person sending a long video was stuck on that screen. The run now lives here, outside any screen, so the person can
// go home (or anywhere in the app) and come back. One split at a time. Kept free of React Native so the test can run it.
//
// What still stops it: the app being closed (swiped away) or killed by the phone. The phone may also pause a backgrounded app; the run then
// goes on when the app is opened again. The screens say so instead of promising more.
import type { FailView } from "./uploadfail";

export type SplitStage = 0 | 1 | 2 | 3;
/** S15P31E109-783: the phone sends the whole original; the AWS server takes photos from it and the Runpod 27B model reads them.
 *  The same four stages are shown on the waiting screen (stage 1 happens there) and on the status screen (stages 2-4 happen on the server). */
export const PIPE_STAGES = ["원본 영상 올리기", "서버 대기", "AI가 단계 나누기", "결과 저장"] as const;
export const PIPE_NOTES = [
  "영상을 서버로 보내고 있어요. 다 올라갈 때까지는 앱을 열어 두세요",
  "서버가 분석 차례를 기다리고 있어요",
  "AI가 1초마다 장면을 읽고 요리 단계를 나누고 있어요",
  "나눈 단계와 결과를 저장하고 있어요",
] as const;
/** the row of PIPE_STAGES for a server analysis phase; 4 = all done, -1 = stopped */
export function phaseRow(phase: "uploading" | "queued" | "analysing" | "publishing" | "failed" | "cancelled" | "awaiting_steps" | "ready"): number {
  switch (phase) {
    case "uploading": return 0;
    case "queued": return 1;
    case "analysing": return 2;
    case "publishing": return 3;
    case "ready": case "awaiting_steps": return 4;
    default: return -1;
  }
}

export type SplitEnd<D, U> =
  | { kind: "done"; draft: D }
  /** the original reached the server and the analysis was asked for; from here the status screen and the home card follow it */
  | { kind: "sent"; recordId: string }
  /** S15P31E109-882: `reason` = why it stopped, in words for the person (network lost, server refused, too large, login); absent for an unknown failure */
  | { kind: "failed"; at: SplitStage; reason?: FailView }
  | { kind: "unread"; why: U; perDay?: number; memberPerDay?: number }
  | { kind: "not_cooking" }
  | { kind: "bad"; title: string; why: string };

export type SplitJob<D = unknown, U = string> = {
  id: string;
  /** the video this run reads; a later pick of another video does not change it */
  uri: string;
  dish: string;
  lengthS: number;
  mode: "auto" | "manual" | "sample";
  stage: SplitStage;
  detail: string;
  startedAt: number;
  /** null while it runs */
  end: SplitEnd<D, U> | null;
  /** the person pressed 멈추기; whatever comes back afterwards is dropped */
  cancelled: boolean;
  /** the parameters the analyze screen was opened with, so it can be opened again for this run */
  params: Record<string, string>;
};

type Listener = () => void;

// One native upload/session at a time. A sample may still be watched without
// taking ownership of the draft or this job. Server-side analysis is independent.
export const INPUT_BUSY = "앞선 영상을 올리는 중이에요. 다 올라간 뒤 새 영상을 골라 주세요. 서버 분석 중에는 새 영상을 시작할 수 있어요.";
export const blocksNewVideo = (job: Pick<SplitJob, "end" | "cancelled"> | null) => !!job && !job.end && !job.cancelled;

export function createSplitJobs<D = unknown, U = string>() {
  let job: SplitJob<D, U> | null = null;
  const listeners = new Set<Listener>();
  const emit = () => listeners.forEach((l) => l());
  // S15P31E109-882: the automatic run that failed, by the video it read. Running that video again under the same record id continues the upload where it stopped
  // (sendRecipeAnalysis keeps the upload session per record id); a new id used to start the whole upload over and left the old session on the server.
  let failed: { uri: string; id: string } | null = null;
  const patch = (id: string, p: Partial<SplitJob<D, U>>) => {
    if (!job || job.id !== id || job.cancelled) return false;
    job = { ...job, ...p };
    emit();
    return true;
  };
  return {
    get: () => job,
    subscribe(l: Listener) { listeners.add(l); return () => { listeners.delete(l); }; },
    /** false when another split is still running */
    start(j: Omit<SplitJob<D, U>, "stage" | "detail" | "end" | "cancelled">): boolean {
      if (job && !job.end && !job.cancelled) return false;
      job = { ...j, stage: 0, detail: "", end: null, cancelled: false };
      emit();
      return true;
    },
    running: () => !!job && !job.end && !job.cancelled,
    /** true while this run is still wanted (not stopped, not replaced) */
    wanted: (id: string) => !!job && job.id === id && !job.cancelled,
    step: (id: string, stage: SplitStage, detail = "") => patch(id, { stage, detail }),
    detail: (id: string, detail: string) => patch(id, { detail }),
    finish: (id: string, end: SplitEnd<D, U>) => {
      const ok = patch(id, { end });
      if (ok && job) failed = end.kind === "failed" && job.mode === "auto" ? { uri: job.uri, id } : null;
      return ok;
    },
    /** the record id of this video's failed automatic run, to send it again under the same id; null when there is none */
    retryId: (uri: string) => (failed && failed.uri === uri ? failed.id : null),
    cancel(id?: string) {
      if (!job || (id && job.id !== id)) return;
      job = { ...job, cancelled: true };
      emit();
      job = null;
      emit();
    },
    /** the person opened the finished result (or the failure screen took over); the job is done with */
    clear(id?: string) {
      if (!job || (id && job.id !== id)) return;
      job = null;
      emit();
    },
  };
}

/** the one line on the home card */
export function homeLine(j: Pick<SplitJob, "stage" | "end" | "dish" | "mode" | "detail">): { title: string; sub: string } {
  const dish = j.dish || "오늘의 요리";
  if (!j.end) return j.mode === "auto"
    ? { title: `${dish} 영상을 올리고 있어요`, sub: j.detail || `1/${PIPE_STAGES.length} ${PIPE_STAGES[0]}` }
    : { title: `${dish} 단계를 준비하고 있어요`, sub: "곧 끝나요" };
  switch (j.end.kind) {
    case "done": return { title: `${dish} 단계 나누기가 끝났어요`, sub: "눌러서 나뉜 단계를 확인해 주세요" };
    case "sent": return { title: `${dish} 영상을 다 보냈어요`, sub: "서버가 단계를 나누고 있어요" };
    case "failed": return { title: `${dish} 영상을 보내지 못했어요`, sub: j.end.reason ? `${j.end.reason.title} · 눌러서 다시 시도해 주세요` : "눌러서 다시 시도하거나 그만둘 수 있어요" };
    // S15P31E109-895: a video that does not open (or is too short) says so on the card too; the person who went home while it was being checked used to be told
    // only that there was a reason, not what it was
    case "bad": return { title: `${dish} 영상을 확인해 주세요`, sub: `${j.end.title} · 눌러서 다른 영상 고르기` };
    default: return { title: `${dish} 영상을 확인해 주세요`, sub: "단계를 자동으로 나누지 못한 이유를 알려 드려요" };
  }
}

/** a minute-and-second line for the time since the split started */
export function elapsedText(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  return s < 60 ? `${s}초 지났어요` : `${Math.floor(s / 60)}분 ${String(s % 60).padStart(2, "0")}초 지났어요`;
}

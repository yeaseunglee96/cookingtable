// "새 영상을 시작할까요?" and what each answer does (S15P31E109-760). Pure logic, no React and no device APIs, so it is unit tested
// (tests/draftkeep.test.ts); lib/state.tsx (confirmReplaceDraft) asks the question and acts on these answers.
//
// Why: choosing 기존 단계 유지 only returned false, and every caller just stopped: the person stayed on the home screen or in front of the
// camera with the sheet gone and no sign that the steps had been kept ("기존 단계 유지가 안 되는 것 같다", 제품 책임자 11-13). Keeping the
// steps now takes them to those steps' review screen, where they can go on. Tapping outside the sheet, the back key or dragging it down
// changes nothing and does not move the person: nothing was chosen.
import { reopenable, type KeptDraft } from "./origin";
import { sameSteps } from "./stepHistory";
import type { Step } from "./types";

export type ReplaceAnswer = "confirm" | "cancel" | "dismiss";
export type DraftState = {
  draft: { sample?: boolean } | null;   // the steps being checked (null: none, or one that could not be reopened)
  unavailable: boolean;                 // a kept draft exists but its video cannot be opened any more
  hasVideo: boolean;                    // the draft's video is here, so its review screen can be opened
  saved?: boolean;                      // the draft's record is in the record book already and nothing in the draft is missing from it (alreadySaved)
};

// a new video would replace something worth keeping: steps being checked (the sample's are made in advance), or a kept draft.
// S15P31E109-883 (QA 11/16: "작성 중인 단계가 있어요" came up again and again): not when the draft is a copy of a record that is saved already. The
// question says "지금 작성 중인 단계는 이 기기에서 지워져요", which is not true then, and a person who had saved their recipe was asked about it each time they
// started a video (a finished analysis stays on the home card for hours, and opening it again made a new draft of the saved record).
export const needsReplaceAsk = (d: DraftState) => (!!d.draft && !d.draft.sample && !d.saved) || d.unavailable;

// Is this draft's record in the record book already, with nothing in the draft that the saved record does not have? Yes when a record with the
// same id has the same steps (name, start, end and the marks confirmed / fixed / wrong), or when the draft was never touched (no step carries a
// mark): then it is the reading as it came, and whatever the person did to the record is in the saved one. A draft with a fix, a confirmation or a
// wrong mark that the saved record does not have is unsaved work.
export function alreadySaved(draft: { id: string; steps: readonly Step[] } | null, records: readonly { id: string; steps: readonly Step[] }[]): boolean {
  if (!draft) return false;
  const saved = records.find((r) => r.id === draft.id);
  if (!saved) return false;
  return sameSteps(saved.steps, draft.steps) || !draft.steps.some((x) => x.confirmed || x.edited || x.wrong);
}

// go = replace it with the new video · open-review = keep the steps and open their review screen · cannot-open = the steps are kept but
// there is no screen to open (the video is gone), say so · stay = nothing was chosen, nothing happens
export type ReplaceStep = "go" | "open-review" | "cannot-open" | "stay";
export function afterReplaceAnswer(answer: ReplaceAnswer, d: DraftState): ReplaceStep {
  if (answer === "confirm") return "go";
  if (answer === "dismiss") return "stay";
  return !!d.draft && !d.draft.sample && d.hasVideo ? "open-review" : "cannot-open";
}

// 따라 찍기 (cook screen): the person pressed 완성 while their own cooking is being recorded, and steps are already being checked.
// confirm = 새 영상으로 시작: the recording replaces the steps · cancel = 단계 지키기: the recording is thrown away and the steps' review
// opens (there is only one draft, so the recording has nowhere to go) · dismiss = nothing chosen, the recording goes on.
export type FollowStep = "replace" | "discard-open" | "discard" | "keep-recording";
export function afterFollowAnswer(answer: ReplaceAnswer, d: DraftState): FollowStep {
  const step = afterReplaceAnswer(answer, d);
  return step === "go" ? "replace" : step === "stay" ? "keep-recording" : step === "open-review" ? "discard-open" : "discard";
}

// ---------------------------------------------------------------------------------------------------------------------------------
// S15P31E109-969 (Galaxy S22, 0.4.11): deleting a record left its draft behind. A draft has the id of the record it is about (opening a saved record's analysis
// again made a draft with that record's id), the draft's video is that record's video, and deleting the record deletes the video. The draft that stayed could
// never be reopened: home said "이전 영상을 열 수 없어 작성 중인 단계를 이어 볼 수 없어요…" for ever and every next video asked "새 영상을 시작할까요?" about
// steps nobody could open. state.tsx asks these two functions what to forget (deleteRecord, resetAll) and what to do with a kept draft at start.
// ---------------------------------------------------------------------------------------------------------------------------------

/** what deleting records takes with it: the draft on screen, the draft kept on the phone, and the mark "a kept draft cannot be reopened" */
export type DraftsGone = { screen: boolean; kept: boolean; unavailable: boolean };

/**
 * `ids` are the records being deleted. `draftId` is the id of the draft on screen, `keptId` the id of the draft kept on the phone (none: undefined / null),
 * `unavailable` is the mark for a kept draft whose video cannot be opened: it describes the kept draft, so it goes with it. A draft of another record is
 * none of this business and stays.
 */
export function draftsAfterDelete(ids: readonly string[], s: { draftId?: string | null; keptId?: string | null; unavailable: boolean }): DraftsGone {
  const gone = (id: string | null | undefined) => typeof id === "string" && ids.includes(id);
  const screen = gone(s.draftId);
  const kept = gone(s.keptId);
  return { screen, kept: kept || screen, unavailable: s.unavailable && kept };
}

/**
 * What to do with the draft kept on the phone when the app starts.
 *  none = nothing is kept · reopen = it comes back, as before · unavailable = its video cannot be opened: it is kept and told ("이전 영상을 열 수 없어요"), as before
 *  drop = it cannot be reopened AND its record is one the person deleted on this phone (`deleted`): the leftover of a deletion that did not take the draft along
 *  (before S15P31E109-969). It is forgotten, so the phone that already has one stops telling about it and stops asking "새 영상을 시작할까요?".
 */
export type StartDraft = "none" | "reopen" | "unavailable" | "drop";
export function startDraft(k: KeptDraft | null, videoExists: (uri: string) => boolean, deleted: readonly string[] | undefined): StartDraft {
  if (!k) return "none";
  const id = k.rec?.id;   // read before the check below: a stored draft may be malformed (no rec), and the check narrows k away in its false branch
  if (reopenable(k, videoExists)) return "reopen";
  return typeof id === "string" && !!deleted?.includes(id) ? "drop" : "unavailable";
}

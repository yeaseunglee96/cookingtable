// What the Android back key (and a header back arrow) does on the screens with something to protect (S15P31E109-760). Pure logic, no
// React and no device APIs, so it is unit tested (tests/backplan.test.ts); the screens call these from their back handlers.
//
// The audit of the main flows (home → pick video → name → analysis → result review → card → share; record card → share; settings):
//  - result, fix view open: back left the whole screen. It closes the fix view first (the changes are already kept), then leaves.
//  - analysis running: back left the screen while the split went on, and when it finished it replaced whatever screen the person was on
//    with the result. -760 made back ask and drop the result; -792 sends the person home with the split going on, and the finished result
//    waits for them on the home card instead of replacing any screen.
//  - camera recording (촬영) and 따라 찍기: back popped the screen under a running recording. Back now asks first.
//  - the card of a record that was just saved: back went to the result screen of the finished draft, which bounced to home and left two
//    home screens in the stack (two backs to get out). Back now goes home in one step.
//  - 기록장 → 설정: back went to 홈 (the first tab) instead of 기록장; the tabs keep a history now.

export type BackAction = "leave" | "close-edit" | "close-look" | "go-home-keep-running" | "ask-discard-recording" | "ask-end-recording" | "ask-discard-follow";

// S15P31E109-773 (QA 점검 770): during 한 단계씩 확인하기 (or with one step picked to look at) back left the whole screen for home. It now
// lets go of that step first, so the overview ("단계가 맞게 나뉘었나요?") is back; the next press leaves. The fix view still closes before that.
export const backOnResult = (s: { editing: boolean; looking?: boolean }): BackAction => (s.editing ? "close-edit" : s.looking ? "close-look" : "leave");
// S15P31E109-772 (QA C-15): right after 촬영 끝내기 the 요리 이름 screen holds a video that exists nowhere else (it is not in the gallery and no
// draft is kept before there are steps), and back left it without a word. A recording that was not split yet now asks first; a video picked
// from the gallery (still in the gallery) and the sample leave as before.
// S15P31E109-792 (사용자 지적): asking "멈출까요?" kept the person on the waiting screen. The split now runs outside the screen, so back goes home
// and the split goes on; the home card shows it, and 멈추기 on the waiting screen is the way to stop it.
export const backOnAnalyze = (s: { running: boolean; freshRecording?: boolean }): BackAction =>
  s.running ? "go-home-keep-running" : s.freshRecording ? "ask-discard-recording" : "leave";
export const backOnCapture = (s: { recording: boolean }): BackAction => (s.recording ? "ask-end-recording" : "leave");
export const backOnFollow = (s: { recording: boolean }): BackAction => (s.recording ? "ask-discard-follow" : "leave");

// the card screen's back arrow: a card just saved from a draft goes home (its review screen behind it is finished); a card opened from a
// list goes back to it; a card with nothing behind it (a link, a refresh) goes to 기록장
export type CardBack = "home" | "back" | "records";
export function cardBack(s: { justSaved: boolean; canGoBack: boolean }): CardBack {
  return s.justSaved ? "home" : s.canGoBack ? "back" : "records";
}

// the analysis finished: the result is used only when the screen that asked for it is still there and the person did not stop it
export const applyAnalysis = (s: { gone: boolean; cancelled: boolean }) => !s.gone && !s.cancelled;

// ---------------------------------------------------------------------------------------------------------------------------------
// S15P31E109-888 (QA 11/16: "갑자기 다른 화면으로 이동"): the moves the app makes on its own, with nobody pressing anything. Each one is decided
// here (no React, so it is unit tested) and the screen navigates only when the answer is yes. The rule for all of them: once, and only
// while what the person is looking at is the screen the move was meant for.
//  1. 알림에서 분석 상태 열기 (root layout): one tap can reach the app twice (the listener, and the "last response" asked at start); one screen.
//  2. 환영 화면 (home): asked once per run, opened only while home is in front. The answer comes late (it is read from storage) and used to
//     replace whatever the person had opened meanwhile.
//  3. 단계 나누기가 끝났을 때 (analyze): taken over once per run, by the analyze screen that is in front. A second analyze screen further down
//     the stack (a login brings one back) or one under another screen used to run router.replace as well and replace the screen in front.
// (고치던 단계 이어서 열기 was a fourth: the app opened 결과 확인 by itself at start, once per run and only over home. S15P31E109-891 removed it: nothing
// opens by itself at start now, and home's "단계 이어서 확인하기" card is the way back to the kept steps.)
// ---------------------------------------------------------------------------------------------------------------------------------

/** one notification tap as a key (the same response delivered twice has the same key) */
export function noticeKey(r: { actionIdentifier?: string; notification?: { date?: number; request?: { identifier?: string } } }): string {
  return `${r.notification?.request?.identifier ?? ""}|${r.actionIdentifier ?? ""}|${r.notification?.date ?? ""}`;
}
/** true for a key not seen within `windowMs`: a tap delivered twice within moments is one tap, a later tap on the same notice is another */
export function recentKeys(windowMs = 5000, now: () => number = Date.now): (key: string) => boolean {
  const at = new Map<string, number>();
  return (key) => {
    const t = now();
    for (const [k, v] of at) if (t - v >= windowMs) at.delete(k);
    if (at.has(key)) return false;
    at.set(key, t);
    return true;
  };
}

/** home asks once per run whether to show the welcome pages: only with the records loaded and none of them there */
export const askWelcome = (s: { ready: boolean; hasRecords: boolean; asked: boolean }) => s.ready && !s.hasRecords && !s.asked;
/** …and opens them only for a person who has not been through them and is still looking at home */
export const openWelcome = (s: { onboarded: boolean; focused: boolean }) => !s.onboarded && s.focused;

/** the analyze screen takes the end of a run when it is the one in front and has not taken that run before */
export const mayTakeEnd = (s: { focused: boolean; takenId: string | null; jobId: string }) => s.focused && s.takenId !== s.jobId;

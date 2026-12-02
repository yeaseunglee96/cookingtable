// 단계별 보기 · 따라 찍기 (app/cook/[key].tsx): a step's timer, and when the steps run by themselves, as plain rules (S15P31E109-910). No React and no
// device APIs, so it is unit tested (tests/cookflow.test.ts).
//
// The seconds used to count down in the screen's own state, so the whole screen, the video player included, was drawn again every second
// (and, while the camera recorded, its clock again every half second). The countdown now lives in components/StepTimer.tsx, which keeps one of
// these and draws only itself; the screen is told only when a step's time is up.
//
// Every step used to begin stopped: the person pressed 타이머 시작 for each of them. With the phone standing on the counter and the hands busy (team QA,
// 11/17) that is not workable, so the steps now go on by themselves: the screen starts once it has come in (in 따라 찍기 once the camera is recording, so
// the take and the steps start together), a step's timer running out moves on to the next step, and the last step stops. A tap on the video or the screen
// stops it, and another tap goes on. The timer still decides whether the video plays (S15P31E109-884).

/** how short a step's timer can be (s): a step of a few seconds still gets a moment to read */
export const STEP_MIN_S = 10;

/** how long a step's timer runs (s): how long the step took in the original video, but not under STEP_MIN_S */
export const stepSeconds = (start: number, end: number): number => Math.max(STEP_MIN_S, Math.round(end - start));

// ---------- the countdown of one step ----------
export type Countdown = { left: number; ended: boolean };

/** a step begins: its whole time, not ended */
export const countdownStart = (total: number): Countdown => ({ left: total, ended: false });

/**
 * One second goes by while it runs. The second that takes the last second away ends it, and only once: an ended countdown stays as it is, so a tick that
 * comes late (the screen was busy) cannot end the step twice.
 */
export function countdownTick(c: Countdown): Countdown {
  if (c.ended) return c;
  return c.left > 1 ? { left: c.left - 1, ended: false } : { left: 0, ended: true };
}

/** it goes on after a stop: a countdown that had ended begins the step again (it used to end once more at the next second and stay on 0:00) */
export const countdownResume = (c: Countdown, total: number): Countdown => (c.ended ? countdownStart(total) : c);

/** Milliseconds are retained across short pause/resume cycles; a delayed JS tick uses actual elapsed time. */
export type StepClock = { leftMs: number; since: number | null; ended: boolean };
export const newStepClock = (total: number): StepClock => ({ leftMs: Math.max(0, total * 1000), since: null, ended: false });
export function stepClockAt(c: StepClock, now: number): StepClock {
  if (c.since === null || c.ended) return c;
  const leftMs = Math.max(0, c.leftMs - Math.max(0, now - c.since));
  return { leftMs, since: leftMs > 0 ? now : null, ended: leftMs === 0 };
}
export function setStepClockRunning(c: StepClock, total: number, now: number, running: boolean): StepClock {
  const next = stepClockAt(c, now);
  if (!running) return { ...next, since: null };
  return { ...(next.ended ? newStepClock(total) : next), since: now };
}

// ---------- when the steps run ----------
/** the person's own say: "stop" (a tap while it runs, or the end of the last step), "go" (a tap while it waits or has stopped); null = the rules below decide */
export type Wish = "stop" | "go" | null;

export type RunInput = {
  settled: boolean;       // the screen has come in (lib/settle.ts): neither the video nor the timer starts before that
  following: boolean;     // 따라 찍기
  recording: boolean;     // the camera is recording
  cameraDenied: boolean;  // 따라 찍기 without a camera (the permission was refused): there is nothing to wait for
  wish: Wish;
};

/** do the video and the timer run now. A "go" does not wait for the camera: a person who taps while the camera is not ready (or never will be) is heard. */
export function shouldRun(i: RunInput): boolean {
  if (!i.settled || i.wish === "stop") return false;
  if (i.wish === "go") return true;
  return !i.following || i.recording || i.cameraDenied;
}

/** what the screen tells: running, stopped by the person (or by the last step ending), or not started yet (the screen still comes in, or the camera is getting ready) */
export type RunState = "starting" | "running" | "stopped";
export function runState(i: RunInput): RunState {
  if (shouldRun(i)) return "running";
  return i.wish === "stop" ? "stopped" : "starting";
}

/** what a tap on the video or the screen says: stop while it runs, go on otherwise */
export const tapped = (running: boolean): Wish => (running ? "stop" : "go");

/**
 * A step's time is up (step `i` of `count`): on to the next step, and the run goes on as it was; the last step stops (`stop`), and the person decides what
 * next (a tap plays it again, 완성 finishes).
 */
export function afterStepEnds(i: number, count: number): { step: number; stop: boolean } {
  return i + 1 < count ? { step: i + 1, stop: false } : { step: i, stop: true };
}

// S15P31E109-968 (phone test: pressing 단계 나누기 seemed to do nothing for a long time): where the time goes between the press and the upload's session being made.
// The start is a row of waits on the phone and over the network, one after another: the login token, the check for a stopped send of another video, the
// record id, the job, the video's length, the server's capabilities, the copy kept in the app, the record saved on the server, the upload session. When one
// of them stood still the screen said nothing and nobody could tell which. This keeps a clock reading for each step and, when the whole start took more than
// SLOW_START_MS, turns them into one short line for the error report (`start.slow`, appsvc.reportError). The clock is the phone's own (Date.now), passed in.
// Pure: no React, no device APIs, no network, so it is unit tested (tests/starttrace.test.ts); the screens and sendOriginal.ts only call mark().
//
//   tap      단계 나누기 was pressed (the clock starts here)
//   name     the dish name was accepted (a name that does not look like a dish is asked about first)
//   token    the login token is there (phone app only)
//   stalled  the check for a stopped send of another video is done; it may ask the person and empty the old send on the server (phone app only)
//   id       the record id is made
//   job      the job is registered, so the home card shows it from here
//   size     the video's length is read
//   caps     the server said it can split a video this long (GET /capabilities)
//   kept     the video is kept in the app
//   put      the record is saved on the server
//   session  the upload's session exists: the first line of the upload (or of the request, when the video was already up)
// A step that does not happen on this device (the web has no token or stopped-send step) is simply not in the line.

export const START_STEPS = ["tap", "name", "token", "stalled", "id", "job", "size", "caps", "kept", "put", "session"] as const;
export type StartStep = (typeof START_STEPS)[number];
export type StartMark = { step: StartStep; at: number };

/** a start longer than this (from the press to the upload's session, without the time a person spent answering a question) is reported */
export const SLOW_START_MS = 10_000;
/** how much of the line the error report keeps (appsvc.reportError and the server both cut the message at 300) */
export const START_LINE_MAX = 300;

const seconds = (ms: number) => Math.max(0, Math.round(ms / 1000));

/** milliseconds from the first mark to the last, minus `askedMs` (the time the person spent answering) */
export function startMs(marks: readonly StartMark[], askedMs = 0): number {
  if (marks.length < 2) return 0;
  return Math.max(0, marks[marks.length - 1].at - marks[0].at - Math.max(0, askedMs));
}

/** more than `limitMs` exactly: a start of precisely 10 s is not slow */
export const isSlowStart = (marks: readonly StartMark[], askedMs = 0, limitMs = SLOW_START_MS): boolean => startMs(marks, askedMs) > limitMs;

/**
 * "tap→id 334s: name 2s, token 1s, stalled 331s, id 0s": the seconds from the press to the last step, then what each step took after the one before it.
 * `(asked 5s)` says how much of that a person spent answering a question (the name sheet, the stopped-send sheet), which is not the app's time.
 * Never longer than START_LINE_MAX.
 */
export function startLine(marks: readonly StartMark[], askedMs = 0): string {
  if (marks.length < 2) return "tap 0s";
  const last = marks[marks.length - 1];
  const steps = marks.slice(1).map((m, i) => `${m.step} ${seconds(m.at - marks[i].at)}s`);
  const asked = seconds(askedMs) > 0 ? ` (asked ${seconds(askedMs)}s)` : "";
  const line = `tap→${last.step} ${seconds(last.at - marks[0].at)}s: ${steps.join(", ")}${asked}`;
  return line.length > START_LINE_MAX ? line.slice(0, START_LINE_MAX) : line;
}

export type StartTrace = {
  /** records the step once (a second mark of the same step is ignored); at "session" it answers the one line to report when the start was slow, otherwise null */
  mark(step: StartStep): string | null;
  /** passes a question the person answers (a sheet) through and counts the time it took apart from the app's own time */
  waiting<T>(question: Promise<T>): Promise<T>;
  marks(): StartMark[];
  askedMs(): number;
};

/** a new clock that starts now: the press */
export function startTrace(now: () => number = Date.now): StartTrace {
  const marks: StartMark[] = [{ step: "tap", at: now() }];
  let asked = 0, closed = false;
  return {
    mark(step) {
      if (!marks.some((m) => m.step === step)) marks.push({ step, at: now() });
      if (step !== "session" || closed) return null;
      closed = true;   // one line for one start, slow or not
      return isSlowStart(marks, asked) ? startLine(marks, asked) : null;
    },
    async waiting(question) {
      const began = now();
      try { return await question; } finally { asked += Math.max(0, now() - began); }
    },
    marks: () => marks.slice(),
    askedMs: () => asked,
  };
}

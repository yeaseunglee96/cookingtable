// What happens between pressing the reminder switch (or a time button) and the notification being set (S15P31E109-909, 팀원 QA 11/17: the switch
// stuttered). Before: the switch showed its new value only after the permission question, the scheduling and the save of all the app's data had
// finished, so it flipped, snapped back and flipped again; and every state change redrew the whole settings screen.
// Now: (1) the screen shows the person's choice at once (`want`), (2) the work starts after the screen has stopped moving, (3) one piece of work
// runs at a time and the last choice wins, (4) a time that is still being changed is saved once, after its last press.
// No React and no device modules, so it is unit tested (tests/remindflow.test.ts); lib/useremind.ts gives it the real ones.
import { normalizeRemind, REMIND_DENIED, REMIND_FAILED, REMIND_OFF, sameRemind, type Remind } from "./remindcore";

/** a timer that can be cancelled: setTimeout in the app, a hand-turned clock in the tests */
export type Timers = { set(run: () => void, ms: number): () => void };
export const realTimers: Timers = { set: (run, ms) => { const t = setTimeout(run, ms); return () => clearTimeout(t); } };

/** runs a function once the thread has nothing to draw, at the latest after `ms`; returns a cancel */
export type Idle = { request(run: () => void, ms: number): () => void };
/** the longest the switch's work waits for the thread to rest: a screen that never rests must not keep a reminder from being set */
export const AFTER_MS = 600;
/** where there is no idle callback, a short pause is enough for the press to have been drawn */
export const IDLE_FALLBACK_MS = 50;

/**
 * "After the screen has stopped moving" for the phone and the browser. react-native 0.88 removed InteractionManager (touching it throws), and its
 * replacement is requestIdleCallback; its `timeout` is the latest it may wait. The iPhone's browser has no requestIdleCallback.
 */
export const realIdle: Idle = {
  request(run, ms) {
    if (typeof requestIdleCallback === "function") {
      const handle = requestIdleCallback(() => run(), { timeout: ms });
      return () => cancelIdleCallback(handle);
    }
    const t = setTimeout(run, IDLE_FALLBACK_MS);
    return () => clearTimeout(t);
  },
};

/** what the screen draws: the choice not saved yet (null = show the saved one) and the line under the switch */
export type FlowView = { want: Remind | null; note: string };

export type FlowDeps = {
  /** the reminder as the app has it saved */
  stored: () => Remind;
  /** permission + the notification itself; true = it is set (a reminder turned off answers false) */
  schedule: (r: Remind) => Promise<boolean>;
  /** puts it in the app's data (it tells about a full phone by itself) */
  save: (r: Remind) => Promise<unknown>;
  /** runs the function once the screen has stopped moving */
  after: (run: () => void) => void;
  timers: Timers;
  show: (v: FlowView) => void;
  /** the line after a reminder was set: "매일 오후 6시에 알려 드릴게요" (the web says it differently) */
  done: (r: Remind) => string;
  /** how long a time waits for one more press before it is saved */
  settleMs?: number;
};

export type RemindFlow = {
  /** the person's change: shown now, saved later. `change` is given the latest choice, saved or not */
  ask(change: (cur: Remind) => Remind): void;
  /** saves what is waiting right now (the screen is being left) */
  flush(): Promise<void>;
  /** the screen is drawn: show() may be called. Returns what runs when it goes (saves what is waiting, stops showing) */
  attach(): () => void;
};

export const SETTLE_MS = 600;

export function createRemindFlow(d: FlowDeps): RemindFlow {
  const settle = d.settleMs ?? SETTLE_MS;
  let want: Remind | null = null;       // the last thing asked for that nothing has saved yet: the screen shows it instead of the saved value
  let note = "";
  let applied: Remind | null = null;    // what this flow saved last, while it is busy (the app's own data is read again once it is idle)
  let cancelWait: (() => void) | null = null;
  // `draining` is a flag of its own and not "the promise is set": a loop with nothing to do finishes before the promise is even assigned, and a lock made of the
  // promise would then stay shut for ever
  let draining = false;
  let current: Promise<void> = Promise.resolve();
  let closed = false;

  const show = () => { if (!closed) d.show({ want, note }); };

  // One loop, one piece of work at a time. A choice made while it runs is picked up before the loop ends, so the last one always wins and two
  // notification calls never overlap.
  function drain(): Promise<void> {
    if (draining) return current;
    draining = true;
    current = (async () => {
      try {
        while (want && !sameRemind(want, applied ?? d.stored())) {
          const target: Remind = want;
          let ok = false, failed = false;
          try { ok = await d.schedule(target); } catch { failed = true; }
          // not set (no permission, or the call failed): saved as off, so the switch goes back instead of promising a reminder that will not come
          const saved: Remind = { ...target, on: target.on && ok };
          await Promise.resolve(d.save(saved)).catch(() => {});
          applied = saved;
          // asked for something else while this ran: that one is next, and this one is not announced
          if (want && !sameRemind(want, target)) continue;
          want = null;
          note = failed ? REMIND_FAILED : !target.on ? REMIND_OFF : ok ? d.done(target) : REMIND_DENIED;
          show();
        }
        if (want) { want = null; show(); }   // it equals what is saved: nothing to do (on, then off again before anything started)
      } finally { applied = null; draining = false; }
    })();
    return current;
  }

  function ask(change: (cur: Remind) => Remind) {
    if (closed) return;
    const cur = want ?? applied ?? d.stored();
    const next = normalizeRemind(change(cur));
    if (sameRemind(next, cur)) return;
    const switched = next.on !== cur.on;
    want = next; note = "";
    show();   // the screen follows the finger at once
    cancelWait?.(); cancelWait = null;
    const start = () => { cancelWait = null; d.after(() => { void drain(); }); };
    // a switch is applied as soon as the screen is still; a time waits for its last press (and takes any switch pressed meanwhile with it)
    if (switched || settle <= 0) start(); else cancelWait = d.timers.set(start, settle);
  }

  function flush(): Promise<void> {
    cancelWait?.(); cancelWait = null;
    return drain();
  }

  function attach(): () => void {
    closed = false;
    return () => { closed = true; void flush(); };
  }

  return { ask, flush, attach };
}

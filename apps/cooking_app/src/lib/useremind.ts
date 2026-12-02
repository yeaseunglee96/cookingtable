// The daily reminder for a screen (S15P31E109-909): the switch, the time and the line under them, drawn by the 설정 list and by the home bell sheet.
// What is shown is the person's choice at once and the saved value once the work is done (lib/remindflow.ts); the state it changes belongs to
// the small component that calls this hook, so pressing the switch does not redraw the rest of the screen. Each caller has its own flow; the
// app's saved data stays the truth, and a flow that has nothing waiting simply follows it (the bell sheet and 설정 can both be open in the tabs).
import { useEffect, useMemo, useRef, useState } from "react";
import { AppState } from "react-native";
import { canRemind, remindDone, setReminder } from "./remind";
import { clockLabel, normalizeRemind, type Clock } from "./remindcore";
import { AFTER_MS, createRemindFlow, realIdle, realTimers, type FlowView, type RemindFlow } from "./remindflow";
import { useApp } from "./state";

export function useRemind() {
  const { data, setRemind } = useApp();
  const stored = useMemo(() => normalizeRemind(data.remind), [data.remind]);
  const [view, setView] = useState<FlowView>({ want: null, note: "" });
  // the flow outlives renders and must see the newest saved value and save function without being made again
  const live = useRef({ stored, setRemind });
  live.current = { stored, setRemind };
  const flow = useRef<RemindFlow | null>(null);
  if (!flow.current) {
    flow.current = createRemindFlow({
      stored: () => live.current.stored,
      schedule: (r) => setReminder(r.on, r.hour, r.minute),
      save: (r) => live.current.setRemind(r.on, r.hour, r.minute),
      after: (run) => { realIdle.request(run, AFTER_MS); },
      timers: realTimers,
      show: setView,
      done: (r) => remindDone(clockLabel(r)),
    });
  }
  // leaving the screen, or the app going to the background (where the system may end it), saves a change that was still waiting for its last press
  useEffect(() => {
    const f = flow.current!;
    const detach = f.attach();
    const sub = AppState.addEventListener("change", (state) => { if (state !== "active") void f.flush(); });
    return () => { sub.remove(); detach(); };
  }, []);
  const now = view.want ?? stored;
  return {
    on: now.on, hour: now.hour, minute: now.minute, note: view.note, canRemind,
    /** the switch */
    toggle: (on: boolean) => flow.current!.ask((cur) => ({ ...cur, on })),
    /** a new time from the latest one: change((c) => stepMinute(c, 5)) */
    change: (next: (c: Clock) => Clock) => flow.current!.ask((cur) => ({ ...cur, ...next({ hour: cur.hour, minute: cur.minute }) })),
  };
}

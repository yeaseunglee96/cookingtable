// The step timer of 단계별 보기 (app/cook/[key].tsx), a component of its own (S15P31E109-910). It counts down every second. While that count was state of the
// screen, the whole screen, the video player included, was drawn again at every second; now only these few views are, and the screen is told once, when the
// time is up (`onEnd`). The count itself is in lib/cookflow.ts (unit tested). The screen decides whether it runs (`running`) and what a press does (`onToggle`).
// The steps run by themselves now (-910), so the white button says 멈춤 while it runs and 이어서 while it is stopped, not 타이머 시작.
import { useEffect, useRef, useState } from "react";
import { AppState, Pressable, StyleSheet, Text, View } from "react-native";
import { useIsFocused } from "expo-router";
import { newStepClock, setStepClockRunning, stepClockAt, type StepClock } from "../lib/cookflow";
import { mmss } from "../lib/domain";
import { C, s } from "../lib/theme";
import { Icon } from "./ui";

type Props = {
  total: number;          // how many seconds this step runs (cookflow.stepSeconds)
  running: boolean;
  onToggle: () => void;   // the timer was pressed
  onEnd: () => void;      // the time is up (once per run of a step)
};

export function StepTimer({ total, running, onToggle, onEnd }: Props) {
  const clock = useRef<StepClock>(newStepClock(total));
  const focused = useIsFocused();
  const [appActive, setAppActive] = useState(() => AppState.currentState !== "background" && AppState.currentState !== "inactive");
  useEffect(() => {
    const sub = AppState.addEventListener("change", s => setAppActive(s === "active"));
    return () => sub.remove();
  }, []);
  const ticking = running && focused && appActive;
  const [left, setLeft] = useState(total);
  const end = useRef(onEnd);   // the screen draws a new function every time; the interval must call the latest one, not start over for it
  end.current = onEnd;
  // another length (a new step): from its top
  useEffect(() => { clock.current = newStepClock(total); setLeft(total); }, [total]);
  useEffect(() => {
    clock.current = setStepClockRunning(clock.current, total, Date.now(), ticking);
    setLeft(Math.ceil(clock.current.leftMs / 1000));
    if (!ticking) return;
    const t = setInterval(() => {
      const was = clock.current;
      clock.current = stepClockAt(was, Date.now());
      setLeft(Math.ceil(clock.current.leftMs / 1000));
      if (clock.current.ended && !was.ended) end.current();
    }, 250);
    return () => { clearInterval(t); clock.current = setStepClockRunning(clock.current, total, Date.now(), false); };
  }, [ticking, total]);
  return (
    <Pressable onPress={onToggle} style={({ pressed }) => [st.timer, pressed && s.pressedCard]} accessibilityRole="button" accessibilityLabel={running ? "타이머 멈춤" : "타이머 시작"}>
      <View style={[st.ring, running && { borderColor: C.brand }]}><Icon name={running ? "pause" : "play"} color="#fff" /></View>
      <View style={{ flex: 1 }}><Text style={st.time}>{mmss(left)}</Text><Text style={st.count}>원래 영상 기준</Text></View>
      <View style={st.timerBtn}><Text style={{ fontWeight: "700", color: C.ink }}>{running ? "멈춤" : "이어서"}</Text></View>
    </Pressable>
  );
}

const st = StyleSheet.create({
  timer: { flexDirection: "row", alignItems: "center", gap: 16, backgroundColor: "#221d19", borderRadius: 16, padding: 14 },
  ring: { width: 58, height: 58, borderRadius: 29, borderWidth: 4, borderColor: "#4a403a", alignItems: "center", justifyContent: "center" },
  time: { color: "#fff", fontSize: 30, fontWeight: "700" },
  count: { color: "#a39a92", fontSize: 12 },
  timerBtn: { backgroundColor: "#fff", borderRadius: 12, paddingHorizontal: 14, paddingVertical: 10 },
});

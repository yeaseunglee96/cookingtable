// The reminder's time picker (S15P31E109-909, 팀원 QA 11/17: "알림 시간이 몇 개뿐이에요"): 오전/오후, then the hour and the minutes with buttons —
// any time of the day, not one of six. No native time picker package is in package.json (and the web has none), so it is drawn with the app's
// own buttons and looks and works the same on the phone and in the browser. The buttons are small ones, which take presses in a row without
// the double-tap guard (Button in ui.tsx), and each is named for a screen reader. The rules are lib/remindcore.ts.
import { StyleSheet, Text, View } from "react-native";
import { type Clock, hour12, isPm, pad2, setPeriod, stepHour, stepMinute } from "../lib/remindcore";
import { C, FONT, s } from "../lib/theme";
import { Button, Chip } from "./ui";

export const HOUR_STEPS = [-1, 1] as const;
export const MINUTE_STEPS = [-5, -1, 1, 5] as const;

function Stepper({ unit, face, say, deltas, onStep }: { unit: "시" | "분"; face: string; say: string; deltas: readonly number[]; onStep: (d: number) => void }) {
  const button = (d: number) => (
    <Button key={d} small kind="ghost" title={`${d < 0 ? "−" : "+"}${Math.abs(d)}`} label={`${unit} ${Math.abs(d)}${unit === "시" ? "시간" : "분"} ${d < 0 ? "빼기" : "더하기"}`}
      onPress={() => onStep(d)} style={st.button} />
  );
  return (
    <View style={[s.row, st.line]}>
      <Text style={st.unit}>{unit}</Text>
      <View style={st.group}>{deltas.filter((d) => d < 0).map(button)}</View>
      <Text style={st.face} accessibilityLabel={say} accessibilityLiveRegion="polite">{face}</Text>
      <View style={st.group}>{deltas.filter((d) => d > 0).map(button)}</View>
    </View>
  );
}

/** value = the time now; onChange gets a function from the latest time to the new one, so presses in a row build on each other */
export function RemindTime({ value, onChange }: { value: Clock; onChange: (next: (c: Clock) => Clock) => void }) {
  const pm = isPm(value.hour);
  return (
    <View style={st.box}>
      <View style={s.row}>
        <Chip label="오전" on={!pm} onPress={() => onChange((c) => setPeriod(c, false))} />
        <Chip label="오후" on={pm} onPress={() => onChange((c) => setPeriod(c, true))} />
      </View>
      <Stepper unit="시" face={String(hour12(value.hour))} say={`${hour12(value.hour)}시`} deltas={HOUR_STEPS} onStep={(d) => onChange((c) => stepHour(c, d))} />
      <Stepper unit="분" face={pad2(value.minute)} say={`${value.minute}분`} deltas={MINUTE_STEPS} onStep={(d) => onChange((c) => stepMinute(c, d))} />
    </View>
  );
}

const st = StyleSheet.create({
  // a pale panel tucked under the row that opened it (same as the opened lists in 설정)
  box: { backgroundColor: C.sunk, borderRadius: 14, padding: 12, gap: 12 },
  line: { flexWrap: "wrap", justifyContent: "center" },
  unit: { width: 20, fontFamily: FONT.bold, fontSize: 14, color: C.ink3 },
  group: { flexDirection: "row", gap: 6 },
  button: { minWidth: 44, paddingHorizontal: 6 },
  face: { minWidth: 48, textAlign: "center", fontFamily: FONT.bold, fontSize: 22, color: C.ink },
});

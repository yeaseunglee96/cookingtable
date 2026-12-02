// 완성된 결과물 피드백 (S15P31E109-539, 장효준 11-10 지시): one quiet row under the content on the share screen —
// "이 숏폼, 어땠어요?" 좋아요 / 아쉬워요. 좋아요 is one tap. 아쉬워요 opens a sheet: what was wrong (several may be chosen), which
// steps (optional) and a line (optional). It never opens by itself and never blocks copying or posting.
// What is asked and how it is sent: lib/contentfeedbackcore.ts, lib/contentfeedback.ts.
// S15P31E109-886 (진미리: 평가한 글이 계속 보이고 또 평가할 수 있었다): one answer per tab of a record. Once answered the row is gone at once (a toast says thanks)
// and it does not come back when the screen is opened again; the answered tabs are kept on the phone (contentfeedback.ts) and the server keeps the first answer.
import { useEffect, useRef, useState } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { flushFeedback, giveFeedback } from "../lib/contentfeedback";
import { BOX_MAX_HEIGHT } from "../lib/inputlimits";
import { canAsk, QUESTION, REASONS, type Channel, type Made } from "../lib/contentfeedbackcore";
import { loadAnswered } from "../lib/contentfeedback";
import { addAnswered, answeredKey, hasAnswered } from "../lib/contentfeedbackcore";
import { useApp } from "../lib/state";
import { C, s } from "../lib/theme";
import type { Rec } from "../lib/types";
import { Sheet } from "./Sheet";
import { Button, Icon, toast } from "./ui";

// S15P31E109-983 (v3 시안 ⑤ 덧붙임): `flat` = 공유 화면 맨 아래의 가장 약한 한 줄. 상자·테두리 없이 얇은 선 하나로 떼고, 버튼은 글자 버튼이다
export function ContentFeedback({ rec, kind, made, flat }: { rec: Rec; kind: string; made?: Made; flat?: boolean }) {
  const { data } = useApp();
  const records = useRef(data.records);
  records.current = data.records;
  const recordOf = (id: string) => records.current.find((r) => r.id === id);
  // the tabs of records already answered (answeredKey), read from the phone; null until it is read, so an answered row never flashes first.
  // Per tab: 좋아요 on the blog post says nothing about the short
  const [given, setGiven] = useState<string[] | null>(null);
  const taken = useRef(new Set<string>());   // a second tap before the screen is redrawn is not a second answer
  const [open, setOpen] = useState(false);
  const [reasons, setReasons] = useState<string[]>([]);
  const [steps, setSteps] = useState<number[]>([]);
  const [note, setNote] = useState("");
  // answers that could not go last time (offline, not logged in) go when the screen opens
  useEffect(() => {
    let alive = true;
    loadAnswered().then((kept) => { if (alive) setGiven((now) => [...new Set([...(now ?? []), ...kept])]); });
    flushFeedback(recordOf).catch(() => 0);
    return () => { alive = false; };
  }, [rec.id]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!canAsk(rec, kind)) return null;
  if (given === null || hasAnswered(given, rec.id, kind)) return null;   // answered once: the question is gone

  const flip = <T,>(list: T[], x: T) => (list.includes(x) ? list.filter((y) => y !== x) : [...list, x]);
  const send = (like: boolean) => {
    const channel: Channel = kind;   // the tab being answered (canAsk above says it is one of the four)
    const key = answeredKey(rec.id, channel);
    if (taken.current.has(key)) return;
    taken.current.add(key);
    setGiven((g) => addAnswered(g ?? [], rec.id, channel));   // the row leaves now; giveFeedback keeps it on the phone and sends it
    setOpen(false);
    toast(like ? "좋았다고 알려 주셔서 고마워요" : "알려 주셔서 고마워요", like ? {} : { sub: "고치는 데 쓸게요" });
    giveFeedback(rec, { channel: kind, like, reasons, steps, comment: note, made: made ?? {} }, recordOf);
  };
  const ask = () => { setReasons([]); setSteps([]); setNote(""); setOpen(true); };

  return (
    <View style={flat ? st.flatRow : st.row} accessibilityRole="summary">
      <Text style={[flat ? s.small : s.body, { flex: 1 }, flat && { fontSize: 14, lineHeight: 20 }]}>{QUESTION[kind]}</Text>
      <Pressable onPress={() => send(true)} accessibilityRole="button" accessibilityLabel="좋아요" hitSlop={4} style={({ pressed }) => [flat ? st.flatPick : st.pick, pressed && s.pressed]}>
        <Icon name="thumbs-up-outline" size={flat ? 18 : 20} color={flat ? C.ink2 : C.brand} /><Text style={flat ? st.flatText : st.pickText}>좋아요</Text>
      </Pressable>
      <Pressable onPress={ask} accessibilityRole="button" accessibilityLabel="아쉬워요" hitSlop={4} style={({ pressed }) => [flat ? st.flatPick : st.pick, pressed && s.pressed]}>
        <Icon name="thumbs-down-outline" size={flat ? 18 : 20} color={C.ink2} /><Text style={flat ? st.flatText : st.pickText}>아쉬워요</Text>
      </Pressable>
      <Sheet open={open} title="어떤 점이 아쉬웠나요?" onClose={() => setOpen(false)}>
        <Text style={s.small}>여러 개 골라도 돼요</Text>
        <View style={{ gap: 8 }}>
          {REASONS[kind].map(([code, label]) => {
            const on = reasons.includes(code);
            return (
              <Pressable key={code} onPress={() => setReasons((r) => flip(r, code))} accessibilityRole="checkbox" accessibilityLabel={label}
                accessibilityState={{ checked: on }} aria-checked={on} style={({ pressed }) => [st.reason, on && st.on, pressed && s.pressed]}>
                <View style={[st.box, on && st.boxOn]}>{on ? <Icon name="checkmark" size={18} color="#fff" /> : null}</View>
                <Text style={[st.reasonText, on && { color: C.brandInk }]}>{label}</Text>
              </Pressable>
            );
          })}
        </View>
        <Text style={st.label}>어느 단계였나요? (안 골라도 돼요)</Text>
        <View style={st.steps}>
          {rec.steps.map((x, i) => {
            const on = steps.includes(i);
            return (
              <Pressable key={i} onPress={() => setSteps((v) => flip(v, i))} accessibilityRole="checkbox" accessibilityLabel={`${i + 1}단계 ${x.label}`}
                accessibilityState={{ checked: on }} aria-checked={on} style={({ pressed }) => [st.step, on && st.on, pressed && s.pressed]}>
                <Text numberOfLines={1} style={[st.stepText, on && { color: C.brandInk }]}>{i + 1}. {x.label}</Text>
              </Pressable>
            );
          })}
        </View>
        <TextInput value={note} onChangeText={setNote} maxLength={500} placeholder="더 알려 주실 내용 (안 적어도 돼요)" placeholderTextColor={C.hint}
          style={[s.input, { minHeight: 52, maxHeight: BOX_MAX_HEIGHT }]} multiline accessibilityLabel="더 알려 주실 내용" />
        <Button title="보내기" icon="send-outline" onPress={() => send(false)} />
      </Sheet>
    </View>
  );
}

const st = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", gap: 8, minHeight: 56, paddingHorizontal: 14, paddingVertical: 8, borderRadius: 16, borderWidth: 1, borderColor: C.line, backgroundColor: C.card },
  pick: { flexDirection: "row", alignItems: "center", gap: 6, minHeight: 44, paddingHorizontal: 12, borderRadius: 999, borderWidth: 1, borderColor: C.line, backgroundColor: C.bg },
  pickText: { fontSize: 15, fontWeight: "700", color: C.ink },
  flatRow: { flexDirection: "row", alignItems: "center", gap: 2, minHeight: 52, paddingTop: 10, borderTopWidth: 1, borderTopColor: C.line },
  flatPick: { flexDirection: "row", alignItems: "center", gap: 5, minHeight: 44, paddingHorizontal: 10, borderRadius: 10 },
  flatText: { fontSize: 14, fontWeight: "700", color: C.ink2 },
  label: { fontSize: 15, fontWeight: "700", color: C.ink, marginTop: 4 },
  reason: { flexDirection: "row", alignItems: "center", gap: 12, minHeight: 52, paddingHorizontal: 14, borderRadius: 14, borderWidth: 1, borderColor: C.line, backgroundColor: C.card },
  on: { borderColor: C.brand, backgroundColor: C.brandSoft },
  reasonText: { flex: 1, fontSize: 16, fontWeight: "600", color: C.ink },
  box: { width: 26, height: 26, borderRadius: 8, borderWidth: 1.5, borderColor: C.line, alignItems: "center", justifyContent: "center", backgroundColor: C.card },
  boxOn: { backgroundColor: C.brand, borderColor: C.brand },
  steps: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  step: { minHeight: 44, maxWidth: "100%", justifyContent: "center", paddingHorizontal: 14, borderRadius: 999, borderWidth: 1, borderColor: C.line, backgroundColor: C.card },
  stepText: { fontSize: 15, fontWeight: "600", color: C.ink },
});

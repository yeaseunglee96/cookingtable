// 레시피 정보 질문 카드 (0.4.17, 장효준 2026-11-22 최종 미리보기 "이대로"). 규칙은 lib/recipeqs.ts (단위 시험).
// 접힘: '레시피 정보 · 적기 ›' 한 줄 → 누르면 질문 하나씩(답은 위에 칩으로 쌓임, 건너뛰기 가능) → 다 답하면 칩 요약만 남는다(칩을 누르면 그 질문으로).
// 답할 때마다 onChange 로 레시피 카드의 info 가 바뀐다: 저장은 카드의 자동 저장이 지금처럼 맡는다(Info 형식은 그대로).
import { useMemo, useState } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { answer, answered, anyAnswered, ingrItems, ingrText, ingredientHints, LEVEL_OPTS, noteHints, QUESTIONS, SERV_OPTS, type QKey } from "../lib/recipeqs";
import { BOX_MAX_HEIGHT } from "../lib/inputlimits";
import { C, FONT, s } from "../lib/theme";
import type { Info } from "../lib/types";
import { Icon } from "./ui";

const DONE = QUESTIONS.length;

export function RecipeQuestions({ info, onChange, dish, labels }: { info: Info; onChange: (info: Info) => void; dish: string; labels: string[] }) {
  // -1 = 접힘, 0..4 = 그 질문, DONE = 칩 요약
  const [at, setAt] = useState(() => (anyAnswered(info) ? DONE : -1));
  const [skipped, setSkipped] = useState<Set<QKey>>(new Set());
  const [text, setText] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const hints = useMemo(() => ingredientHints(labels, dish), [labels.join("\n"), dish]); // eslint-disable-line react-hooks/exhaustive-deps
  const notes = useMemo(() => noteHints(dish, labels), [labels.join("\n"), dish]); // eslint-disable-line react-hooks/exhaustive-deps

  const open = (i: number) => {
    const q = QUESTIONS[i];
    setAt(i);
    if (!q) return;
    if (q.key === "ingr") {
      // chips stay chips; what was typed by hand (amounts, names not found in the steps) stays in the box
      const items = ingrItems(info.ingr);
      setPicked(items.filter((x) => hints.includes(x)));
      setText(ingrText(items.filter((x) => !hints.includes(x))));
    } else {
      setPicked([]);
      setText(q.key === "note" || q.key === "tip" ? info[q.key] : "");
    }
  };
  const next = (from: number) => open(from + 1 >= DONE ? DONE : from + 1);
  const unskip = (key: QKey) => setSkipped((p) => { const n = new Set(p); n.delete(key); return n; });
  const give = (i: number, value: string) => { const q = QUESTIONS[i]; onChange(answer(info, q.key, value)); unskip(q.key); next(i); };
  const skip = (i: number) => { const q = QUESTIONS[i]; setSkipped((p) => new Set(p).add(q.key)); next(i); };

  const chips = (
    <View style={st.chips}>
      {QUESTIONS.map((q, i) => {
        const v = answered(info, q.key);
        const sk = !v && skipped.has(q.key);
        if (!v && !sk) return null;
        return (
          <Pressable key={q.key} onPress={() => open(i)} accessibilityRole="button" accessibilityLabel={`${q.label} ${v || "건너뜀"}, 눌러서 고치기`}
            style={({ pressed }) => [st.ans, sk && st.ansSkip, pressed && s.pressed]}>
            <Text numberOfLines={1} style={[st.ansText, sk && { color: C.ink3 }]}>{q.label} · {v || "건너뜀"}</Text>
          </Pressable>
        );
      })}
    </View>
  );

  if (at < 0) {
    return (
      <Pressable onPress={() => open(0)} accessibilityRole="button" accessibilityLabel="레시피 정보 적기" style={({ pressed }) => [st.row, pressed && s.pressed]}>
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text style={st.label}>레시피 정보</Text>
          <Text style={st.hint}>재료·인분·난이도를 적으면 공유 글에 들어가요</Text>
        </View>
        <View style={st.pick}><Text style={st.pickText}>적기</Text><Icon name="chevron-forward" size={18} color={C.ink3} /></View>
      </Pressable>
    );
  }
  if (at >= DONE) {
    return (
      <View style={st.row}>
        <View style={{ flex: 1, minWidth: 0, gap: 6 }}>
          <Text style={st.label}>레시피 정보</Text>
          {anyAnswered(info) || skipped.size ? chips : <Text style={st.hint}>모두 건너뛰었어요</Text>}
        </View>
        <Pressable onPress={() => open(0)} hitSlop={8} accessibilityRole="button" accessibilityLabel="레시피 정보 고치기" style={({ pressed }) => [st.pick, pressed && s.pressed]}>
          <Text style={st.pickText}>고치기</Text><Icon name="chevron-forward" size={18} color={C.ink3} />
        </Pressable>
      </View>
    );
  }

  const q = QUESTIONS[at];
  const opts = q.key === "serv" ? SERV_OPTS : q.key === "level" ? LEVEL_OPTS : q.key === "ingr" ? Array.from(new Set([...hints, ...picked])) : q.key === "note" ? notes : [];
  const now = q.key === "serv" ? info.serv : q.key === "level" ? info.level : "";
  const typed = q.key === "ingr" || q.key === "note" || q.key === "tip";
  const finish = () => {
    if (q.key === "ingr") give(at, ingrText([...picked, ...ingrItems(text)]));
    else give(at, text);
  };
  return (
    <View style={st.card}>
      <View style={st.head}>
        <Text style={st.headTitle}>레시피 정보</Text>
        <Text style={st.count}>{at + 1} / {QUESTIONS.length}</Text>
      </View>
      {chips}
      <Text style={st.ask} accessibilityRole="header">{q.ask}</Text>
      {q.hint && opts.length ? <Text style={st.hint}>{q.hint}</Text> : null}
      {opts.length ? (
        <View style={st.opts}>
          {opts.map((o) => {
            const on = q.key === "ingr" ? picked.includes(o) : q.key === "note" ? text === o : now === o && !!answered(info, q.key);
            return (
              <Pressable key={o} accessibilityRole={q.multi ? "checkbox" : "button"} accessibilityState={q.multi ? { checked: on } : { selected: on }}
                onPress={() => {
                  if (q.key === "ingr") setPicked((p) => (p.includes(o) ? p.filter((x) => x !== o) : [...p, o]));
                  else if (q.key === "note") setText(o);
                  else give(at, o);
                }}
                style={({ pressed }) => [st.opt, on && st.optOn, pressed && s.pressed]}>
                <Text style={[st.optText, on && { color: C.brandInk }]}>{q.key === "serv" ? `${o}인분` : o}</Text>
              </Pressable>
            );
          })}
        </View>
      ) : null}
      {typed ? (
        <TextInput style={[s.input, q.key === "tip" && { maxHeight: BOX_MAX_HEIGHT }]} placeholderTextColor={C.hint} placeholder={q.placeholder} value={text} onChangeText={setText} maxLength={q.max}
          multiline={q.key === "tip"} accessibilityLabel={`${q.label} 직접 적기`} />
      ) : null}
      <View style={st.foot}>
        <Pressable onPress={() => skip(at)} hitSlop={8} accessibilityRole="button" style={({ pressed }) => [st.skip, pressed && s.pressed]}>
          <Text style={st.skipText}>건너뛰기</Text>
        </Pressable>
        {typed ? (
          <Pressable onPress={finish} accessibilityRole="button" style={({ pressed }) => [st.next, pressed && s.pressed]}>
            <Text style={st.nextText}>{at + 1 >= DONE ? "다 적었어요" : "다음"}</Text>
          </Pressable>
        ) : null}
      </View>
    </View>
  );
}

const st = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", gap: 12, minHeight: 60, paddingVertical: 6 },
  label: { fontSize: 16, lineHeight: 22, fontFamily: FONT.regular, color: C.ink },
  hint: { fontSize: 13, lineHeight: 18, fontFamily: FONT.regular, color: C.ink3, marginTop: 1 },
  pick: { flexDirection: "row", alignItems: "center", gap: 2, minHeight: 44, paddingLeft: 12 },
  pickText: { fontSize: 15, lineHeight: 20, fontFamily: FONT.bold, color: C.ink2 },
  card: { backgroundColor: C.card, borderRadius: 18, borderWidth: 1, borderColor: C.line, padding: 16, gap: 10, marginVertical: 6 },
  head: { flexDirection: "row", alignItems: "baseline", justifyContent: "space-between" },
  headTitle: { fontSize: 13, lineHeight: 18, fontFamily: FONT.bold, color: C.ink3 },
  count: { fontSize: 13, lineHeight: 18, fontFamily: FONT.bold, color: C.ink3 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  ans: { maxWidth: "100%", backgroundColor: C.brandSoft, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 6 },
  ansSkip: { backgroundColor: "transparent", borderWidth: 1, borderColor: C.line, borderStyle: "dashed" },
  ansText: { fontSize: 13, lineHeight: 17, fontFamily: FONT.bold, color: C.brandInk },
  ask: { fontSize: 18, lineHeight: 24, fontFamily: FONT.bold, color: C.ink, letterSpacing: -0.3 },
  opts: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  opt: { minHeight: 40, justifyContent: "center", paddingHorizontal: 14, borderRadius: 999, borderWidth: 1.5, borderColor: C.line, backgroundColor: C.card },
  optOn: { borderColor: C.brand, backgroundColor: C.brandSoft },
  optText: { fontSize: 15, lineHeight: 20, fontFamily: FONT.bold, color: C.ink2 },
  foot: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginTop: 2 },
  skip: { minHeight: 44, justifyContent: "center" },
  skipText: { fontSize: 15, lineHeight: 20, fontFamily: FONT.bold, color: C.ink3 },
  next: { minHeight: 44, justifyContent: "center", paddingHorizontal: 18, borderRadius: 999, backgroundColor: C.ink },
  nextText: { fontSize: 15, lineHeight: 20, fontFamily: FONT.bold, color: "#fff" },
});

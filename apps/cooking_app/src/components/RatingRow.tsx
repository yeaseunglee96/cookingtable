// 결과 화면 아래의 평가 줄 (S15P31E109-886). 아직 평가하지 않은 결과는 "구간·라벨링 품질 평가" 버튼을 보여 주고, 평가한 결과는 다시 묻지 않고
// "평가 완료 · 구간 ★4 · 라벨링 ★5"와 "다시 평가하기"를 보여 준다. 다시 평가하면 서버에는 새 평가가 하나 더 남고 지난 평가도 그대로 있다.
// 무엇을 보여 줄지는 lib/qualityRequired.ts의 ratingRowView가 정한다(순수, 단위 시험). 저장한 평가를 읽는 동안에는 아무것도 그리지 않는다.
import { Pressable, StyleSheet, Text, View } from "react-native";
import { ratingRowView } from "../lib/qualityRequired";
import type { RatingInput } from "../lib/readtrail";
import { C, s } from "../lib/theme";
import { Button, Icon } from "./ui";

export function RatingRow({ saved, onOpen }: { saved: RatingInput | null | undefined; onOpen: () => void }) {
  const v = ratingRowView(saved);
  if (v.kind === "wait") return null;
  if (v.kind === "ask") return <View style={st.box}><Button title={v.button} kind="soft" onPress={onOpen} /></View>;
  return (
    <View style={[st.box, s.row, { flexWrap: "wrap", justifyContent: "space-between" }]}>
      <View style={[s.row, { gap: 6, flexShrink: 1 }]} accessible accessibilityLabel={v.line.spoken}>
        <Icon name="checkmark-circle" size={22} color={C.green} />
        <Text style={st.done}>{v.line.text}</Text>
      </View>
      <Pressable onPress={onOpen} accessibilityRole="button" accessibilityLabel={v.line.again} hitSlop={8} style={({ pressed }) => [s.tap, pressed && s.pressed]}>
        <Text style={st.again}>{v.line.again}</Text>
      </Pressable>
    </View>
  );
}

const st = StyleSheet.create({
  box: { gap: 8, marginTop: 16 },
  done: { flexShrink: 1, fontSize: 16, lineHeight: 22, fontWeight: "700", color: C.green },
  again: { fontSize: 16, fontWeight: "700", color: C.brandInk },
});

// 영상 한 편의 상태 칩 (S15P31E109-932 A안): "AI 판독 중", "확인 중", "1만 원 받을 예정", "받음", "지급 안 됨", "요리 영상 아님".
// ui.tsx의 Tag(11px)는 이 칩에는 작다(UI 교과서 1장 3: 모바일 글자 14 이상). 색은 받을 돈(초록)과 확인 중(주황)에만 쓰고 나머지는 회색 바탕에 둔다.
import { StyleSheet, Text } from "react-native";
import type { Chip } from "../lib/participationrewards";
import { C, FONT } from "../lib/theme";

export function RewardChip({ chip }: { chip: Chip }) {
  return (
    <Text style={[st.chip, chip.tone === "brand" && st.brand, chip.tone === "green" && st.green]} numberOfLines={1}>{chip.label}</Text>
  );
}

const st = StyleSheet.create({
  chip: { alignSelf: "flex-start", fontFamily: FONT.bold, fontSize: 14, lineHeight: 19, paddingHorizontal: 10, paddingVertical: 3, borderRadius: 999, overflow: "hidden", backgroundColor: C.sunk, color: C.ink2 },
  brand: { backgroundColor: C.brandSoft, color: C.brandInk },
  green: { backgroundColor: C.greenSoft, color: C.green },
});

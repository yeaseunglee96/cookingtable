// 공유 화면의 작은 부품들 (S15P31E109-983, 장효준 v3 시안 2026-11-22: 회전 카드 아래를 5단계 위계로).
// 팀 UI 교과서(tools/design_system/textbook.md)를 따른다: 감싸지 말고 바닥에 깐다(1장 4, 7.2) — 설정은 상자 없는 줄(SettingRow)과 약한 섹션 제목(Section),
// 채운 버튼은 화면에 하나만 두고 같은 결과물로 하는 다른 일은 테두리 없는 아이콘 줄(ActionRow)로 낮춘다(9.1), 고를 것이 많은 설정은 바텀시트(9.4).
import type { ReactNode } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { C, FONT, s } from "../lib/theme";
import { FloatSheet } from "./FloatSheet";
import { Icon } from "./ui";

type IconName = Parameters<typeof Icon>[0]["name"];

/** ③ 설정 묶음: 작은 섹션 제목 + 줄들. 묶음 사이 간격은 화면(page gap)이 준다 */
export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <View accessibilityRole="summary" accessibilityLabel={title}>
      <Text style={st.secTitle}>{title}</Text>
      {children}
    </View>
  );
}

/** 설정 한 줄: 이름(16)·설명(13) 왼쪽, 조절 장치(토글이나 PickValue) 오른쪽, 높이 60 이상, 선 없음 */
export function SettingRow({ label, hint, right }: { label: string; hint?: string; right: ReactNode }) {
  return (
    <View style={st.row}>
      <View style={{ flex: 1, minWidth: 0 }}>
        <Text style={st.label}>{label}</Text>
        {hint ? <Text style={st.hint}>{hint}</Text> : null}
      </View>
      {right}
    </View>
  );
}

/** 줄 오른쪽의 '지금 값 ›': 누르면 바텀시트가 열린다 */
export function PickValue({ value, onPress, label, disabled }: { value: string; onPress: () => void; label: string; disabled?: boolean }) {
  return (
    <Pressable onPress={onPress} disabled={disabled} accessibilityRole="button" accessibilityLabel={`${label} 바꾸기, 지금 ${value}`} hitSlop={8}
      style={({ pressed }) => [st.pick, pressed && s.pressed, disabled && { opacity: 0.4 }]}>
      <Text numberOfLines={1} style={st.pickText}>{value}</Text>
      <Icon name="chevron-forward" size={18} color={C.ink3} />
    </Pressable>
  );
}

/** ④ 같은 결과물로 하는 다른 일: 아이콘 위·글자 아래, 테두리 없음. 칸은 똑같이 나눈다 */
export function ActionRow({ children }: { children: ReactNode }) {
  return <View style={st.acts}>{children}</View>;
}
export function ActionCell({ icon, label, onPress, disabled, a11y }: { icon: IconName; label: string; onPress: () => void; disabled?: boolean; a11y?: string }) {
  return (
    <Pressable onPress={onPress} disabled={disabled} accessibilityRole="button" accessibilityLabel={a11y ?? label}
      style={({ pressed }) => [st.act, pressed && { backgroundColor: C.sunk }, disabled && { opacity: 0.35 }]}>
      <Icon name={icon} size={24} color={C.ink} />
      <Text numberOfLines={1} style={st.actText}>{label}</Text>
    </Pressable>
  );
}

/** 바텀시트에서 하나 고르기: 항목마다 이름과 한 줄 설명, 고른 것은 동그라미가 찬다. 딤을 눌러도, X로도 닫힌다 */
export type SheetItem = { key: string; name: string; note?: string };
export function PickSheet({ open, title, items, value, onPick, onClose }: { open: boolean; title: string; items: SheetItem[]; value: string; onPick: (key: string) => void; onClose: () => void }) {
  // 어둠은 제자리에서 짙어지고 떠 있는 카드만 올라온다(FloatSheet, 장효준 11-22). 목록이 길면 카드 안에서 스크롤
  return (
    <FloatSheet open={open} onClose={onClose}>
      <View style={st.sheet}>
        <View style={st.handle} />
        <View style={st.sheetHead}>
          <Text style={st.sheetTitle}>{title}</Text>
          <Pressable onPress={onClose} hitSlop={10} accessibilityRole="button" accessibilityLabel="닫기" style={({ pressed }) => [st.close, pressed && s.pressed]}>
            <Icon name="close" size={24} color={C.ink2} />
          </Pressable>
        </View>
        <ScrollView style={{ maxHeight: 460 }} accessibilityRole="radiogroup">
          {items.map((it) => {
            const on = it.key === value;
            return (
              <Pressable key={it.key} onPress={() => onPick(it.key)} accessibilityRole="radio" accessibilityState={{ selected: on }} aria-selected={on}
                style={({ pressed }) => [st.item, pressed && s.pressed]}>
                <View style={[st.radio, on && st.radioOn]}>{on ? <View style={st.radioDot} /> : null}</View>
                <View style={{ flex: 1 }}>
                  <Text style={[st.itemName, on && { fontFamily: FONT.bold }]}>{it.name}</Text>
                  {it.note ? <Text style={st.hint}>{it.note}</Text> : null}
                </View>
              </Pressable>
            );
          })}
        </ScrollView>
      </View>
    </FloatSheet>
  );
}

const st = StyleSheet.create({
  secTitle: { fontSize: 13, lineHeight: 18, fontFamily: FONT.bold, color: C.ink3, marginBottom: 2 },
  row: { flexDirection: "row", alignItems: "center", gap: 12, minHeight: 60, paddingVertical: 6 },
  label: { fontSize: 16, lineHeight: 22, fontFamily: FONT.regular, color: C.ink },
  hint: { fontSize: 13, lineHeight: 18, fontFamily: FONT.regular, color: C.ink3, marginTop: 1 },
  pick: { flexDirection: "row", alignItems: "center", gap: 2, minHeight: 44, paddingLeft: 12, maxWidth: 200 },
  pickText: { fontSize: 15, lineHeight: 20, fontFamily: FONT.bold, color: C.ink2, flexShrink: 1 },
  acts: { flexDirection: "row", gap: 4, marginTop: 14 },
  act: { flex: 1, minHeight: 68, borderRadius: 14, alignItems: "center", justifyContent: "center", gap: 7, paddingHorizontal: 2 },
  actText: { fontSize: 13, lineHeight: 16, fontFamily: FONT.bold, color: C.ink2 },
  sheet: { paddingTop: 8, paddingHorizontal: 20, paddingBottom: 14 },
  handle: { alignSelf: "center", width: 40, height: 4, borderRadius: 2, backgroundColor: C.line, marginBottom: 8 },
  sheetHead: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: 4 },
  sheetTitle: { fontSize: 18, lineHeight: 24, fontFamily: FONT.bold, color: C.ink },
  close: { width: 44, height: 44, alignItems: "center", justifyContent: "center", marginRight: -10 },
  item: { flexDirection: "row", alignItems: "center", gap: 12, minHeight: 60, paddingVertical: 6 },
  itemName: { fontSize: 16, lineHeight: 22, fontFamily: FONT.regular, color: C.ink },
  radio: { width: 22, height: 22, borderRadius: 11, borderWidth: 2, borderColor: "#cdbdb0", alignItems: "center", justifyContent: "center" },
  radioOn: { borderColor: C.brand },
  radioDot: { width: 12, height: 12, borderRadius: 6, backgroundColor: C.brand },
});

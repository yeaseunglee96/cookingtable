// 회전 카드의 두 겹 화면 (S15P31E109-983, v3 시안): 가운데 카드를 누르면 여는 '크게 보기'(블로그 전체 글)와, 스타일 전부를 한 화면에 펼치는 '전체 보기'.
// 크게 보기 안에서는 세로 스크롤 하나만 있고, 좌우로 크게 밀면(가로가 세로보다 두 배 이상, 60px 넘게) 앞뒤 스타일로 바뀐다 — 뒤의 회전 카드도 같은 값을 따라간다.
import { useRef, type ReactNode } from "react";
import { Modal, PanResponder, Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { C, FONT, s } from "../lib/theme";
import type { SwipeItem } from "./SwipeCards";
import { Icon } from "./ui";

export function Reader<K extends string>({ open, items, value, onPick, onClose, children }: {
  open: boolean; items: readonly SwipeItem<K>[]; value: K; onPick: (key: K) => void; onClose: () => void; children: ReactNode;
}) {
  const at = Math.max(0, items.findIndex((it) => it.key === value));
  const scroll = useRef<{ scrollTo: (o: { y: number; animated?: boolean }) => void } | null>(null);
  const move = (d: number) => {
    const i = at + d;
    if (i < 0 || i >= items.length) return;
    onPick(items[i].key);
    scroll.current?.scrollTo({ y: 0, animated: false });
  };
  const moveRef = useRef(move);
  moveRef.current = move;
  const pan = useRef(PanResponder.create({
    onMoveShouldSetPanResponderCapture: (_, g) => Math.abs(g.dx) > 24 && Math.abs(g.dx) > Math.abs(g.dy) * 2,
    onPanResponderRelease: (_, g) => { if (g.dx < -60) moveRef.current(1); else if (g.dx > 60) moveRef.current(-1); },
    onPanResponderTerminationRequest: () => true,
  })).current;
  return (
    <Modal visible={open} animationType="slide" onRequestClose={onClose} presentationStyle="fullScreen">
      <SafeAreaView style={s.screen} edges={["top", "bottom"]}>
        <View style={st.bar}>
          <Pressable onPress={onClose} hitSlop={8} accessibilityRole="button" accessibilityLabel="닫기" style={({ pressed }) => [st.icon, pressed && s.pressed]}>
            <Icon name="arrow-back" size={24} color={C.ink} />
          </Pressable>
          <Text style={st.title} numberOfLines={1}>{items[at]?.label}</Text>
          <Pressable onPress={() => move(-1)} disabled={at === 0} hitSlop={6} accessibilityRole="button" accessibilityLabel="앞 스타일" style={({ pressed }) => [st.icon, pressed && s.pressed, at === 0 && { opacity: 0.3 }]}>
            <Icon name="chevron-back" size={22} color={C.ink2} />
          </Pressable>
          <Text style={st.count}>{at + 1} / {items.length}</Text>
          <Pressable onPress={() => move(1)} disabled={at === items.length - 1} hitSlop={6} accessibilityRole="button" accessibilityLabel="다음 스타일" style={({ pressed }) => [st.icon, pressed && s.pressed, at === items.length - 1 && { opacity: 0.3 }]}>
            <Icon name="chevron-forward" size={22} color={C.ink2} />
          </Pressable>
        </View>
        <View style={{ flex: 1 }} {...pan.panHandlers}>
          <ScrollView ref={scroll as never} contentContainerStyle={{ padding: 12, paddingBottom: 32 }}>{children}</ScrollView>
        </View>
        <Text style={st.foot}>위아래로 글 읽기 · 좌우로 밀면 다른 스타일</Text>
      </SafeAreaView>
    </Modal>
  );
}

/** 전체 보기: 스타일을 3열로 작게 펼친다. 하나를 누르면 닫히며 그 스타일이 골라진다 */
export function StyleGrid<K extends string>({ open, title, items, value, onPick, onClose, renderThumb, tall }: {
  open: boolean; title: string; items: readonly SwipeItem<K>[]; value: K; onPick: (key: K) => void; onClose: () => void;
  renderThumb: (key: K, width: number) => ReactNode; tall?: boolean;
}) {
  const { width } = useWindowDimensions();
  const cell = Math.floor((Math.min(width, 520) - 40 - 20) / 3);
  return (
    <Modal visible={open} animationType="fade" onRequestClose={onClose} presentationStyle="fullScreen">
      <SafeAreaView style={s.screen} edges={["top", "bottom"]}>
        <View style={st.gridHead}>
          <Text style={st.gridTitle}>{title}</Text>
          <Pressable onPress={onClose} hitSlop={8} accessibilityRole="button" accessibilityLabel="닫기" style={({ pressed }) => [st.close, pressed && s.pressed]}>
            <Text style={st.closeText}>닫기</Text>
          </Pressable>
        </View>
        <ScrollView contentContainerStyle={st.grid}>
          {items.map(({ key, label }) => {
            const on = key === value;
            return (
              <Pressable key={key} onPress={() => { onPick(key); onClose(); }} accessibilityRole="radio" accessibilityState={{ selected: on }} accessibilityLabel={label}
                style={({ pressed }) => [{ width: cell }, pressed && s.pressedCard]}>
                <View style={[st.thumb, { height: tall ? Math.round(cell * 16 / 9) : Math.round(cell * 1.2) }, on && st.thumbOn]} pointerEvents="none">{renderThumb(key, cell - 4)}</View>
                <Text numberOfLines={1} style={[st.thumbLabel, on && { color: C.brandInk }]}>{label}</Text>
              </Pressable>
            );
          })}
        </ScrollView>
      </SafeAreaView>
    </Modal>
  );
}

const st = StyleSheet.create({
  bar: { flexDirection: "row", alignItems: "center", gap: 2, minHeight: 56, paddingHorizontal: 8, borderBottomWidth: 1, borderBottomColor: C.line },
  icon: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  title: { flex: 1, fontSize: 17, lineHeight: 22, fontFamily: FONT.bold, color: C.ink },
  count: { fontSize: 13, lineHeight: 18, fontFamily: FONT.bold, color: C.ink3, minWidth: 40, textAlign: "center" },
  foot: { textAlign: "center", fontSize: 13, lineHeight: 18, color: C.ink3, fontFamily: FONT.regular, paddingVertical: 8 },
  gridHead: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: 20, paddingVertical: 10 },
  gridTitle: { fontSize: 18, lineHeight: 24, fontFamily: FONT.bold, color: C.ink },
  close: { height: 40, paddingHorizontal: 14, borderRadius: 10, borderWidth: 1, borderColor: C.line, backgroundColor: C.card, justifyContent: "center" },
  closeText: { fontSize: 14, fontFamily: FONT.bold, color: C.ink },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 10, paddingHorizontal: 20, paddingBottom: 32, maxWidth: 520, alignSelf: "center", width: "100%" },
  thumb: { borderRadius: 12, borderWidth: 2, borderColor: C.line, backgroundColor: C.card, overflow: "hidden" },
  thumbOn: { borderColor: C.brand },
  thumbLabel: { fontSize: 12, lineHeight: 16, fontFamily: FONT.bold, color: C.ink2, textAlign: "center", marginTop: 5 },
});

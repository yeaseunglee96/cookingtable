// A plain bottom sheet with a title and an X (same look as RemindSheet). Backdrop tap, the X and the Android back
// button close it. Used by 기록장 (S15P31E109-434): a day's records, jumping to a month, a record's menu and renaming.
import type { ReactNode } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { C, s } from "../lib/theme";
import { FloatSheet } from "./FloatSheet";
import { Icon } from "./ui";

export function Sheet({ open, title, onClose, children }: { open: boolean; title: string; onClose: () => void; children: ReactNode }) {
  // S15P31E109-983 후속: the dim fades in place and only the floating card rises (FloatSheet). -510: the card keeps above the navigation bar;
  // -887/-893: with `keyboard` the card follows the keyboard frame by frame
  return (
    <FloatSheet open={open} onClose={onClose} keyboard>
        <View style={st.sheet}>
          <View style={st.handle} />
          <View style={[s.row, { justifyContent: "space-between" }]}>
            <Text style={s.h2} numberOfLines={1}>{title}</Text>
            <Pressable onPress={onClose} accessibilityRole="button" accessibilityLabel="닫기" hitSlop={8} style={({ pressed }) => [st.close, pressed && s.pressed]}><Icon name="close" size={22} /></Pressable>
          </View>
          <ScrollView style={{ maxHeight: 460 }} contentContainerStyle={{ gap: 12 }} keyboardShouldPersistTaps="handled">{children}</ScrollView>
        </View>
    </FloatSheet>
  );
}

const st = StyleSheet.create({
  sheet: { padding: 20, paddingTop: 16, gap: 12 },
  handle: { alignSelf: "center", width: 40, height: 4, borderRadius: 2, backgroundColor: C.line, marginTop: -8 },
  close: { width: 44, height: 44, alignItems: "center", justifyContent: "center", marginRight: -10 },
});

// A short line with one button at the bottom of the result screen: "4단계를 고쳤어요 · 되돌리기" (S15P31E109-760). The shared toast
// (components/ui.tsx) cannot be pressed, so this one is the screen's own. It leaves by itself after a few seconds, and the screen takes it
// away at once when the steps change in another way (a new edit, an undo), because its button would then undo something else.
import { useEffect } from "react";
import { Platform, Pressable, StyleSheet, Text, View } from "react-native";
import { C, FONT } from "../lib/theme";
import { Icon } from "./ui";

export function UndoBar({ text, label, onPress, onHide, ms = 7000 }: { text: string; label: string; onPress: () => void; onHide: () => void; ms?: number }) {
  useEffect(() => {
    const t = setTimeout(onHide, ms);
    return () => clearTimeout(t);
  }, [text, ms]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <View pointerEvents="box-none" style={st.wrap}>
      <View style={st.bar} accessibilityRole="alert" accessibilityLiveRegion="polite">
        <Icon name="checkmark-circle" size={20} color="#7fd6a8" />
        <Text style={st.text} numberOfLines={2}>{text}</Text>
        <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={label} hitSlop={8} style={({ pressed }) => [st.btn, pressed && { opacity: 0.6 }]}>
          <Icon name="arrow-undo" size={18} color="#ffb08a" />
          <Text style={st.btnText}>{label}</Text>
        </Pressable>
      </View>
    </View>
  );
}

const st = StyleSheet.create({
  wrap: { position: "absolute", left: 12, right: 12, bottom: 12, alignItems: "center", ...(Platform.OS === "web" ? { zIndex: 5 } : { elevation: 6 }) },
  bar: { width: "100%", maxWidth: 480, flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 10, paddingLeft: 16, paddingRight: 8, borderRadius: 16, backgroundColor: "rgba(43,29,20,0.96)" },
  text: { flex: 1, fontSize: 15, lineHeight: 20, fontFamily: FONT.bold, color: "#fff" },
  btn: { flexDirection: "row", alignItems: "center", gap: 4, minHeight: 44, paddingHorizontal: 10, justifyContent: "center" },
  btnText: { fontSize: 15, fontFamily: FONT.bold, color: "#ffb08a" },
});

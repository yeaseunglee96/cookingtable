// 단계마다 움직이는 그림 (S15P31E109-792). A person waiting a minute or more should see what is happening now, not one spinner for every stage.
// Each stage has its own small loop drawn from the app's icons and colours. With 동작 줄이기 on, the picture stands still.
import { useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Animated, Easing, StyleSheet, View } from "react-native";
import { dotLayout } from "../lib/stagedots";
import { Icon } from "./ui";
import { C } from "../lib/theme";

// S15P31E109-895: "warn" is a stopped analysis (failed, or not a cooking video): a still alert sign, not the green check of "done" and not a loop
export type ArtKind = "check" | "upload" | "read" | "photos" | "queue" | "save" | "done" | "warn";

const ICON: Record<ArtKind, Parameters<typeof Icon>[0]["name"]> = {
  check: "film-outline", upload: "cloud-upload-outline", read: "sparkles-outline", photos: "images-outline",
  queue: "hourglass-outline", save: "save-outline", done: "checkmark-circle", warn: "alert-circle",
};

function useReduceMotion() {
  const [reduce, setReduce] = useState(false);
  useEffect(() => {
    AccessibilityInfo.isReduceMotionEnabled().then(setReduce, () => {});
    const sub = AccessibilityInfo.addEventListener?.("reduceMotionChanged", setReduce);
    return () => sub?.remove?.();
  }, []);
  return reduce;
}

// linear: the upload dots share one clock shifted by a third each, and an eased clock made their turns come at uneven times (S15P31E109-938)
function useLoop(ms: number, on: boolean, linear = false) {
  const v = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    v.setValue(0);
    if (!on) return;
    const a = Animated.loop(Animated.timing(v, { toValue: 1, duration: ms, easing: linear ? Easing.linear : Easing.inOut(Easing.quad), useNativeDriver: true }));
    a.start();
    return () => a.stop();
  }, [ms, on, linear, v]);
  return v;
}

export function StageArt({ kind, size = 132 }: { kind: ArtKind; size?: number }) {
  const reduce = useReduceMotion();
  const moving = !reduce && kind !== "done" && kind !== "warn";
  const t = useLoop(kind === "read" ? 2400 : kind === "queue" ? 2000 : 1600, moving, kind === "upload");
  const inner = size * 0.62;
  const icon = <Icon name={ICON[kind]} size={size * 0.36} color={kind === "done" ? C.green : C.brand} />;

  let art: React.ReactNode = icon;
  if (kind === "check") {
    // a scan line passes over the film, left to right
    const x = t.interpolate({ inputRange: [0, 1], outputRange: [-inner / 2, inner / 2] });
    art = <View style={[st.frame, { width: inner, height: inner * 0.72 }]}>{icon}
      <Animated.View style={[st.scan, { height: inner * 0.72, transform: [{ translateX: x }] }]} /></View>;
  } else if (kind === "upload") {
    // three dots under the cloud light up one after another, left to right (S15P31E109-938: same cells, one line)
    const d = dotLayout(size);
    art = <View style={{ alignItems: "center" }}>{icon}<View style={[st.dots, { height: d.height }]}>
      {[0, 1, 2].map((i) => {
        const p = Animated.modulo(Animated.add(t, (2 - i) / 3), 1);
        return <View key={i} style={[st.cell, { width: d.cell, height: d.height }]}>
          <Animated.View style={[st.dot, { width: d.dot, height: d.dot, borderRadius: d.dot / 2, opacity: moving ? p.interpolate({ inputRange: [0, 0.33, 0.66, 1], outputRange: [0.25, 1, 0.25, 0.25] }) : 1,
            transform: [{ scale: moving ? p.interpolate({ inputRange: [0, 0.33, 0.66, 1], outputRange: [0.85, 1, 0.85, 0.85] }) : 1 }] }]} />
        </View>;
      })}</View></View>;
  } else if (kind === "read") {
    // the AI sparkle pulses while step cards appear one by one
    const pulse = t.interpolate({ inputRange: [0, 0.5, 1], outputRange: [0.9, 1.12, 0.9] });
    art = <View style={{ alignItems: "center", gap: 8 }}>
      <Animated.View style={{ transform: [{ scale: pulse }] }}>{icon}</Animated.View>
      <View style={st.row}>{[0, 1, 2].map((i) => (
        <Animated.View key={i} style={[st.card, { width: Math.round(size * 0.16), height: Math.round(size * 0.12),   // S15P31E109-938: whole pixels, so the three cards stand the same height on the small home card
          opacity: t.interpolate({ inputRange: [0, (i + 1) / 4, (i + 1.3) / 4, 1], outputRange: [0.15, 0.15, 1, 1], extrapolate: "clamp" }) }]} />
      ))}</View></View>;
  } else if (kind === "photos") {
    // a camera flash over the photos
    const flash = t.interpolate({ inputRange: [0, 0.1, 0.3, 1], outputRange: [0, 0.85, 0, 0] });
    art = <View>{icon}<Animated.View style={[StyleSheet.absoluteFill, st.flash, { opacity: flash }]} /></View>;
  } else if (kind === "queue" || kind === "save") {
    const turn = t.interpolate({ inputRange: [0, 1], outputRange: ["0deg", "180deg"] });
    art = <Animated.View style={{ transform: [{ rotate: kind === "queue" ? turn : "0deg" }], opacity: kind === "save" ? t.interpolate({ inputRange: [0, 0.5, 1], outputRange: [1, 0.5, 1] }) : 1 }}>{icon}</Animated.View>;
  }
  // a soft ring that breathes behind every moving picture
  const ring = t.interpolate({ inputRange: [0, 0.5, 1], outputRange: [1, 1.06, 1] });
  return (
    <View style={{ width: size, height: size, alignItems: "center", justifyContent: "center" }} accessible={false} importantForAccessibility="no-hide-descendants">
      <Animated.View style={[StyleSheet.absoluteFill, st.ring, { borderRadius: size / 2, backgroundColor: kind === "done" ? C.greenSoft : C.brandSoft, transform: [{ scale: moving ? ring : 1 }] }]} />
      {art}
    </View>
  );
}

const st = StyleSheet.create({
  ring: {},
  frame: { borderRadius: 10, borderWidth: 2, borderColor: C.brand, alignItems: "center", justifyContent: "center", overflow: "hidden", backgroundColor: C.card },
  scan: { position: "absolute", width: 3, backgroundColor: C.brand, opacity: 0.55 },
  row: { flexDirection: "row", gap: 6, alignItems: "center", justifyContent: "center" },
  dots: { flexDirection: "row", alignItems: "center", justifyContent: "center" },
  cell: { alignItems: "center", justifyContent: "center" },
  dot: { backgroundColor: C.brand },
  card: { borderRadius: 4, backgroundColor: C.brand },
  flash: { backgroundColor: "#fff", borderRadius: 999 },
});

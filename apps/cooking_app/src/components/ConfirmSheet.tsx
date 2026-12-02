// Confirm sheet (진미리, S15P31E109-348): replaces window.confirm / Alert.alert for "are you sure?" questions.
// It rises from the bottom while the screen behind dims, then the icon, title, text and buttons settle in one after
// another, so the eye follows where it came from. Closing runs the same path back down. Leave by tapping outside,
// the back key / Esc, dragging the sheet down, or 닫기. With "reduce motion" on it simply appears.
//   const [sheet, ask] = useConfirmSheet();   …   {sheet}   …   if (await ask({ title: "지울까요?", confirm: "지우기" })) …
// A question with three answers (S15P31E109-891) gives `extra`, a middle button, and reads the answer with choose:
//   const [sheet, , choose] = useConfirmSheet();   …   await choose({ title: "…", confirm: "저장", extra: "버리기", cancel: "계속" })   // "confirm" | "extra" | "cancel" | "dismiss"
import * as Haptics from "expo-haptics";
import { type ReactElement, useCallback, useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Animated, Easing, Modal, PanResponder, Platform, Pressable, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { C } from "../lib/theme";
import { Icon, type IconName } from "./ui";

export type ConfirmAsk = {
  title: string;
  body?: string;
  confirm: string;
  cancel?: string;
  // S15P31E109-891: an optional middle choice (an outlined button between the main one and the plain one), for questions with three
  // answers: 따라 찍기 asks 저장하고 단계 나누기 / 버리기 / 계속 찍기. Without it the sheet is the two-button sheet it always was.
  extra?: string;
  extraTone?: "danger" | "brand";   // default: the tone of the sheet
  icon?: IconName;
  // danger: deleting things that cannot come back; brand: everything else (logout keeps the records)
  tone?: "danger" | "brand";
};

const TONE = {
  danger: { ink: "#c8443a", soft: "#fbe9e7" },
  brand: { ink: C.brand, soft: C.brandSoft },
};
const native = Platform.OS !== "web";
const PARTS = 4;   // icon, title, body, buttons

// how the sheet closed: the main button, the second button, or away (backdrop, drag down, Android back)
export type ConfirmAnswer = "confirm" | "cancel" | "dismiss";
// S15P31E109-891: a question with an `extra` button can also be answered by it. The type follows the question, so the callers that never
// give an `extra` still get the three answers they handle (and cannot be handed "extra").
export type ConfirmChoice = ConfirmAnswer | "extra";
export type Choose = {
  (q: ConfirmAsk & { extra: string }): Promise<ConfirmChoice>;
  (q: ConfirmAsk): Promise<ConfirmAnswer>;
};

// ask() answers true only for the main button (an `extra` answer is a no there)
export function useConfirmSheet(): [ReactElement | null, (q: ConfirmAsk) => Promise<boolean>, Choose] {
  const [q, setQ] = useState<ConfirmAsk | null>(null);
  const done = useRef<((a: ConfirmChoice) => void) | null>(null);
  // -510: a question whose "no" is remembered (학습 동의) must tell "no" apart from closing it without answering
  const choose = useCallback((next: ConfirmAsk) => new Promise<ConfirmChoice>((resolve) => {
    done.current?.("dismiss");   // a second question replaces an unanswered first one
    done.current = resolve;
    setQ(next);
  }), []);
  const ask = useCallback((next: ConfirmAsk) => choose(next).then((a) => a === "confirm"), [choose]);
  const finish = useCallback((a: ConfirmChoice) => { const d = done.current; done.current = null; setQ(null); d?.(a); }, []);
  return [q ? <Sheet key={q.title} q={q} onDone={finish} /> : null, ask, choose as Choose];
}

function Sheet({ q, onDone }: { q: ConfirmAsk; onDone: (a: ConfirmChoice) => void }) {
  const insets = useSafeAreaInsets();
  const tone = TONE[q.tone ?? "danger"];
  const extraTone = TONE[q.extraTone ?? q.tone ?? "danger"];
  const open = useRef(new Animated.Value(0)).current;   // 0 = below the screen, 1 = in place
  const drag = useRef(new Animated.Value(0)).current;   // finger offset while dragging down
  const parts = useRef([...Array(PARTS)].map(() => new Animated.Value(0))).current;
  const closing = useRef(false);
  const still = useRef(false);
  // -510 (phone check): the second of two quick taps on 저장 landed on the backdrop of the sheet the first tap had
  // just opened and closed it before it could be read. Taps outside the sheet count only after it has settled.
  const shownAt = useRef(Date.now());

  useEffect(() => {
    let alive = true;
    AccessibilityInfo.isReduceMotionEnabled().catch(() => false).then((reduce) => {
      if (!alive) return;
      still.current = reduce;
      if (reduce) { open.setValue(1); parts.forEach((p) => p.setValue(1)); return; }
      if (native) Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(() => {});
      Animated.parallel([
        Animated.spring(open, { toValue: 1, damping: 22, stiffness: 260, mass: 0.9, useNativeDriver: native }),
        // content starts a beat after the sheet so it settles into a sheet that is already there
        Animated.sequence([Animated.delay(70), Animated.stagger(55, parts.map((p) =>
          Animated.timing(p, { toValue: 1, duration: 260, easing: Easing.out(Easing.cubic), useNativeDriver: native })))]),
      ]).start();
    });
    return () => { alive = false; };
  }, [open, parts]);

  const close = useCallback((a: ConfirmChoice) => {
    if (closing.current) return;
    if (a === "dismiss" && Date.now() - shownAt.current < 600) return;
    closing.current = true;
    if (still.current) { onDone(a); return; }
    // leave faster than it came: a dismissal should never make the person wait
    Animated.parallel([
      Animated.timing(open, { toValue: 0, duration: 190, easing: Easing.in(Easing.cubic), useNativeDriver: native }),
      ...parts.map((p) => Animated.timing(p, { toValue: 0, duration: 120, useNativeDriver: native })),
    ]).start(() => onDone(a));
  }, [open, parts, onDone]);

  const pan = useRef(PanResponder.create({
    onMoveShouldSetPanResponder: (_, g) => g.dy > 6 && Math.abs(g.dy) > Math.abs(g.dx),
    onPanResponderMove: (_, g) => drag.setValue(Math.max(0, g.dy)),
    onPanResponderRelease: (_, g) => {
      if (g.dy > 90 || g.vy > 0.9) close("dismiss");
      else Animated.spring(drag, { toValue: 0, damping: 20, stiffness: 300, useNativeDriver: native }).start();
    },
  })).current;

  const rise = open.interpolate({ inputRange: [0, 1], outputRange: [420, 0] });
  const settle = (p: Animated.Value) => ({
    opacity: p,
    transform: [{ translateY: p.interpolate({ inputRange: [0, 1], outputRange: [10, 0] }) }],
  });

  return (
    <Modal transparent visible animationType="none" statusBarTranslucent onRequestClose={() => close("dismiss")}>
      <Animated.View style={[st.dim, { opacity: open }]}>
        <Pressable style={StyleSheet.absoluteFill} onPress={() => close("dismiss")} accessibilityLabel={q.cancel ?? "닫기"} />
      </Animated.View>
      <View style={st.wrap} pointerEvents="box-none">
        <Animated.View {...pan.panHandlers} accessibilityViewIsModal accessibilityRole="alert"
          style={[st.sheet, { marginBottom: Math.max(insets.bottom, 10), transform: [{ translateY: Animated.add(rise, drag) }] }]}>
          <View style={st.grip} />
          <Animated.View style={[st.badge, { backgroundColor: tone.soft, opacity: parts[0],
            transform: [{ scale: parts[0].interpolate({ inputRange: [0, 1], outputRange: [0.7, 1] }) }] }]}>
            <Icon name={q.icon ?? "trash-outline"} size={26} color={tone.ink} />
          </Animated.View>
          <Animated.Text style={[st.title, settle(parts[1])]}>{q.title}</Animated.Text>
          {q.body ? <Animated.Text style={[st.body, settle(parts[2])]}>{q.body}</Animated.Text> : null}
          <Animated.View style={[st.actions, settle(parts[3])]}>
            <Pressable accessibilityRole="button" onPress={() => close("confirm")}
              style={({ pressed }) => [st.go, { backgroundColor: tone.ink }, pressed && st.pressed]}>
              <Text style={st.goText}>{q.confirm}</Text>
            </Pressable>
            {q.extra ? (
              <Pressable accessibilityRole="button" onPress={() => close("extra")}
                style={({ pressed }) => [st.alt, { borderColor: extraTone.ink }, pressed && st.pressed]}>
                <Text style={[st.altText, { color: extraTone.ink }]}>{q.extra}</Text>
              </Pressable>
            ) : null}
            <Pressable accessibilityRole="button" onPress={() => close("cancel")} hitSlop={8}
              style={({ pressed }) => [st.stay, pressed && st.pressed]}>
              <Text style={st.stayText}>{q.cancel ?? "닫기"}</Text>
            </Pressable>
          </Animated.View>
        </Animated.View>
      </View>
    </Modal>
  );
}

const st = StyleSheet.create({
  dim: { position: "absolute", top: 0, right: 0, bottom: 0, left: 0, backgroundColor: "rgba(43,29,20,0.38)" },
  wrap: { flex: 1, justifyContent: "flex-end", alignItems: "center", paddingHorizontal: 10 },
  sheet: {
    width: "100%", maxWidth: 480, backgroundColor: C.card, borderRadius: 28, paddingHorizontal: 24, paddingTop: 10, paddingBottom: 14,
    alignItems: "center", gap: 10,
    shadowColor: "#2b1d14", shadowOpacity: 0.16, shadowRadius: 24, shadowOffset: { width: 0, height: 8 }, elevation: 12,
  },
  grip: { width: 36, height: 4, borderRadius: 2, backgroundColor: C.line, marginBottom: 12 },
  badge: { width: 56, height: 56, borderRadius: 28, alignItems: "center", justifyContent: "center", marginBottom: 2 },
  title: { fontSize: 19, fontWeight: "700", color: C.ink, letterSpacing: -0.4, textAlign: "center" },
  body: { fontSize: 14, lineHeight: 21, color: C.ink2, textAlign: "center", paddingHorizontal: 6 },
  actions: { alignSelf: "stretch", marginTop: 10, gap: 2 },
  go: { height: 52, borderRadius: 14, alignItems: "center", justifyContent: "center" },
  goText: { color: "#fff", fontSize: 16, fontWeight: "700" },
  // the optional middle button: outlined, 48 px tall (the smallest touch target the app uses)
  alt: { height: 48, borderRadius: 14, borderWidth: 1.5, alignItems: "center", justifyContent: "center", marginTop: 8, marginBottom: 2 },
  altText: { fontSize: 16, fontWeight: "700" },
  stay: { height: 46, alignItems: "center", justifyContent: "center" },
  stayText: { color: C.ink2, fontSize: 15, fontWeight: "600" },
  pressed: { transform: [{ scale: 0.98 }], opacity: 0.92 },
});

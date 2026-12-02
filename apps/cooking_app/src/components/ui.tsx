// Small shared pieces: logo, buttons, chips, section headers.
import { Ionicons } from "@expo/vector-icons";
import type { ComponentProps, ReactNode } from "react";
import { useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Alert, Animated, Easing, Platform, Pressable, StyleSheet, Switch, Text, View, type ImageStyle, type StyleProp, type ViewStyle } from "react-native";
import { Image } from "expo-image";
import { useSegments } from "expo-router";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import Svg, { Defs, Ellipse, LinearGradient, Path, RadialGradient, Stop } from "react-native-svg";
import { C, FONT, s } from "../lib/theme";

// Korean line breaks (진미리, S15P31E109-350). Break between words, never inside one (word-break: keep-all, the usual
// rule for Korean on the web), and keep a lone word such as "요" off the last line (text-wrap: pretty; headings balance).
// React Native Web leaves word-break unset on Text, so one stylesheet here covers every web screen.
if (Platform.OS === "web" && typeof document !== "undefined" && !document.getElementById("recipick-ko-wrap")) {
  const css = document.createElement("style");
  css.id = "recipick-ko-wrap";
  // -378: a mouse click left the browser's black focus box on tabs and buttons; keep a visible orange ring for keyboard
  // users only (:focus-visible), following the element's own rounded corners
  css.textContent = "body{word-break:keep-all;overflow-wrap:break-word;text-wrap:pretty}[role=heading]{text-wrap:balance}"
    + "a:focus:not(:focus-visible),[role=button]:focus:not(:focus-visible),[role=tab]:focus:not(:focus-visible),[tabindex]:focus:not(:focus-visible){outline:none}"
    + "a:focus-visible,[role=button]:focus-visible,[role=tab]:focus-visible{outline:2px solid #c9440d;outline-offset:2px}";
  document.head.appendChild(css);
}

export type IconName = ComponentProps<typeof Ionicons>["name"];
export const Icon = ({ name, size = 20, color = C.ink }: { name: IconName; size?: number; color?: string }) => <Ionicons name={name} size={size} color={color} accessible={false} accessibilityElementsHidden importantForAccessibility="no-hide-descendants" aria-hidden />;

// 3/4-view black pan with a red inner ring and a raised red play button (same drawing as the app icon)
export function Logo({ size = 34 }: { size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 96 96">
      <Defs>
        <LinearGradient id="w" x1="0" y1="0" x2="0" y2="1"><Stop offset="0" stopColor="#5a5c63" /><Stop offset="1" stopColor="#26272b" /></LinearGradient>
        <LinearGradient id="i" x1="0" y1="0" x2="0" y2="1"><Stop offset="0" stopColor="#1d1e22" /><Stop offset="1" stopColor="#34363c" /></LinearGradient>
        <LinearGradient id="g" x1="0" y1="0" x2="1" y2="1"><Stop offset="0" stopColor="#3a3a3e" /><Stop offset="1" stopColor="#0d0d0f" /></LinearGradient>
        <LinearGradient id="p" x1="0" y1="0" x2="1" y2="1"><Stop offset="0" stopColor="#f6766c" /><Stop offset="0.6" stopColor="#e2292e" /></LinearGradient>
      </Defs>
      <Path d="M60.5 57.5 L66 61.5" stroke="#6b6e75" strokeWidth={5.4} strokeLinecap="round" />
      <Path d="M66.5 61.8 L85 75.2" stroke="url(#g)" strokeWidth={8.2} strokeLinecap="round" />
      <Path d="M10 40 v7 a32 22 0 0 0 64 0 v-7z" fill="url(#w)" />
      <Ellipse cx={42} cy={40} rx={32} ry={22} fill="#5d6067" />
      <Ellipse cx={42} cy={40} rx={29.5} ry={19.8} fill="url(#i)" />
      <Ellipse cx={42} cy={40} rx={27.6} ry={18.2} fill="none" stroke="#e0302f" strokeWidth={1.5} />
      <Ellipse cx={42} cy={43.5} rx={23.5} ry={14.2} fill="#44464d" />
      <Path d="M36.6 47.6 L50.4 41.9 L50.4 44.6 L37.6 50.4 Q35.9 51 35.9 49.6z" fill="#9c1c22" />
      <Path d="M35.9 34.6 Q35.9 32.4 37.9 33.3 L50.2 40.2 Q51.9 41.3 50.2 42.2 L37.9 47.9 Q35.9 48.8 35.9 46.6z" fill="url(#p)" />
    </Svg>
  );
}

// the Recipick chef; the mood follows what just happened (happy = default, joy = success, oops/worried = problems)
const CHEF = {
  happy: require("../../assets/brand/chef-happy.png"), joy: require("../../assets/brand/chef-joy.png"),
  oops: require("../../assets/brand/chef-oops.png"), worried: require("../../assets/brand/chef-worried.png"),
};
export type Mood = keyof typeof CHEF;
// one short move when the chef appears, then still (character sheet, wireframe 22): happy breathes once,
// joy hops twice, worried shrinks back, oops shivers for a second. Skipped when the phone asks for reduced motion.
// ground: a soft shadow under the feet so the chef stands on the card instead of floating (진미리 -378);
// the shadow stays put while the chef hops. Short-limbed drawings since -430, same 300×360 canvas.
export function Chef({ mood = "happy", size = 120, style, ground }: { mood?: Mood; size?: number; style?: StyleProp<ImageStyle>; ground?: boolean }) {
  const v = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    let live = true;
    AccessibilityInfo.isReduceMotionEnabled().then((off) => {
      if (!live || off) return;
      v.setValue(0);
      const n = Platform.OS !== "web";
      const go = (to: number, ms: number) => Animated.timing(v, { toValue: to, duration: ms, easing: Easing.inOut(Easing.quad), useNativeDriver: n });
      const seq = mood === "joy" ? [go(1, 160), go(0, 160), go(1, 160), go(0, 160)]
        : mood === "oops" ? [go(1, 60), go(-1, 120), go(1, 120), go(-1, 120), go(1, 120), go(-1, 120), go(1, 120), go(0, 60)]
        : [go(1, 450), go(0, 450)];
      Animated.sequence(seq).start();
    }, () => {});
    return () => { live = false; };
  }, [mood]); // eslint-disable-line react-hooks/exhaustive-deps
  const move = mood === "joy" ? { transform: [{ translateY: v.interpolate({ inputRange: [0, 1], outputRange: [0, -size * 0.08] }) }] }
    : mood === "oops" ? { transform: [{ translateX: v.interpolate({ inputRange: [-1, 1], outputRange: [-size * 0.03, size * 0.03] }) }] }
    : mood === "worried" ? { transform: [{ scale: v.interpolate({ inputRange: [0, 1], outputRange: [1, 0.92] }) }] }
    : { transform: [{ scale: v.interpolate({ inputRange: [0, 1], outputRange: [1, 1.04] }) }] };
  const img = <Animated.Image source={CHEF[mood]} style={[{ width: size, height: size * 1.2 }, move, style]} resizeMode="contain" accessibilityIgnoresInvertColors />;
  if (!ground) return img;
  return (
    <View style={{ alignItems: "center" }}>
      {/* a soft radial shadow that fades to nothing at its edges (a flat ellipse read as a grey slab) */}
      <Svg width={size * 0.8} height={size * 0.16} style={{ position: "absolute", bottom: -size * 0.03 }} pointerEvents="none">
        <Defs>
          <RadialGradient id="chefGround" cx="50%" cy="50%" rx="50%" ry="50%">
            <Stop offset="0" stopColor="#2b1d14" stopOpacity="0.20" />
            <Stop offset="0.6" stopColor="#2b1d14" stopOpacity="0.08" />
            <Stop offset="1" stopColor="#2b1d14" stopOpacity="0" />
          </RadialGradient>
        </Defs>
        <Ellipse cx={size * 0.4} cy={size * 0.08} rx={size * 0.4} ry={size * 0.08} fill="url(#chefGround)" />
      </Svg>
      {img}
    </View>
  );
}
// S15P31E109-916: the still brand pictures are drawn by expo-image like every other picture; the moving chef above stays an Animated.Image
// (react-native's), because its size and movement come from Animated values
export function Wordmark({ height = 30 }: { height?: number }) {
  return <Image source={require("../../assets/brand/wordmark.png")} style={{ width: height * 3.28, height }} contentFit="contain" accessibilityLabel="쿠킹테이블" />;
}
// the confirmed logo (chef, table, 쿠킹테이블 · COOKING TABLE), cropped to its drawing so it sits centred (S15P31E109-434)
export function BrandLogo({ width = 280 }: { width?: number }) {
  return <Image source={require("../../assets/brand/logo.png")} style={{ width, height: width * 562 / 747 }} contentFit="contain" accessibilityLabel="쿠킹테이블" />;
}

// Alert.alert does nothing on the web, so a failed save looked like a dead button there.
// -383: on the web the message is a toast instead of the browser's own alert box
export function notify(title: string, msg = "") {
  if (Platform.OS === "web") toast(title, { sub: msg, tone: "error" });
  else Alert.alert(title, msg);
}

// 불러오는 중 자리 (S15P31E109-383): a pale block that breathes while server data loads, in the shape of what will come,
// so example rows are not shown first and then swapped for the real ones. Still when the phone asks for reduced motion.
export function Skeleton({ style }: { style?: StyleProp<ViewStyle> }) {
  const v = useRef(new Animated.Value(1)).current;
  useEffect(() => {
    let loop: Animated.CompositeAnimation | null = null;
    AccessibilityInfo.isReduceMotionEnabled().then((off) => {
      if (off) return;
      const n = Platform.OS !== "web";
      loop = Animated.loop(Animated.sequence([
        Animated.timing(v, { toValue: 0.45, duration: 700, easing: Easing.inOut(Easing.quad), useNativeDriver: n }),
        Animated.timing(v, { toValue: 1, duration: 700, easing: Easing.inOut(Easing.quad), useNativeDriver: n }),
      ]));
      loop.start();
    }, () => {});
    return () => loop?.stop();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return <Animated.View style={[{ backgroundColor: "#ece3da", borderRadius: 8, opacity: v }, style]} />;
}

// 토스트 (S15P31E109-383): a short "done" line that rises above the tab bar and leaves by itself, like Toss.
// "글을 복사했어요" used to appear at the very bottom of a long page, out of sight of the button that was pressed.
type ToastMsg = { text: string; sub?: string; tone: "ok" | "error"; id: number };
let showToast: ((m: ToastMsg) => void) | null = null;
export function toast(text: string, o: { sub?: string; tone?: "ok" | "error" } = {}) {
  showToast?.({ text, sub: o.sub || undefined, tone: o.tone || "ok", id: Date.now() });
}
// mounted once in the root layout; a new toast replaces the one on screen
export function ToastHost() {
  const insets = useSafeAreaInsets();
  // above the floating tab bar on tab screens. -486 (진미리, 삼성폰): elsewhere it sat 24px from the bottom, right on top
  // of the fixed bottom button (결과 확인's 레시피 카드 만들기 was hidden under it), so it now clears a bottom bar too
  const onTabs = useSegments()[0] === "(tabs)";
  const [m, setM] = useState<ToastMsg | null>(null);
  const v = useRef(new Animated.Value(0)).current;
  useEffect(() => { showToast = setM; return () => { showToast = null; }; }, []);
  useEffect(() => {
    if (!m) return;
    const n = Platform.OS !== "web";
    v.setValue(0);
    Animated.timing(v, { toValue: 1, duration: 180, easing: Easing.out(Easing.quad), useNativeDriver: n }).start();
    // error lines carry a reason to read, so they stay a little longer
    const t = setTimeout(() => Animated.timing(v, { toValue: 0, duration: 160, useNativeDriver: n }).start(() => setM(null)), m.tone === "error" ? 3200 : 2000);
    return () => clearTimeout(t);
  }, [m]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!m) return null;
  return (
    <View pointerEvents="none" style={[st.toastWrap, { bottom: insets.bottom + (onTabs ? 104 : 112) }]}>
      <Animated.View accessibilityRole="alert" accessibilityLiveRegion="polite"
        style={[st.toast, { opacity: v, transform: [{ translateY: v.interpolate({ inputRange: [0, 1], outputRange: [12, 0] }) }] }]}>
        <Icon name={m.tone === "error" ? "alert-circle" : "checkmark-circle"} size={20} color={m.tone === "error" ? "#ff9a7a" : "#7fd6a8"} />
        <View style={{ flexShrink: 1, gap: 2 }}>
          <Text style={st.toastText}>{m.text}</Text>
          {m.sub ? <Text style={st.toastSub}>{m.sub}</Text> : null}
        </View>
      </Animated.View>
    </View>
  );
}

// the scarf ▶ of the chef, used for "찍기" everywhere (wireframe v3, 진미리 10-30); dx nudges it to look centred in a box
export const Play = ({ size = 20, color = "#fff", dx = 0 }: { size?: number; color?: string; dx?: number }) => (
  <Svg width={size} height={size} viewBox="0 0 24 24"><Path d="M8 5.5c0-1.2 1.3-1.9 2.3-1.3l9 6.5c.9.6.9 1.9 0 2.6l-9 6.5c-1 .6-2.3-.1-2.3-1.3z" fill={color} transform={`translate(${dx} 0)`} /></Svg>
);

// label: what a screen reader says when it is not what is drawn (S15P31E109-799: the step edge buttons draw "−5" and say "−5초")
// iconEnd: the icon comes after the title instead of before it (S15P31E109-800: 다음 단계 ›)
type BtnProps = { title: string; onPress?: () => void; icon?: IconName | "play"; kind?: "primary" | "ghost" | "dark" | "soft"; disabled?: boolean; style?: StyleProp<ViewStyle>; small?: boolean; big?: boolean; hint?: string; label?: string; iconEnd?: boolean };
// S15P31E109-354: an icon-only button is a square with the icon in the middle (an empty label used to push it aside),
// the label stays on one line and shrinks instead of wrapping, and a fixed line height keeps it vertically centred
// big (5060 home, S15P31E109-507 D1-B): the one thing to do on the screen, 64px tall with a 21px label
export function Button({ title, onPress, icon, kind = "primary", disabled, style, small, big, hint, label, iconEnd }: BtnProps) {
  // soft: a chosen state inside a card; the one filled button on the screen stays primary (wireframe v3, S15P31E109-350)
  const fg = kind === "ghost" ? C.ink : kind === "soft" ? C.brandInk : "#fff";
  const size = small ? 16 : big ? 24 : 20;
  const iconOnly = !title;
  // -392: a second press within half a second on a full-size button is the same press (a double tap, a shaky finger) —
  // it must not save, send or open a screen twice. Small buttons are left alone: the step nudges on the result screen
  // are meant to be tapped quickly in a row. Screens that start long work also guard themselves.
  const last = useRef(0);
  const press = onPress && (() => { const now = Date.now(); if (!small && now - last.current < 500) return; last.current = now; onPress(); });
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={iconOnly ? icon : label ?? title} accessibilityHint={hint} onPress={press} disabled={disabled}
      style={({ pressed }) => [st.btn, small && st.btnSmall, big && st.btnBig, iconOnly && { width: small ? 40 : 52, paddingHorizontal: 0 }, st[kind], disabled && { opacity: 0.35 }, pressed && { transform: [{ scale: 0.98 }] }, style]}>
      {icon === "play" ? <Play size={size} color={fg} dx={iconOnly ? -0.8 : 0} /> : icon && !(iconEnd && !iconOnly) ? <Icon name={icon} size={size} color={fg} /> : null}
      {iconOnly ? null : <Text numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.85} style={[st.btnText, small && st.btnTextSmall, big && st.btnTextBig, { color: fg }]}>{title}</Text>}
      {iconEnd && icon && icon !== "play" && !iconOnly ? <Icon name={icon} size={size} color={fg} /> : null}
    </Pressable>
  );
}

// Top bar of a pushed screen: "← 화면 이름" (wireframe v3). The name says where you are; the arrow takes you back.
// S15P31E109-883 (QA 11/16: the back button on the analysis screens was small and touched the left edge of the screen): the button is at least
// 44 × 44 (it was the arrow and the name with 8 px above and below, about 38 px tall; hitSlop does nothing on the web) and the arrow is 24 px. The bar
// does not put a margin on the screen's side: the screen does, with the same 20 px as its page (분석 상태 and 내 목소리 had put the bar outside it).
export const BACK_TARGET = 44;
export function BackBar({ title, onBack, right, light }: { title: string; onBack: () => void; right?: ReactNode; light?: boolean }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", minHeight: 48 }}>
      <Pressable onPress={onBack} accessibilityRole="button" accessibilityLabel={`뒤로 · ${title}`} hitSlop={8}
        style={({ pressed }) => [{ flexDirection: "row", alignItems: "center", gap: 6, minWidth: BACK_TARGET, minHeight: BACK_TARGET, paddingVertical: 8, paddingRight: 8 }, pressed && { opacity: 0.6 }]}>
        <Icon name="arrow-back" size={24} color={light ? "#fff" : C.ink} />
        <Text style={{ fontSize: 17, fontFamily: FONT.bold, color: light ? "#fff" : C.ink, letterSpacing: -0.3 }}>{title}</Text>
      </Pressable>
      {right}
    </View>
  );
}

export function Chip({ label, on, onPress }: { label: string; on?: boolean; onPress?: () => void }) {
  return (
    // -389: aria-selected as well — the web build did not turn accessibilityState into it, so a screen reader (and the
    // dead-tap check) could not tell which chip was chosen
    <Pressable accessibilityRole="tab" accessibilityLabel={label} accessibilityState={{ selected: !!on }} aria-selected={!!on} onPress={onPress} style={({ pressed }) => [st.chip, on && st.chipOn, pressed && s.pressed]}>
      <Text numberOfLines={1} style={[st.chipText, on && { color: C.brandInk }]}>{label}</Text>
    </Pressable>
  );
}

export function Section({ title, aside, children }: { title: string; aside?: string; children?: ReactNode }) {
  return (
    <View style={{ gap: 10, marginTop: 8 }}>
      <View style={[s.row, { justifyContent: "space-between", alignItems: "baseline" }]}>
        <Text style={s.h2}>{title}</Text>
        {aside ? <Text style={s.small}>{aside}</Text> : null}
      </View>
      {children}
    </View>
  );
}

export const Tag = ({ label, tone = "sunk" }: { label: string; tone?: "sunk" | "brand" | "green" }) => (
  <Text style={[st.tag, tone === "brand" && { backgroundColor: C.brandSoft, color: C.brandInk }, tone === "green" && { backgroundColor: C.greenSoft, color: C.green }]}>{label}</Text>
);

const st = StyleSheet.create({
  btn: { height: 52, borderRadius: 14, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8, paddingHorizontal: 18 },
  // -381: 34 read as "small" in the UI book (26~31 small, 36+ ok); 40 is still compact beside a row
  btnSmall: { height: 40, borderRadius: 10, paddingHorizontal: 10, gap: 4 },
  primary: { backgroundColor: C.brand },
  // secondary buttons: white with a line — a grey fill read as disabled (UI book 9.1, -372 rule, 진미리 -378)
  ghost: { backgroundColor: C.card, borderWidth: 1, borderColor: C.line },
  dark: { backgroundColor: C.ink },
  soft: { backgroundColor: C.brandSoft },
  btnText: { fontSize: 16, lineHeight: 20, fontFamily: FONT.bold, textAlign: "center", flexShrink: 1 },
  btnTextSmall: { fontSize: 13, lineHeight: 16 },
  btnBig: { height: 64, borderRadius: 16 },
  btnTextBig: { fontSize: 21, lineHeight: 26 },
  // unselected chips: white with a line like secondary buttons; a grey fill read as disabled (-378)
  chip: { height: 36, paddingHorizontal: 15, borderRadius: 999, backgroundColor: C.card, borderWidth: 1, borderColor: C.line, justifyContent: "center" },
  // chosen chip: soft orange, not a second solid block next to the main button (wireframe v3)
  chipOn: { backgroundColor: C.brandSoft, borderWidth: 1, borderColor: C.brand },
  chipText: { fontSize: 14, lineHeight: 18, fontFamily: FONT.bold, color: C.ink2, textAlign: "center" },
  // dark pill on the cream page (Toss-style); 15px text, white at 4.5:1 or more on the ink background
  toastWrap: { position: "absolute", left: 20, right: 20, alignItems: "center" },
  toast: { maxWidth: 480, flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 13, paddingHorizontal: 18, borderRadius: 16, backgroundColor: "rgba(43,29,20,0.94)" },
  toastText: { fontSize: 15, lineHeight: 20, fontFamily: FONT.bold, color: "#fff" },
  toastSub: { fontFamily: FONT.regular, fontSize: 13, lineHeight: 18, color: "#e8dcd3" },
  tag: { fontFamily: FONT.bold, fontSize: 11, paddingHorizontal: 7, paddingVertical: 2, borderRadius: 999, overflow: "hidden", backgroundColor: C.sunk, color: C.ink3 },
});

// 스위치 (S15P31E109-353): white knob on an orange track when on, pale grey when off. The platform default knob was teal on
// the web and Android, which clashed with the brand orange.
export function Toggle(p: ComponentProps<typeof Switch>) {
  // off track a step darker than the page lines: on the cream background C.line made an off switch nearly invisible (-378)
  // -381: the web Switch is 40×20; the UI book toggle is 28×52, so it is drawn 1.3× on the web (phones use the native size)
  // -388: a switch that cannot be used looks faded, so it is not mistaken for a broken one
  return <Switch {...p} style={[Platform.OS === "web" && { transform: [{ scale: 1.3 }], marginHorizontal: 6 }, p.disabled && { opacity: 0.4 }, p.style]} trackColor={{ false: "#d6c7ba", true: C.brand }} thumbColor="#fff" ios_backgroundColor="#d6c7ba" {...({ activeThumbColor: "#fff", activeTrackColor: C.brand } as object)} />;
}

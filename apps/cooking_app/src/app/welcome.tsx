// First visit (S15P31E109-313): the start screen, three short pages on what the app does, then the login screen.
// Shown once; home sends people here until it is finished (lib/onboard.ts).
// S15P31E109-434 (진미리, wireframe v3 05~09): the start screen waits for a tap (it used to move on by itself after
// 1.6 s), the pages follow a sideways swipe as well as 다음, and the last page and 건너뛰기 go to the login screen
// (카카오 · Google · 로그인 없이 둘러볼게요) instead of straight to home. -412 had moved the login to after the first save.
// Someone already logged in on this device never sees any of it.
import { useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Animated, Easing, PanResponder, Platform, Pressable, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { OnboardScene, type Scene } from "../components/OnboardScene";
import { Button } from "../components/ui";
import * as Auth from "../lib/auth";
import { finishOnboarding } from "../lib/onboard";
import { C, s } from "../lib/theme";

const LOGO = require("../../assets/brand/logo.png"); // 747×562, the confirmed logo cropped to its drawing so it sits centred
const LOGO_RATIO = 562 / 747;
const LOGO_W = 280;
// each page shows its own scene from wireframe v1 instead of the same chef three times (S15P31E109-378)
const PAGES: { scene: Scene; title: string; body: string }[] = [
  { scene: "phone", title: "휴대폰은 세워 두고\n요리만 하세요", body: "처음부터 끝까지 그대로 찍으면 돼요.\n편집은 하지 않아도 돼요." },
  { scene: "steps", title: "단계는\n쿠킹테이블이 나눠 드려요", body: "손질부터 담기까지 단계별로 나눠요.\n다른 곳만 고치면 돼요." },
  { scene: "share", title: "레시피 카드로\n공유해 보세요", body: "단계별 사진과 설명이 담긴 카드를\n블로그나 인스타그램에 올려 보세요." },
];

export default function Welcome() {
  const router = useRouter();
  const [i, setI] = useState(-1);   // -1 = 시작 화면
  // already logged in (came back to the app): straight home
  useEffect(() => { Auth.accessToken().then(async (tok) => { if (tok) { await finishOnboarding(); router.replace("/"); } }).catch(() => {}); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const toLogin = () => router.replace({ pathname: "/login", params: { onboard: "1" } });
  const go = (n: number) => (n >= PAGES.length ? toLogin() : setI(Math.max(0, n)));
  // a sideways swipe moves a page (touch and mouse drag); a short or mostly vertical drag is not a swipe
  const at = useRef(i); at.current = i;
  const pan = useRef(PanResponder.create({
    onMoveShouldSetPanResponder: (_, g) => Math.abs(g.dx) > 12 && Math.abs(g.dx) > Math.abs(g.dy) * 1.5,
    onPanResponderRelease: (_, g) => { if (g.dx < -50) go(at.current + 1); else if (g.dx > 50 && at.current > 0) go(at.current - 1); },
  })).current;

  if (i < 0) return <Splash onNext={() => setI(0)} />;

  const p = PAGES[i];
  const last = i === PAGES.length - 1;
  return (
    <SafeAreaView style={s.screen}>
      <View style={st.wrap} {...pan.panHandlers}>
        <Pressable onPress={toLogin} hitSlop={10} style={({ pressed }) => [st.skip, pressed && s.pressed]} accessibilityRole="button"><Text style={s.small}>건너뛰기</Text></Pressable>
        <Page key={i}>
          <OnboardScene scene={p.scene} width={280} />
          <Text style={[s.small, { marginTop: 18 }]}>{i + 1} / {PAGES.length}</Text>
          <Text style={[s.title, { textAlign: "center" }]}>{p.title}</Text>
          <Text style={[s.body, { textAlign: "center" }]}>{p.body}</Text>
        </Page>
        <View style={st.dots}>{PAGES.map((_, j) => (
          <Pressable key={j} onPress={() => go(j)} accessibilityRole="button" accessibilityLabel={`${j + 1}번째 설명`} hitSlop={8}><View style={[st.dot, j === i && st.dotOn]} /></Pressable>
        ))}</View>
        <Button key={`next-${i}`} title={last ? "시작하기" : "다음"} onPress={() => go(i + 1)} />
      </View>
    </SafeAreaView>
  );
}

// each page fades and slides in a little when it changes, so a swipe reads as moving to the next page
function Page({ children }: { children: React.ReactNode }) {
  const v = useRef(new Animated.Value(0)).current;
  useEffect(() => { Animated.timing(v, { toValue: 1, duration: 220, easing: Easing.out(Easing.cubic), useNativeDriver: Platform.OS !== "web" }).start(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return <Animated.View style={[st.center, { opacity: v, transform: [{ translateX: v.interpolate({ inputRange: [0, 1], outputRange: [24, 0] }) }] }]}>{children}</Animated.View>;
}

// 시작 화면 (-412, wireframe v5 01 and its motion board): the logo pops in (spring to about 103%, then 100%) and the
// line rises after it. Wireframe v3 05: it stays until the screen is tapped ("화면을 눌러 시작하세요").
// Reduced motion shows the finished screen, the same way ConfirmSheet does.
function Splash({ onNext }: { onNext: () => void }) {
  const logo = useRef(new Animated.Value(0)).current;
  const line = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    let alive = true;
    const native = Platform.OS !== "web";
    AccessibilityInfo.isReduceMotionEnabled().catch(() => false).then((reduce) => {
      if (!alive) return;
      if (reduce) { logo.setValue(1); line.setValue(1); return; }
      Animated.parallel([
        Animated.sequence([Animated.delay(150), Animated.spring(logo, { toValue: 1, damping: 12, stiffness: 180, useNativeDriver: native })]),
        Animated.sequence([Animated.delay(700), Animated.timing(line, { toValue: 1, duration: 400, easing: Easing.out(Easing.cubic), useNativeDriver: native })]),
      ]).start();
    });
    return () => { alive = false; };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <SafeAreaView style={s.screen}>
      <Pressable style={st.wrap} onPress={onNext} accessibilityRole="button" accessibilityLabel="화면을 눌러 시작하세요">
        <View style={st.center}>
          <Animated.Image source={LOGO} resizeMode="contain" accessibilityLabel="쿠킹테이블"
            style={{ width: LOGO_W, height: LOGO_W * LOGO_RATIO, opacity: logo, transform: [{ scale: logo.interpolate({ inputRange: [0, 1], outputRange: [0.86, 1] }) }] }} />
          <Animated.Text style={[s.body, { textAlign: "center", opacity: line, transform: [{ translateY: line.interpolate({ inputRange: [0, 1], outputRange: [10, 0] }) }] }]}>
            찍기만 하면 내 요리가 레시피가 돼요
          </Animated.Text>
        </View>
        <Animated.Text style={[s.small, { textAlign: "center", opacity: line, paddingBottom: 8 }]}>화면을 눌러 시작하세요</Animated.Text>
      </Pressable>
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  wrap: { flex: 1, width: "100%", maxWidth: 480, alignSelf: "center", padding: 24, gap: 16 },
  // 44px tall like every other control: a 6px pad around the small text was easy to miss
  skip: { alignSelf: "flex-end", minHeight: 44, paddingHorizontal: 10, justifyContent: "center" },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 10 },
  dots: { flexDirection: "row", gap: 6, alignSelf: "center" },
  dot: { width: 6, height: 6, borderRadius: 3, backgroundColor: C.line },
  dotOn: { width: 18, backgroundColor: C.brand },
});

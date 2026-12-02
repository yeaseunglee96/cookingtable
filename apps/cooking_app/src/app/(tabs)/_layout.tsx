import { type ComponentProps } from "react";
import { Tabs, useRouter } from "expo-router";
import { BottomTabBar } from "expo-router/tabs";
import Svg, { Defs, LinearGradient, Rect, Stop } from "react-native-svg";
import { Platform, Pressable, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Icon, Play, type IconName } from "../../components/ui";
import { BAR_H, PILL_H, barBottom, RAIL_MIN, TAB_LABEL, TAB_LABEL_MAX_SCALE } from "../../lib/tabspace";
import { C, s } from "../../lib/theme";

// Tab bar D picked by 진미리 from the -372 proposals (S15P31E109-378): a pill floating 16px in from the edges, 86% white
// with blur and a 6% shadow. The tab in view sits in a pale orange pill with a filled icon and orange label, so it is
// marked by shape, fill and colour, not colour alone.
// -383 (진미리, the 쏘카 bar): 찍기 is an action, not a tab, so it left the pill and became its own 66px orange circle
// on the right, where the thumb rests (쏘카 쏘픽, 배민 장바구니). The pill keeps the four places you can go.
// -5060 (S15P31E109-507 D3-B): three places + 찍기, labels 15px. 설정 left the bar for a gear on 기록장.
// D6-B: on a wide landscape screen (Fold inner, 840+) the bar becomes a rail on the left so the height goes to content.
export { RAIL_MIN };
// S15P31E109-760 (제품 책임자, 갤럭시 S22): the labels did not sit centred under the icons and "둘러보기" broke into "둘러 / 보기", so
// 홈 and 기록장 (one line) and 둘러보기 (two) had their labels at different heights. Every label is one line of 15px now, centred under
// its icon; the phone's larger-text setting grows it by 10% at most and a label that still does not fit shrinks a little instead of
// wrapping (lib/tabspace has the numbers and tests/tabbar.test.ts checks them). Everything else on the screens still follows the
// phone's setting up to 1.3x (lib/fontcap).
const tab = (title: string, icon: IconName) => ({
  title,
  // the web build gave the four tabs no name for screen readers ("tab", "tab", ...), so say it (-466)
  tabBarAccessibilityLabel: title,
  tabBarLabel: ({ color }: { color: unknown }) => (
    <Text numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.85} maxFontSizeMultiplier={TAB_LABEL_MAX_SCALE} style={[TAB_LABEL, { color: String(color) }]}>{title}</Text>
  ),
  tabBarIcon: ({ color, focused }: { color: unknown; focused: boolean }) => (
    <Icon name={(focused ? icon.replace("-outline", "") : icon) as IconName} color={String(color)} size={24} />
  ),
});

export default function TabsLayout() {
  const router = useRouter();
  // keep the bar above Android's 3-button / gesture navigation bar and the iPhone home indicator
  const insets = useSafeAreaInsets();
  // on a wide screen the pill matches the page column (max 520 with 16 in from each side) instead of the whole window
  const { width: win } = useWindowDimensions();
  const rail = win >= RAIL_MIN;
  const barW = Math.min(win - 32, 488);
  const side = (win - barW) / 2, bottom = barBottom(insets.bottom);
  const blur = Platform.OS === "web" ? ({ backdropFilter: "blur(18px)", WebkitBackdropFilter: "blur(18px)" } as object) : {};
  return (
    <View style={{ flex: 1 }}>
    <Tabs
      // S15P31E109-760: back goes to the tab the person came from (기록장 → ⚙ 설정 → back = 기록장; it went to 홈, the first tab).
      // S15P31E109-891: that history also made 홈 → 둘러보기 → 홈 → back open 둘러보기. 홈, 기록장 and 둘러보기 now answer the back key
      // themselves (lib/useTabBack.ts: 홈 leaves the app, the other two go to 홈); 설정 has no handler, so it still follows this history
      backBehavior="history"
      // -385 (진미리, the 쏘카 bar): the page fades into the cream background under the floating bar, so text scrolling
      // behind it does not cut against the pill; drawn under the bar and the 찍기 circle, over the page
      tabBar={(props: ComponentProps<typeof BottomTabBar>) => rail ? <BottomTabBar {...props} /> : (
        <>
          <Svg pointerEvents="none" width="100%" height={bottom + PILL_H + 28} style={{ position: "absolute", left: 0, right: 0, bottom: 0 }}>
            <Defs>
              <LinearGradient id="tabFade" x1="0" y1="0" x2="0" y2="1">
                <Stop offset="0" stopColor={C.bg} stopOpacity="0" />
                <Stop offset="0.55" stopColor={C.bg} stopOpacity="0.85" />
                <Stop offset="1" stopColor={C.bg} stopOpacity="1" />
              </LinearGradient>
            </Defs>
            <Rect width="100%" height="100%" fill="url(#tabFade)" />
          </Svg>
          <BottomTabBar {...props} />
        </>
      )}
      screenOptions={{
        headerShown: false,
        // -381: brand on the pale selected pill was 4.23:1 at 12px; the darker brand ink passes 4.5:1
        tabBarActiveTintColor: C.brandInk,
        tabBarInactiveTintColor: C.ink3,
        tabBarActiveBackgroundColor: C.brandSoft,
        // the label had a 6px-tall box inside a fixed-height item and was cut off at the bottom; give it a real line height
        tabBarLabelStyle: { ...TAB_LABEL, marginTop: 0, marginBottom: 0 },
        tabBarIconStyle: { height: 24, marginTop: 0 },
        tabBarLabelPosition: "below-icon",
        ...(rail ? RAIL : null),
        // no side padding. overflow hidden so the pale orange of the tab in view takes the pill shape instead of a square. (The item must
        // not centre its child: the tab inside has to stretch over the whole slot or the pale orange shrinks to the size of the icon.)
        tabBarItemStyle: rail ? { borderRadius: 20, marginHorizontal: 0, minHeight: 76, paddingVertical: 8, paddingHorizontal: 0, overflow: "hidden" }
          : { borderRadius: 26, marginVertical: 5, paddingTop: 0, paddingBottom: 0, paddingHorizontal: 0, overflow: "hidden" },
        tabBarStyle: rail ? { width: RAIL_W, paddingTop: Math.max(insets.top, 16) + 8, paddingBottom: SHOOT + 40, borderRightWidth: 1, borderColor: C.line, backgroundColor: C.card } : {
          // -510 (phone check): the library puts start: 0 / end: 0 on the bar, and on Android start wins over left, so the
          // pill sat flush on the left edge. Give start and end themselves (and left/right for the web).
          position: "absolute", start: side, end: side + SHOOT + GAP, left: side, right: side + SHOOT + GAP, bottom, height: PILL_H,
          paddingHorizontal: 6, paddingTop: 0, paddingBottom: 0, borderRadius: 33, borderTopWidth: 1, borderWidth: 1,
          borderColor: "rgba(237,227,218,0.9)", backgroundColor: "rgba(255,255,255,0.86)",
          shadowColor: "#2b1d14", shadowOpacity: 0.06, shadowRadius: 12, shadowOffset: { width: 0, height: 8 }, elevation: 3,
          ...blur,
        },
      }}>
      <Tabs.Screen name="index" options={tab("홈", "home-outline")} />
      {/* D3-B order from the 5060 mock: 홈 · 내 요리 · 둘러보기, then 찍기. S15P31E109-892: 기록장 was renamed 내 요리; the route stays "me" so old links keep working */}
      <Tabs.Screen name="me" options={tab("내 요리", "book-outline")} />
      <Tabs.Screen name="explore" options={tab("둘러보기", "compass-outline")} />
      {/* the record route stays (old links still open the camera) but has no slot in the bar */}
      <Tabs.Screen name="record" options={{ href: null }} />
      {/* 설정 is still a page (old links keep working) but opens from the gear on 내 요리. Not href: null — this expo-router
          sends a hidden route back to the first tab — so only its button is left out of the bar */}
      <Tabs.Screen name="settings" options={{ ...tab("설정", "settings-outline"), tabBarButton: () => null, tabBarItemStyle: { display: "none" } }} />
    </Tabs>
      {/* -413 (wireframe v5 20): the first-visit bubble over 찍기 is gone — the home's big '첫 요리 찍기' button already
          says the same thing, and the bubble covered the page */}
      <Pressable onPress={() => router.push("/capture")} accessibilityRole="button" accessibilityLabel="요리 찍기"
        style={({ pressed }) => [st.shoot, rail ? { left: (RAIL_W - SHOOT) / 2, bottom: Math.max(insets.bottom, 16) + 8 } : { right: side, bottom }, pressed && s.pressedCard]}>
        <Play size={24} dx={1} />
        <Text style={st.shootText}>찍기</Text>
      </Pressable>
    </View>
  );
}

const SHOOT = BAR_H, GAP = 10, RAIL_W = 136;   // the rail fits "둘러보기" at 15px with the item padding
const RAIL = { tabBarPosition: "left", tabBarVariant: "material" } as const;
const st = StyleSheet.create({
  shoot: {
    position: "absolute", width: SHOOT, height: SHOOT, borderRadius: SHOOT / 2, backgroundColor: C.brand, alignItems: "center", justifyContent: "center", gap: 1,
    shadowColor: "#c9440d", shadowOpacity: 0.28, shadowRadius: 12, shadowOffset: { width: 0, height: 6 }, elevation: 5,
  },
  shootText: { fontSize: 12, lineHeight: 15, fontWeight: "700", color: "#fff" },
});

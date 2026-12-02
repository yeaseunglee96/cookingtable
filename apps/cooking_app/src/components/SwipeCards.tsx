// 좌우로 넘겨 고르는 카드 줄 (S15P31E109-977 StylePicker 에서 꺼냄, S15P31E109-978: 블로그 스타일 고르기도 같은 줄을 쓴다).
// S15P31E109-983 (장효준 2026-11-22, v3 시안 1안·변형 A): 안드로이드 '최근 앱' 화면처럼 카드가 곧 결과물이다. 가운데 카드는 정면, 양옆 카드는 조금 작아지며
// 바깥쪽이 멀어지게 기운다(perspective + rotateY). 카드 위 배지는 없다. 0.4.17 (장효준 11-22 최종 미리보기 (a)): 양옆 카드의 이름은 따로 뜬 띠가 아니라
// PickInfo 의 위치 막대와 한 줄('‹ 앞 이름 · 막대 · 다음 이름 ›')에 있다.
// 넘겨서 가운데에 멈춘 카드가 바로 골라지고(아래 내용이 따라 바뀜), 옆 카드를 누르면 가운데로 오며, 가운데 카드를 누르면 onPressCenter(크게 보기).
// 세로 페이지 안의 가로 ScrollView 라 손가락 방향은 RN 이 가른다: 가로는 스타일 넘김, 세로는 페이지 스크롤(카드 속 글은 따로 스크롤하지 않는다).
// 처음 한 번(nudgeKey 별로 기기에 기록)은 카드가 옆으로 살짝 갔다 돌아오고 "옆으로 넘겨 스타일 바꾸기"가 잠깐 뜬다. '동작 줄이기'를 켠 사람에게는 하지 않는다.
// 멈출 자리 계산은 lib/swipepick.ts (단위 시험).
import AsyncStorage from "@react-native-async-storage/async-storage";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { AccessibilityInfo, Animated, type LayoutChangeEvent, type NativeScrollEvent, type NativeSyntheticEvent, Platform, Pressable, StyleSheet, Text, View } from "react-native";
import { cardAt, offsetOf, sidePad } from "../lib/swipepick";
import { C, FONT } from "../lib/theme";

type Scroller = { scrollTo: (o: { x: number; animated?: boolean }) => void };
export type SwipeItem<K extends string> = { key: K; label: string };

/** 처음 안내를 이미 본 기기인지 기록하는 저장소 키(로그아웃 때 지우지 않아도 되는 화면 안내 기록) */
export const NUDGE_PREFIX = "recipick-swipe-nudge:";

export function SwipeCards<K extends string>({ items, value, onPick, card, gap = 0, renderCard, accessibilityLabel, pressLabel, onPressCenter, nudgeKey }: {
  items: readonly SwipeItem<K>[]; value: K; onPick: (key: K) => void;
  /** a card's width; the row moves by card + gap */
  card: number; gap?: number;
  renderCard: (key: K, label: string, on: boolean) => ReactNode;
  accessibilityLabel: string; pressLabel: (label: string) => string;
  /** 가운데 카드를 눌렀을 때(블로그: 전체 글 크게 보기, 숏폼: 만든 영상 재생은 카드가 직접 맡는다) */
  onPressCenter?: () => void;
  /** 처음 안내 움직임을 이 이름으로 한 번만 보여 준다. 없으면 보여 주지 않는다 */
  nudgeKey?: string;
}) {
  const step = card + gap;
  const [w, setW] = useState(0);
  const x = useRef(new Animated.Value(0)).current;
  const ref = useRef<Scroller | null>(null);
  const at = Math.max(0, items.findIndex((it) => it.key === value));
  const shown = useRef(-1);
  const settle = useRef<ReturnType<typeof setTimeout> | null>(null);
  const nudging = useRef(false);
  const [hint, setHint] = useState(false);
  const pad = sidePad(w, card);

  // the chosen one (saved, or picked elsewhere) is the one in the middle once the row is laid out, and again whenever the choice changes
  useEffect(() => {
    if (!w || shown.current === at) return;
    const firstTime = shown.current < 0;
    shown.current = at;
    const t = setTimeout(() => ref.current?.scrollTo({ x: offsetOf(at, step), animated: !firstTime }), 0);
    return () => clearTimeout(t);
  }, [at, w, step]);
  useEffect(() => () => { if (settle.current) clearTimeout(settle.current); }, []);

  // 처음 안내: 줄이 그려진 뒤 한 번, 카드가 0.35칸 옆으로 갔다 돌아온다. 그 사이 멈춤 판정은 쉰다
  useEffect(() => {
    if (!w || !nudgeKey || items.length < 2) return;
    let alive = true;
    const timers: ReturnType<typeof setTimeout>[] = [];
    (async () => {
      const seen = await AsyncStorage.getItem(NUDGE_PREFIX + nudgeKey).catch(() => "1");
      const still = await AccessibilityInfo.isReduceMotionEnabled().catch(() => false);
      if (!alive || seen || still) return;
      AsyncStorage.setItem(NUDGE_PREFIX + nudgeKey, "1").catch(() => {});
      const here = offsetOf(shown.current < 0 ? at : shown.current, step);
      const dir = (shown.current < 0 ? at : shown.current) >= items.length - 1 ? -1 : 1;
      timers.push(setTimeout(() => { if (!alive) return; nudging.current = true; setHint(true); ref.current?.scrollTo({ x: here + dir * step * 0.35, animated: true }); }, 700));
      timers.push(setTimeout(() => { if (alive) ref.current?.scrollTo({ x: here, animated: true }); }, 1250));
      timers.push(setTimeout(() => { nudging.current = false; }, 1900));
      timers.push(setTimeout(() => { if (alive) setHint(false); }, 3400));
    })();
    return () => { alive = false; timers.forEach(clearTimeout); nudging.current = false; };
  }, [w, nudgeKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const rest = (offset: number) => {
    if (nudging.current) return;
    const i = cardAt(offset, step, items.length);
    shown.current = i;
    if (items[i].key !== value) onPick(items[i].key);
    // the web does not snap by item: line the card up once the row is still
    if (Platform.OS === "web" && Math.abs(offset - offsetOf(i, step)) > 1) ref.current?.scrollTo({ x: offsetOf(i, step), animated: true });
  };
  const go = (i: number) => { shown.current = i; ref.current?.scrollTo({ x: offsetOf(i, step), animated: true }); onPick(items[i].key); };
  const onEnd = (e: NativeSyntheticEvent<NativeScrollEvent>) => rest(e.nativeEvent.contentOffset.x);
  const onScroll = Animated.event([{ nativeEvent: { contentOffset: { x } } }], {
    useNativeDriver: Platform.OS !== "web",
    listener: Platform.OS === "web" ? (e: NativeSyntheticEvent<NativeScrollEvent>) => {
      const o = e.nativeEvent.contentOffset.x;
      if (settle.current) clearTimeout(settle.current);
      settle.current = setTimeout(() => rest(o), 140);
    } : undefined,
  });

  return (
    <View onLayout={(e: LayoutChangeEvent) => setW(e.nativeEvent.layout.width)}>
      <Animated.ScrollView ref={ref as never} horizontal showsHorizontalScrollIndicator={false} decelerationRate="fast"
        snapToInterval={step} snapToAlignment="start" disableIntervalMomentum
        contentContainerStyle={{ paddingHorizontal: pad, gap, paddingTop: 4 }}
        onScroll={onScroll} scrollEventThrottle={16} onMomentumScrollEnd={onEnd}
        accessibilityRole="radiogroup" accessibilityLabel={accessibilityLabel}>
        {items.map(({ key, label }, i) => {
          const o = offsetOf(i, step);
          const range = [o - step, o, o + step];
          // 오른쪽 카드(x 가 o-step)는 오른쪽 가장자리가 멀어지게, 왼쪽 카드는 왼쪽 가장자리가 멀어지게 기운다. 안쪽으로 조금 당겨 최근 앱처럼 붙어 보이게 한다
          const rotateY = x.interpolate({ inputRange: range, outputRange: ["24deg", "0deg", "-24deg"], extrapolate: "clamp" });
          const scale = x.interpolate({ inputRange: range, outputRange: [0.88, 1, 0.88], extrapolate: "clamp" });
          const translateX = x.interpolate({ inputRange: range, outputRange: [-card * 0.05, 0, card * 0.05], extrapolate: "clamp" });
          const opacity = x.interpolate({ inputRange: range, outputRange: [0.92, 1, 0.92], extrapolate: "clamp" });
          const on = value === key;
          return (
            <Pressable key={key} accessibilityRole="radio" accessibilityLabel={pressLabel(label)} accessibilityState={{ selected: on }} aria-selected={on}
              accessibilityHint={on && onPressCenter ? "두 번 누르면 크게 봐요" : undefined}
              onPress={() => {
                if (on) { onPressCenter?.(); return; }
                go(i);
              }}>
              <Animated.View style={{ width: card, opacity, transform: [{ perspective: 1000 }, { translateX }, { rotateY }, { scale }] }}>
                {renderCard(key, label, on)}
              </Animated.View>
            </Pressable>
          );
        })}
      </Animated.ScrollView>
      {hint ? (
        <View style={st.hintWrap} pointerEvents="none" accessibilityLiveRegion="polite">
          <Text style={st.hint}>‹  옆으로 넘겨 스타일 바꾸기  ›</Text>
        </View>
      ) : null}
    </View>
  );
}

/** ② 지금 고른 것: 이름(크게)·순번, 위치 막대(눌러서 바로 가기), 한 줄 설명과 '전체 보기' */
export function PickInfo<K extends string>({ items, value, onPick, desc, onAll }: { items: readonly SwipeItem<K>[]; value: K; onPick: (key: K) => void; desc: string; onAll?: () => void }) {
  const at = Math.max(0, items.findIndex((it) => it.key === value));
  return (
    <View>
      {/* (a) 한 줄: ‹ 앞 이름 · 위치 막대 · 다음 이름 › — 이름을 누르면 그 카드로, 막대 칸을 누르면 그 칸으로 */}
      <View style={st.navLine}>
        <View style={st.navSide}>
          {at > 0 ? <Pressable onPress={() => onPick(items[at - 1].key)} hitSlop={8} accessibilityRole="button" accessibilityLabel={`앞 스타일 ${items[at - 1].label}`}><Text style={st.navName}>‹ {items[at - 1].label}</Text></Pressable> : null}
        </View>
        <View style={st.bar} accessibilityRole="adjustable" accessibilityLabel={`${items.length}개 중 ${at + 1}번째`}>
          {items.map(({ key, label }, i) => (
            <Pressable key={key} onPress={() => onPick(key)} style={st.segHit} accessibilityRole="button" accessibilityLabel={`${label}로 가기`}>
              <View style={[st.seg, i < at && st.segDone, i === at && st.segOn]} />
            </Pressable>
          ))}
        </View>
        <View style={[st.navSide, { alignItems: "flex-end" }]}>
          {at < items.length - 1 ? <Pressable onPress={() => onPick(items[at + 1].key)} hitSlop={8} accessibilityRole="button" accessibilityLabel={`다음 스타일 ${items[at + 1].label}`}><Text style={[st.navName, { textAlign: "right" }]}>{items[at + 1].label} ›</Text></Pressable> : null}
        </View>
      </View>
      <View style={st.nameRow}>
        <Text style={st.name} numberOfLines={1} accessibilityRole="header">{items[at]?.label}</Text>
        <Text style={st.count}><Text style={{ color: C.brandInk }}>{at + 1}</Text> / {items.length}</Text>
      </View>

      <View style={st.descRow}>
        <Text style={st.desc}>{desc}</Text>
        {onAll ? <Pressable onPress={onAll} hitSlop={10} accessibilityRole="button" accessibilityLabel="스타일 전체 보기"><Text style={st.all}>전체 보기</Text></Pressable> : null}
      </View>
    </View>
  );
}

const st = StyleSheet.create({
  navLine: { flexDirection: "row", alignItems: "center", gap: 10, marginTop: 6, marginBottom: 4 },
  // 0.4.18 (0.4.17 폰 QA: "다크 플레이…"로 잘렸다): 이름은 줄이지 않는다. 칸은 이름 길이만큼(가장 긴 이름 "다크 플레이리스트"도 커버 화면에서 한 줄), 아주 좁은 화면에서만 두 줄
  navSide: { flexShrink: 1, maxWidth: "40%" },
  navName: { fontSize: 12, lineHeight: 16, fontFamily: FONT.bold, color: C.ink2 },
  hintWrap: { position: "absolute", left: 0, right: 0, top: "42%", alignItems: "center" },
  hint: { fontSize: 14, lineHeight: 18, fontFamily: FONT.bold, color: "#fff", backgroundColor: "rgba(43,29,20,0.9)", paddingHorizontal: 16, paddingVertical: 11, borderRadius: 999, overflow: "hidden" },
  nameRow: { flexDirection: "row", alignItems: "baseline", justifyContent: "space-between", gap: 10 },
  name: { flexShrink: 1, fontSize: 20, lineHeight: 26, fontFamily: FONT.bold, color: C.ink, letterSpacing: -0.4 },
  count: { fontSize: 14, lineHeight: 18, fontFamily: FONT.bold, color: C.ink3 },
  bar: { flex: 1, minWidth: 48, flexDirection: "row", marginHorizontal: -1.5 },
  segHit: { flex: 1, paddingVertical: 8, paddingHorizontal: 1.5 },
  seg: { height: 4, borderRadius: 2, backgroundColor: C.line },
  segDone: { backgroundColor: "#dccbbd" },
  segOn: { backgroundColor: C.brand },
  descRow: { flexDirection: "row", alignItems: "baseline", gap: 10, marginTop: 2 },
  desc: { flex: 1, fontSize: 14, lineHeight: 20, fontFamily: FONT.regular, color: C.ink3 },
  all: { fontSize: 14, lineHeight: 20, fontFamily: FONT.bold, color: C.ink2 },
});

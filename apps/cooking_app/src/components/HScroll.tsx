// 가로 목록 (S15P31E109-385, 진미리): a row that scrolls sideways shows that more is waiting — the edge fades out and a
// round arrow sits on that side, like Instagram's carousel arrows on the web. Both go away at the end, so an arrow always
// means "there is more this way".
// -389 (진미리: it stopped half-way through a badge): the row moves by whole items. The arrow brings the first cut-off
// item to the left edge (back: the page before), and a swipe settles on an item edge too, so nothing rests half-shown.
// -486 (진미리, 삼성폰: the arrows sat on top of the badges and hid half of them): on a phone the row is swiped, so it
// has no arrows and no fade; the next item peeking at the right edge says there is more. The arrows stay on the web,
// where a mouse cannot swipe.
import { Children, isValidElement, type ReactNode, useRef, useState } from "react";
import { type LayoutChangeEvent, type NativeScrollEvent, type NativeSyntheticEvent, Platform, Pressable, ScrollView, type StyleProp, StyleSheet, View, type ViewStyle } from "react-native";
import Svg, { Defs, LinearGradient, Rect, Stop } from "react-native-svg";
import { C, s } from "../lib/theme";
import { Icon } from "./ui";

// fade: the colour behind the row (page cream by default; white inside cards)
export function HScroll({ children, gap = 8, fade = C.bg, style, contentContainerStyle }: { children: ReactNode; gap?: number; fade?: string; style?: StyleProp<ViewStyle>; contentContainerStyle?: StyleProp<ViewStyle> }) {
  const ref = useRef<{ scrollTo: (o: { x: number; animated?: boolean }) => void } | null>(null);
  const [w, setW] = useState(0);
  const [cw, setCw] = useState(0);
  const [x, setX] = useState(0);
  // left edge of every item, measured as they lay out
  const [starts, setStarts] = useState<number[]>([]);
  const more = arrows && cw - w > 4 && x + w < cw - 4, back = arrows && x > 4;
  const end = Math.max(0, cw - w);
  const go = (dir: 1 | -1) => {
    const xs = starts.length ? starts : [0];
    const endOf = (i: number) => (xs[i + 1] ?? cw + gap) - gap;
    // the arrows sit over the outer EDGE px; an item counts as shown only between them, and the row stops with the
    // first shown item just right of the left arrow (the one before peeks under it, so "more this way" still reads)
    // forward: the first item cut by the right arrow comes in; back: the page of items before the first shown one
    const i = dir > 0 ? xs.findIndex((_, k) => endOf(k) > x + w - edge + 1) : xs.findIndex((s0) => s0 >= x + edge - (w - 2 * edge) - 1);
    const target = i <= 0 ? 0 : xs[i] - edge;
    ref.current?.scrollTo({ x: Math.min(end, Math.max(0, target)), animated: true });
  };
  const items = Children.toArray(children).filter(isValidElement);
  const stops = starts.length ? [0, ...starts.slice(1).map((s0) => s0 - edge).filter((s0) => s0 > 0 && s0 < end), end] : [];
  // the web ignores snapToOffsets (and CSS scroll snapping blocked the arrow's scrollTo), so there a swipe that stops
  // between items is moved to the nearest item edge once scrolling has been still for a moment
  const settle = useRef<ReturnType<typeof setTimeout> | null>(null);
  const onScroll = (e: NativeSyntheticEvent<NativeScrollEvent>) => {
    const nx = e.nativeEvent.contentOffset.x;
    setX(nx);
    if (Platform.OS !== "web" || !stops.length) return;
    if (settle.current) clearTimeout(settle.current);
    settle.current = setTimeout(() => {
      const near = stops.reduce((a0, b0) => (Math.abs(b0 - nx) < Math.abs(a0 - nx) ? b0 : a0));
      if (Math.abs(near - nx) > 1) ref.current?.scrollTo({ x: near, animated: true });
    }, 160);
  };
  return (
    <View style={style} onLayout={(e: LayoutChangeEvent) => setW(e.nativeEvent.layout.width)}>
      <ScrollView ref={ref as never} horizontal showsHorizontalScrollIndicator={false} scrollEventThrottle={16}
        onScroll={onScroll}
        onContentSizeChange={(width) => setCw(width)} contentContainerStyle={[{ gap }, contentContainerStyle]}
        snapToOffsets={stops.length ? stops : undefined} decelerationRate="fast">
        {items.map((child, i) => (
          <View key={child.key ?? i} onLayout={(e: LayoutChangeEvent) => { const at = e.nativeEvent.layout.x; setStarts((p) => { const n = [...p]; n[i] = at; return n; }); }}>
            {child}
          </View>
        ))}
      </ScrollView>
      {back ? <Edge side="left" fade={fade} onPress={() => go(-1)} /> : null}
      {more ? <Edge side="right" fade={fade} onPress={() => go(1)} /> : null}
    </View>
  );
}

function Edge({ side, fade, onPress }: { side: "left" | "right"; fade: string; onPress: () => void }) {
  const right = side === "right";
  return (
    <View pointerEvents="box-none" style={[st.edge, right ? { right: 0 } : { left: 0 }]}>
      <Svg width={40} height="100%" style={StyleSheet.absoluteFill} pointerEvents="none">
        <Defs>
          <LinearGradient id={`hs-${side}`} x1={right ? "0" : "1"} y1="0" x2={right ? "1" : "0"} y2="0">
            <Stop offset="0" stopColor={fade} stopOpacity="0" />
            <Stop offset="1" stopColor={fade} stopOpacity="0.95" />
          </LinearGradient>
        </Defs>
        <Rect width="100%" height="100%" fill={`url(#hs-${side})`} />
      </Svg>
      <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={right ? "오른쪽 더 보기" : "왼쪽으로"}
        style={({ pressed }) => [st.arrow, right ? { right: 2 } : { left: 2 }, pressed && s.pressedCard]}>
        <Icon name={right ? "chevron-forward" : "chevron-back"} size={18} color={C.ink} />
      </Pressable>
    </View>
  );
}

const EDGE = 44;
const arrows = Platform.OS === "web";
// the room the arrows take at each end; none on a phone, so a swipe stops with an item flush at the left edge
const edge = arrows ? EDGE : 0;
const st = StyleSheet.create({
  edge: { position: "absolute", top: 0, bottom: 0, width: 40, justifyContent: "center" },
  // 36 (the UI book minimum for a small control); a light shadow so it floats over photos too
  arrow: {
    position: "absolute", width: 36, height: 36, borderRadius: 18, backgroundColor: "#fff", borderWidth: 1, borderColor: C.line,
    alignItems: "center", justifyContent: "center", shadowColor: "#2b1d14", shadowOpacity: 0.1, shadowRadius: 6, shadowOffset: { width: 0, height: 2 }, elevation: 2,
  },
});

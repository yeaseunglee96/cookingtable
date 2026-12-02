// 큰 원 하나 (S15P31E109-796, 사용자가 고른 시안 C). The waiting screens show one big ring with this stage's percent in the middle, the stage
// as "n/4 이름" under it and four dots (the long one is now), so it reads from across the kitchen. With no number from the server the ring
// fills without a number; when everything is done it fills green with a check.
// S15P31E109-843 (QA): the ring always fills clockwise from 12 o'clock and never turns. It used to turn a 28% arc while there was no number,
// so its start could be seen anywhere (11 o'clock in QA), and a turn left over when a number arrived could start the fill there too. Now a
// known number fills from 12 to it; with no number the arc fills from 12 again and again. 동작 줄이기 keeps it still at 28%.
import { useEffect, useMemo, useRef, useState } from "react";
import { AccessibilityInfo, Animated, Easing, StyleSheet, Text, View } from "react-native";
import Svg, { Circle } from "react-native-svg";
import { Icon } from "./ui";
import { PIPE_STAGES } from "../lib/splitJob";
import { arcOffsetRange, ringGeometry } from "../lib/ringArc";
import { C } from "../lib/theme";

const AnimatedCircle = Animated.createAnimatedComponent(Circle);
const STROKE = 14;

export function StageRing({ row, percent, done = false, size = 200 }: {
  /** 0-3: the stage now (PIPE_STAGES); 4 = all done */
  row: number;
  /** this stage's percent, or null when there is no number */
  percent: number | null;
  done?: boolean;
  size?: number;
}) {
  const [reduce, setReduce] = useState(false);
  useEffect(() => { AccessibilityInfo.isReduceMotionEnabled().then(setReduce, () => {}); }, []);
  const g = useMemo(() => ringGeometry(size, STROKE), [size]);
  const waiting = !done && percent === null;
  const target = done ? 1 : percent !== null ? Math.max(0, Math.min(100, percent)) / 100 : 0.28;
  // how much of the ring is filled, 0..1, always measured from 12 o'clock (SVG dash props cannot use the native driver)
  const fill = useRef(new Animated.Value(waiting ? 0 : target)).current;
  useEffect(() => {
    if (waiting && !reduce) {
      fill.setValue(0);
      const loop = Animated.loop(Animated.sequence([
        Animated.timing(fill, { toValue: 1, duration: 1400, easing: Easing.inOut(Easing.quad), useNativeDriver: false }),
        Animated.delay(250),
      ]));
      loop.start();
      return () => loop.stop();
    }
    // a known number (or 동작 줄이기): move to it from wherever the arc is, still starting at 12
    const move = Animated.timing(fill, { toValue: target, duration: reduce ? 0 : 300, easing: Easing.out(Easing.quad), useNativeDriver: false });
    move.start();
    return () => move.stop();
  }, [waiting, reduce, target, fill]);
  // ringArc.arcOffset as an interpolation: nothing at 0, a dot at 12 for a small number, then the dash grows to a closed ring
  const offset = fill.interpolate({ ...arcOffsetRange(g), extrapolate: "clamp" });
  const color = done ? C.green : C.brand;
  const stage = Math.min(row, PIPE_STAGES.length - 1);
  const label = done ? `${PIPE_STAGES.length}/${PIPE_STAGES.length} 결과 저장까지 끝` : `${stage + 1}/${PIPE_STAGES.length} ${PIPE_STAGES[stage]}`;

  return (
    <View style={{ alignItems: "center", gap: 12 }} accessible accessibilityLabel={`${label}${!done && percent !== null ? `, ${Math.round(percent)}%` : ""}`}>
      <View style={{ width: size, height: size, alignItems: "center", justifyContent: "center" }}>
        <Svg width={size} height={size} style={StyleSheet.absoluteFill}>
          <Circle cx={size / 2} cy={size / 2} r={g.r} stroke={done ? C.greenSoft : C.brandSoft} strokeWidth={STROKE} fill="none" />
          <AnimatedCircle cx={size / 2} cy={size / 2} r={g.r} stroke={color} strokeWidth={STROKE} fill="none" strokeLinecap="round"
            strokeDasharray={`${g.len} ${g.len}`} strokeDashoffset={offset} transform={`rotate(${g.startDeg} ${size / 2} ${size / 2})`} />
        </Svg>
        {done ? <Icon name="checkmark" size={size * 0.34} color={C.green} />
          : percent !== null ? <Text style={st.pct}>{Math.round(percent)}<Text style={st.pctUnit}> %</Text></Text> : null}
      </View>
      <Text style={[st.stage, done && { color: C.green }]}>{label}</Text>
      <View style={{ flexDirection: "row", gap: 6 }}>
        {PIPE_STAGES.map((name, i) => (
          <View key={name} style={[st.dot, (done || i < stage) && st.dotDone, !done && i === stage && st.dotNow, done && { backgroundColor: C.green }]} />
        ))}
      </View>
    </View>
  );
}

const st = StyleSheet.create({
  pct: { fontSize: 52, fontWeight: "800", color: C.ink, letterSpacing: -1.5 },
  pctUnit: { fontSize: 22, fontWeight: "700", color: C.ink2 },
  stage: { fontSize: 17, fontWeight: "700", color: C.brandInk },
  dot: { width: 10, height: 10, borderRadius: 5, backgroundColor: C.line },
  dotDone: { backgroundColor: C.brand },
  dotNow: { width: 28, backgroundColor: C.brand },
});

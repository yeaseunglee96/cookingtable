// "이 단계가 시작되는 장면을 골라 주세요" (S15P31E109-321): five frames around a step boundary; tapping one moves the boundary there.
import { useEffect, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { Image } from "expo-image";
import { keepIn } from "./Photo";
import { mmss } from "../lib/domain";
import * as Media from "../lib/media";
import { C, s } from "../lib/theme";
import { HScroll } from "./HScroll";

const OFFSETS = [-4, -2, 0, 2, 4];   // seconds around the current boundary

export function FramePick({ uri, at, min, max, onPick }: { uri: string; at: number; min: number; max: number; onPick: (t: number) => void }) {
  // keep every frame inside the two neighbouring steps so a pick can never swallow a whole step
  const times = OFFSETS.map((o) => Math.min(max - 0.5, Math.max(min + 0.5, at + o)));
  const [shots, setShots] = useState<string[]>([]);
  useEffect(() => { let live = true; Media.thumbs(uri, times).then((r) => live && setShots(r), () => {}); return () => { live = false; }; }, [uri, at]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <View style={{ gap: 6 }}>
      <Text style={s.small}>이 단계가 시작되는 장면을 골라 주세요 · 지금 {mmss(at)}</Text>
      <HScroll gap={6}>
        {times.map((t, k) => {
          const on = Math.abs(t - at) < 0.25;
          return (
            <Pressable key={k} onPress={() => onPick(t)} style={({ pressed }) => [st.frame, on && st.on, pressed && s.pressedCard]} accessibilityRole="button" accessibilityLabel={`${mmss(t)}부터 시작`}>
              {shots[k] ? <Image source={{ uri: shots[k] }} style={StyleSheet.absoluteFill} contentFit="cover" cachePolicy={keepIn(shots[k])} /> : null}
              <Text style={st.time}>{mmss(t)}</Text>
            </Pressable>
          );
        })}
      </HScroll>
    </View>
  );
}

const st = StyleSheet.create({
  frame: { width: 72, height: 54, borderRadius: 8, overflow: "hidden", backgroundColor: C.sunk, borderWidth: 2, borderColor: "transparent", justifyContent: "flex-end" },
  on: { borderColor: C.brand },
  time: { fontSize: 11, fontWeight: "700", color: "#fff", backgroundColor: "rgba(0,0,0,.55)", textAlign: "center" },
});

// 긴 글 줄이기 (S15P31E109-886: 둘러보기 글자 수 제한·더보기). limit 글자를 넘는 글만 접어 보여 주고 "더보기"로 펼친다.
// 글자 수는 lib/clamptext.ts가 센다. 접어 둔 동안에는 numberOfLines도 걸어, 글꼴을 키운 화면이나 띄어쓰기 없는 긴 글자열도 lines줄 안에 담는다.
// 짧은 글은 줄이지 않고 그대로 다 그리며 버튼도 없다. 눌러서 영상을 여는 목록의 한 줄 안에 있어도, 더보기를 누르면 글만 펼쳐진다.
import { useState } from "react";
import { Platform, Pressable, Text, View, type StyleProp, type TextStyle } from "react-native";
import { clampText } from "../lib/clamptext";
import { C, s } from "../lib/theme";

export function ClampText({ text, limit, lines = 3, style }: { text: string; limit: number; lines?: number; style?: StyleProp<TextStyle> }) {
  const [open, setOpen] = useState(false);
  const c = clampText(text, limit);
  if (!c.clipped) return <Text style={style}>{c.full}</Text>;
  const word = open ? "접기" : "더보기";
  // one View, so the page's own gap does not push 더보기 away from the text it belongs to
  return (
    <View>
      <Text style={style} numberOfLines={open ? undefined : lines}>{open ? c.full : c.text}</Text>
      <Pressable onPress={() => setOpen(!open)} accessibilityRole="button" accessibilityLabel={word} accessibilityState={{ expanded: open }}
        {...(Platform.OS === "web" ? { "aria-expanded": open } : {})} hitSlop={8} style={({ pressed }) => [s.tap, { alignSelf: "flex-start" }, pressed && s.pressed]}>
        <Text style={{ fontSize: 15, fontWeight: "700", color: C.brandInk }}>{word}</Text>
      </Pressable>
    </View>
  );
}

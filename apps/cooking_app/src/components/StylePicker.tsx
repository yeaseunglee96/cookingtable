// 숏폼 스타일 고르기 (S15P31E109-747): the eight designs, each as a picture of its step card drawn by the server's own renderer (ShortRender),
// so what is shown is what comes out; they are plain images (the REATIC font itself is never in the app).
// S15P31E109-977/978: the row is SwipeCards.tsx. S15P31E109-983 (장효준 2026-11-22, v3 시안): 최근 앱식 회전 카드로 크게 보이고, 이름·순번·위치 막대·
// 한 줄 설명·전체 보기가 카드 바로 밑에 붙는다. 이 스타일로 만든 숏폼이 있으면(made) 그 카드 자리에 만든 영상이 '만든 숏폼' 표시를 달고 들어가
// 가운데에 오면 재생기가 된다 — 고른 것과 만든 것이 같은 자리에서 같은 크기로 보인다.
// 0.4.17 (장효준 11-22 최종 미리보기 (b)): 기록(rec)을 주면 카드 그림이 샘플 파스타가 아니라 그 기록의 단계 사진 위에 서버가 그린 그 스타일의 단계 카드다
// (lib/shortpreview.ts). 받기 전·받지 못하면 샘플 그림 그대로다. 카드 위에 '내 영상 장면' 같은 표시는 달지 않는다(미리보기에서만 쓴 설명).
import { Image } from "expo-image";
import { useState } from "react";
import { StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { useShortPreviews, type PreviewState, type ShortPreview } from "../lib/shortpreview";
import { scaleBox } from "../lib/shortpreviewcore";
import { TONE_INFO, TONES, type Tone } from "../lib/style";
import type { Rec } from "../lib/types";
import { C, FONT } from "../lib/theme";
import { Player } from "./Player";
import { StyleGrid } from "./ShareCarousel";
import { PickInfo, SwipeCards } from "./SwipeCards";

// one picture per design, 360x640 (S15P31E109-979: a royalty-free tomato pasta photo, Unsplash License, Zoshua Colah, unsplash.com/photos/canKcjh_xn4,
// drawn under the step card by the server renderer); regenerate with the server test -DshortThumbs=<folder> plus a real photo as the background
const THUMB: Record<Tone, number> = {
  retro: require("../../assets/short-styles/retro.jpg"),
  magazine: require("../../assets/short-styles/magazine.jpg"),
  neon: require("../../assets/short-styles/neon.jpg"),
  counter: require("../../assets/short-styles/counter.jpg"),
  sticker: require("../../assets/short-styles/sticker.jpg"),
  polaroid: require("../../assets/short-styles/polaroid.jpg"),
  timeline: require("../../assets/short-styles/timeline.jpg"),
  wide: require("../../assets/short-styles/wide.jpg"),
};

const ITEMS = TONES.map(([key, label]) => ({ key, label }));
/** "예능 자막: …. 신나는 말투" → "예능 자막 · 신나는 말투": 이름 밑 한 줄 */
export const shortInfo = (t: Tone) => {
  const info = TONE_INFO[t];
  const head = info.split(":")[0].trim();
  const voice = info.split(". ").pop()?.trim() ?? "";
  return voice && voice !== info ? `${head} · ${voice}` : head;
};

export function StylePicker({ tone, onPick, made, rec }: { tone: Tone; onPick: (tone: Tone) => void; made?: { tone: Tone; url: string } | null; rec?: Rec }) {
  const { height: screenH } = useWindowDimensions();
  const height = Math.round(Math.min(460, Math.max(340, screenH * 0.5)));
  const card = Math.round(height * 9 / 16);
  const [all, setAll] = useState(false);
  // the one in the middle first, then its neighbours, then the rest (one request at a time)
  const at = Math.max(0, ITEMS.findIndex((it) => it.key === tone));
  const want = [0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, -6, 7, -7].map((d) => ITEMS[at + d]?.key).filter((k): k is Tone => !!k);
  const mine = useShortPreviews(rec, want);
  return (
    <View style={{ gap: 6 }}>
      <View style={{ marginHorizontal: -20 }}>
        <SwipeCards items={ITEMS} value={tone} onPick={onPick} card={card} accessibilityLabel="숏폼 스타일, 좌우로 넘겨 골라요" pressLabel={(label) => `${label} 스타일`}
          nudgeKey="short-style"
          renderCard={(k, _label, on) => (
            <View style={[st.card, { width: card, height }]}>
              {made && made.tone === k && on
                ? <Player source={made.url} muted={false} style={{ width: card, height }} />
                : mine[k]?.kind === "ready" ? <Scene p={(mine[k] as { p: ShortPreview }).p} w={card} h={height} /> : <Image source={THUMB[k]} style={{ width: card, height }} contentFit="cover" accessible={false} />}
              {!(made && made.tone === k) && mine[k] && mine[k]!.kind !== "ready" ? <SceneNote s={mine[k]!} /> : null}
              {made && made.tone === k ? <View style={st.badge} pointerEvents="none"><Text style={st.badgeText}>만든 숏폼</Text></View> : null}
            </View>
          )} />
      </View>
      <PickInfo items={ITEMS} value={tone} onPick={onPick} desc={shortInfo(tone)} onAll={() => setAll(true)} />
      <StyleGrid open={all} tall title={`숏폼 스타일 ${ITEMS.length}가지`} items={ITEMS} value={tone} onPick={onPick} onClose={() => setAll(false)}
        renderThumb={(k, w) => mine[k]?.kind === "ready" ? <Scene p={(mine[k] as { p: ShortPreview }).p} w={w} h={Math.round(w * 16 / 9)} /> : <Image source={THUMB[k]} style={{ width: w, height: Math.round(w * 16 / 9) }} contentFit="cover" accessible={false} />} />
    </View>
  );
}

/** 이 기록의 단계 사진(스타일의 영상 칸에, 없으면 화면 전체에 꽉 차게) 위에 서버가 그린 단계 카드 */
// 0.4.18: a card that is not the person's own scene says why (불러오는 중 / 못 불러옴 / 견본), so the sample pasta is never taken for their dish
const NOTE: Record<Exclude<PreviewState["kind"], "ready">, string> = { loading: "내 장면 불러오는 중…", failed: "내 장면을 못 불러왔어요 · 견본 그림", sample: "견본 그림" };
function SceneNote({ s }: { s: PreviewState }) {
  if (s.kind === "ready") return null;
  return <View style={st.note} pointerEvents="none" accessibilityLiveRegion="polite"><Text style={st.noteText}>{NOTE[s.kind]}</Text></View>;
}

function Scene({ p, w, h }: { p: ShortPreview; w: number; h: number }) {
  const b = scaleBox(p.box, w, h);
  return (
    <View style={{ width: w, height: h, backgroundColor: "#211a14" }} accessible={false}>
      <Image source={{ uri: p.photo }} style={{ position: "absolute", left: b.x, top: b.y, width: b.w, height: b.h }} contentFit="cover" />
      <Image source={{ uri: p.card }} style={{ position: "absolute", left: 0, top: 0, width: w, height: h }} contentFit="fill" />
    </View>
  );
}

const st = StyleSheet.create({
  card: { borderRadius: 18, overflow: "hidden", backgroundColor: "#211a14",
    shadowColor: "#2b1d14", shadowOpacity: 0.2, shadowRadius: 14, shadowOffset: { width: 0, height: 8 }, elevation: 6 },
  badge: { position: "absolute", left: 10, top: 10, backgroundColor: C.brand, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 6 },
  note: { position: "absolute", left: 10, right: 10, bottom: 10, alignItems: "center" },
  noteText: { fontSize: 12, lineHeight: 16, fontFamily: FONT.bold, color: "#fff", backgroundColor: "rgba(0,0,0,.62)", borderRadius: 999, paddingHorizontal: 10, paddingVertical: 5, overflow: "hidden", textAlign: "center" },
  badgeText: { fontSize: 12, lineHeight: 15, fontFamily: FONT.bold, color: "#fff" },
});

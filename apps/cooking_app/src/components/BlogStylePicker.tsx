// 블로그 스타일 고르기 (S15P31E109-978, 사용자 결정 11/20: 블로그 스타일 10가지를 따로 두고 "좌우 옆으로 스와이프해서 편하게 빠르게 볼 수 있어야 한다").
// S15P31E109-983 (장효준 2026-11-22, v3 시안): 카드가 곧 결과물이다. 카드 한 장은 이 글을 그 디자인으로 그린 첫 화면(BlogDesignView peek)이고,
// 따로 있던 큰 미리보기(BlogPreview)는 없어졌다. 카드 아래쪽은 그 디자인의 바탕색으로 흐려지며 "눌러서 전체 글 보기"가 붙고, 가운데 카드를 누르면
// 전체 글이 크게 열린다(Reader). 이름·순번·위치 막대·한 줄 설명·전체 보기는 카드 바로 밑(PickInfo).
import { useState } from "react";
import { StyleSheet, Text, useWindowDimensions, View } from "react-native";
import Svg, { Defs, LinearGradient, Rect, Stop } from "react-native-svg";
import { BLOG_DESIGNS, PALETTE, type BlogDesign } from "../lib/blogdesign";
import type { BlogDoc } from "../lib/domain";
import { C, FONT } from "../lib/theme";
import { BlogDesignView } from "./BlogDesigns";
import { Reader, StyleGrid } from "./ShareCarousel";
import { PickInfo, SwipeCards } from "./SwipeCards";
import { Icon } from "./ui";

const POST_W = 340;   // 카드는 폭 340으로 그린 글을 카드 폭에 맞춰 줄인 것
const ITEMS = BLOG_DESIGNS.map(([key, label]) => ({ key, label }));
// 이름 밑 한 줄 설명(긴 설명 BLOG_DESIGN_INFO 는 두세 줄이 되어 v3 에서 짧게 줄였다)
const SHORT_INFO: Record<BlogDesign, string> = {
  editorial: "명조 본문과 가는 선, 잡지 기사처럼",
  photocard: "사진 위 둥근 카드와 번호 배지",
  photofirst: "맨 위 큰 사진, 납작하고 둥글게",
  calmdoc: "종이 위 흰 카드와 체크 칸 재료",
  gallery: "흰 면과 회색 면을 번갈아 넓게",
  cafemenu: "크림 바탕에 초록 제목과 띠",
  colorblock: "검은 바탕에 민트·보라 색 블록",
  playlist: "어두운 바탕, 재료는 곡 목록처럼",
  poster: "직각 사진 위 굵은 번호 블록",
  paper: "종이색 바탕과 가는 명조 제목",
};
/** 디자인의 바탕색: 카드 아래쪽을 이 색으로 흐린다 */
export const canvasOf = (d: BlogDesign): string => {
  const p = PALETTE[d] as Record<string, unknown>;
  return (typeof p.canvas === "string" ? p.canvas : typeof p.paper === "string" ? p.paper : "#ffffff") as string;
};

function Peek({ doc, design, thumbs, width, height, on }: { doc: BlogDoc; design: BlogDesign; thumbs: (string | undefined)[]; width: number; height: number; on: boolean }) {
  const bg = canvasOf(design);
  return (
    <View style={[st.card, { width, height, backgroundColor: bg }]} pointerEvents="none">
      {/* the post at its real width, shrunk to the card from its top-left corner; the card cuts off the rest */}
      <View style={[st.shrunk, { width: POST_W, transform: [{ scale: width / POST_W }] }]}>
        <BlogDesignView doc={doc} design={design} thumbs={thumbs} width={POST_W} peek />
      </View>
      <Svg style={st.fade} width={width} height={96}>
        <Defs><LinearGradient id={`f-${design}`} x1="0" y1="0" x2="0" y2="1"><Stop offset="0" stopColor={bg} stopOpacity={0} /><Stop offset="0.7" stopColor={bg} stopOpacity={1} /></LinearGradient></Defs>
        <Rect x="0" y="0" width={width} height={96} fill={`url(#f-${design})`} />
      </Svg>
      {on ? (
        <View style={st.moreWrap}>
          <View style={st.more}><Icon name="expand-outline" size={14} color="#fff" /><Text style={st.moreText}>눌러서 전체 글 보기</Text></View>
        </View>
      ) : null}
    </View>
  );
}

export function BlogStylePicker({ design, onPick, doc, thumbs }: { design: BlogDesign; onPick: (design: BlogDesign) => void; doc: BlogDoc; thumbs: (string | undefined)[] }) {
  const { width: screenW, height: screenH } = useWindowDimensions();
  const card = Math.round(Math.min(280, Math.max(220, screenW * 0.66)));
  const height = Math.round(Math.min(460, Math.max(340, screenH * 0.5)));
  const [reading, setReading] = useState(false);
  const [all, setAll] = useState(false);
  return (
    <View style={{ gap: 6 }}>
      {/* 회전 카드는 화면 양옆 끝까지(페이지 여백 20을 넘어) 펼친다 */}
      <View style={{ marginHorizontal: -20 }}>
        <SwipeCards items={ITEMS} value={design} onPick={onPick} card={card} accessibilityLabel="블로그 스타일, 좌우로 넘겨 골라요" pressLabel={(label) => `${label} 블로그 스타일`}
          nudgeKey="blog-style" onPressCenter={() => setReading(true)}
          renderCard={(k, _label, on) => <Peek doc={doc} design={k} thumbs={thumbs} width={card} height={height} on={on} />} />
      </View>
      <PickInfo items={ITEMS} value={design} onPick={onPick} desc={SHORT_INFO[design]} onAll={() => setAll(true)} />
      <Reader open={reading} items={ITEMS} value={design} onPick={onPick} onClose={() => setReading(false)}>
        <Text style={st.readTitle}>{doc.title}</Text>
        <BlogDesignView doc={doc} design={design} thumbs={thumbs} />
        <Text style={st.readNote}>앱 글꼴로 그린 미리보기예요. 같은 모양이 Blogger에서는 보는 기기의 글꼴로 나와요.</Text>
      </Reader>
      <StyleGrid open={all} title={`블로그 스타일 ${ITEMS.length}가지`} items={ITEMS} value={design} onPick={onPick} onClose={() => setAll(false)}
        renderThumb={(k, w) => (
          <View style={{ width: w, overflow: "hidden" }}>
            <View style={[st.shrunk, { width: POST_W, transform: [{ scale: w / POST_W }] }]}><BlogDesignView doc={doc} design={k} thumbs={thumbs} width={POST_W} peek /></View>
          </View>
        )} />
    </View>
  );
}

const st = StyleSheet.create({
  card: { borderRadius: 18, overflow: "hidden", borderWidth: 1, borderColor: "rgba(43,29,20,0.08)",
    shadowColor: "#2b1d14", shadowOpacity: 0.18, shadowRadius: 14, shadowOffset: { width: 0, height: 8 }, elevation: 6 },
  shrunk: { position: "absolute", left: 0, top: 0, transformOrigin: "top left" },
  fade: { position: "absolute", left: 0, bottom: 0 },
  moreWrap: { position: "absolute", left: 0, right: 0, bottom: 12, alignItems: "center" },
  more: { flexDirection: "row", alignItems: "center", gap: 6, backgroundColor: "rgba(43,29,20,0.86)", borderRadius: 999, paddingHorizontal: 13, paddingVertical: 9 },
  moreText: { fontSize: 13, lineHeight: 16, fontFamily: FONT.bold, color: "#fff" },
  readTitle: { fontSize: 22, lineHeight: 30, fontFamily: FONT.bold, color: C.ink, marginBottom: 10 },
  readNote: { fontSize: 13, lineHeight: 18, color: C.ink3, marginTop: 10, fontFamily: FONT.regular },
});

// 공유 글 미리보기: the blog post and the cafe review as they will be posted.
// S15P31E109-978: the blog post is drawn in the picked 블로그 스타일, one of ten designs of their own (BlogDesigns.tsx, colours and words shared with the
// Blogger HTML of lib/blogdesign.ts), no longer in the short-form style. The cafe review still follows the style: it shows exactly the paragraphs the
// cafe post gets (emoji, bold, the divider), but in plain colours because the cafe takes no colours (nothing about this is shown to the user).
import { useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { Image } from "expo-image";
import { keepIn } from "./Photo";
import { BlogDesignView } from "./BlogDesigns";
import type { BlogDoc, CafeBlock } from "../lib/domain";
import type { BlogDesign } from "../lib/blogdesign";
import { cafeShow } from "../lib/postdeco";
import type { Tone } from "../lib/stylecore";
import { C, FONT, s } from "../lib/theme";

/** 블로그 글 미리보기: the title sits above the post (Blogger shows it there, outside the design), the post is the picked design */
export function BlogPreview({ doc, design, thumbs }: { doc: BlogDoc; design: BlogDesign; thumbs: (string | undefined)[] }) {
  return (
    <View style={{ gap: 10 }}>
      <Text style={st.h1plain}>{doc.title}</Text>
      <BlogDesignView doc={doc} design={design} thumbs={thumbs} />
      <Text style={s.small}>앱 글꼴로 그린 미리보기예요. 같은 모양이 Blogger에서는 보는 기기의 글꼴로 나와요.</Text>
    </View>
  );
}

// 카페 후기 미리보기 (S15P31E109-862): 올라가는 글과 같은 차례다. 소개가 먼저, 그다음 단계마다 [그 단계 사진] → [그 단계 글]이 번갈아 나오고
// (사진은 처음 6단계의 것이고 나머지 단계는 글만), 마지막이 질문과 앱 표시 한 줄이다. 예전에는 사진 4장이 위에 모이고 글이 그 아래에 몰려 있었다.
export function CafePreview({ title, blocks, tone, thumbs }: { title: string; blocks: CafeBlock[]; tone: Tone; thumbs: (string | undefined)[] }) {
  const show = cafeShow(blocks, tone, thumbs);   // the same choice and order the post makes (postdeco.ts), by the photos this preview has
  // -552 (phone check): a picture is drawn at a size measured in pixels. With "%" + aspectRatio the phone kept the room for the
  // pictures but drew none of them.
  const [w, setW] = useState(0);
  return (
    <View style={st.cafe} testID="cafe-preview">
      <Text style={s.small}>요리 이야기</Text>
      <Text style={st.h1plain}>{title}</Text>
      <View style={{ gap: 4 }} onLayout={(e) => setW(Math.floor(e.nativeEvent.layout.width))}>
        {show.map(({ line: l, photo, gap }, i) => (
          <View key={i} style={{ gap: 6, marginTop: gap ? 14 : 0 }}>
            {photo && w > 0 ? <Image source={{ uri: photo }} style={{ width: w, height: Math.round((w * 3) / 4), borderRadius: 10 }} contentFit="cover" cachePolicy={keepIn(photo)} testID="cafe-photo" /> : null}
            {l.rule ? <Text style={[st.rule, { color: C.ink3 }]}>{l.text}</Text>
              : <Text style={[st.p, l.bold && { fontFamily: FONT.bold, color: C.ink }]}>{l.lead ? `${l.lead} ` : ""}{l.text}</Text>}
          </View>
        ))}
      </View>
    </View>
  );
}

const st = StyleSheet.create({
  cafe: { gap: 12, borderWidth: 1, borderColor: C.line, borderRadius: 14, padding: 18 },
  h1plain: { fontSize: 22, fontFamily: FONT.bold, color: C.ink, lineHeight: 30 },
  p: { fontSize: 15, fontFamily: FONT.regular, color: C.ink2, lineHeight: 24 },
  rule: { fontSize: 14, fontFamily: FONT.regular, textAlign: "center", letterSpacing: 2 },
});

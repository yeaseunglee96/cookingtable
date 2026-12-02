// 시간 비례 포인트 화면 조각 (S15P31E109-839). 요소마다 디자인 안 A·B·C 를 모두 갖고 있고, 쓰는 안은
// lib/timepoints.ts 의 TIME_POINTS_DESIGN 한곳에서 고른다. 시안 그림: docs/handoffs/S15P31E109-839/design-options/.
// 원(₩)은 어디에도 쓰지 않는다. 포인트의 원화 환산 비율이 아직 없기 때문이다.
import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { C, s } from "../lib/theme";
import {
  CONVERSION_BODY, CONVERSION_TITLE, DEFAULT_POINTS_PER_HOUR, TIME_POINTS_DESIGN, durationText, pointText, rateText,
  type DesignChoice, type TimeRow, type TimeSummary,
} from "../lib/timepoints";
import { Icon } from "./ui";

const md = (iso: string) => { const d = new Date(iso); return `${d.getMonth() + 1}월 ${d.getDate()}일`; };

// ① 포인트 요약
export function TimePointSummary({ sum, variant = TIME_POINTS_DESIGN.summary }: { sum: TimeSummary; variant?: DesignChoice }) {
  const label = `모은 포인트 ${pointText(sum.total)}, 확정 ${pointText(sum.confirmed)}, 확정 대기 ${pointText(sum.pending)}, 인정된 영상 ${durationText(sum.seconds)}`;
  if (variant === "C") {
    const pct = Math.min(100, (100 * (3600 - sum.nextHourLeft)) / 3600);
    return (
      <View style={[s.card, st.card]} accessible accessibilityLabel={label}>
        <Text style={st.label}>인정된 영상 시간</Text>
        <Text style={st.big}>{durationText(sum.seconds)}</Text>
        <Text style={st.eq}>= {pointText(sum.total)}</Text>
        <View style={st.bar}><View style={[st.barIn, { width: `${pct}%` }]} /></View>
        <Text style={st.sub}>다음 1시간({pointText(DEFAULT_POINTS_PER_HOUR)})까지 <Text style={st.strong}>{durationText(sum.nextHourLeft)}</Text> 남았어요</Text>
        <Text style={st.sub}>확정 {pointText(sum.confirmed)} · 확정 대기 {pointText(sum.pending)}</Text>
      </View>
    );
  }
  if (variant === "B") {
    return (
      <View style={[s.card, st.card]} accessible accessibilityLabel={label}>
        <Text style={st.label}>모은 포인트</Text>
        <Amount n={sum.total} size={40} />
        <View style={st.two}>
          <View style={st.cell}><Text style={st.k}>확정</Text><Text style={st.v}>{pointText(sum.confirmed)}</Text></View>
          <View style={[st.cell, st.cellRight]}><Text style={st.k}>확정 대기</Text><Text style={st.v}>{pointText(sum.pending)}</Text></View>
        </View>
        <Text style={[st.sub, st.topLine]}>인정된 영상 <Text style={st.strong}>{durationText(sum.seconds)}</Text> · 1시간에 {pointText(DEFAULT_POINTS_PER_HOUR)}</Text>
      </View>
    );
  }
  return (
    <View style={{ gap: 6, paddingVertical: 4 }} accessible accessibilityLabel={label}>
      <Text style={st.label}>모은 포인트</Text>
      <Amount n={sum.total} size={44} />
      <Text style={st.sub}>확정 <Text style={st.strong}>{pointText(sum.confirmed)}</Text> · 확정 대기 <Text style={st.strong}>{pointText(sum.pending)}</Text></Text>
      <Text style={st.sub}>인정된 영상 {durationText(sum.seconds)} · 1시간에 {pointText(DEFAULT_POINTS_PER_HOUR)}</Text>
      {sum.reviewCount ? <Text style={st.sub}>심사 중인 영상 {sum.reviewCount}편</Text> : null}
    </View>
  );
}

// 숫자는 크게, 단위 p 는 작게 (UI 교과서 4.3)
function Amount({ n, size }: { n: number; size: number }) {
  return (
    <Text style={{ fontSize: size, fontWeight: "700", color: C.ink, letterSpacing: -0.8 }}>
      {Math.round(n).toLocaleString("ko-KR")}<Text style={{ fontSize: Math.round(size * 0.55), color: C.ink2 }}>p</Text>
    </Text>
  );
}

// ③ 환산 미정 안내. C안(자주 묻는 질문)은 화면 맨 아래에 둔다(points.tsx)
export function ConversionNote({ variant = TIME_POINTS_DESIGN.note }: { variant?: DesignChoice }) {
  const [open, setOpen] = useState(variant === "C");
  if (variant === "A") {
    return (
      <View style={{ gap: 6 }}>
        <Text style={st.sub}>포인트를 원으로 바꾸는 비율은 아직 정해지지 않았어요.{" "}
          <Text style={st.link} onPress={() => setOpen((v) => !v)} accessibilityRole="button">{open ? "접기" : "자세히"}</Text>
        </Text>
        {open ? <Text style={st.sub}>{CONVERSION_BODY}</Text> : null}
      </View>
    );
  }
  if (variant === "C") {
    return (
      <View>
        <Text style={[st.h2, { marginBottom: 6 }]}>자주 묻는 질문</Text>
        <Faq q="포인트는 얼마의 가치인가요?" a={CONVERSION_BODY} initiallyOpen={open} />
        <Faq q="포인트는 어떻게 쌓이나요?" a={`심사를 통과한 영상의 길이만큼 쌓여요. ${rateText()}예요. 승인 뒤 정해진 날이 지나면 확정돼요.`} />
        <Faq q="포인트를 꺼내 쓸 수 있나요?" a="지금은 꺼내거나 다른 사람에게 줄 수 없어요." />
      </View>
    );
  }
  return (
    <View style={st.info} accessible accessibilityLabel={`${CONVERSION_TITLE}. ${CONVERSION_BODY}`}>
      <Icon name="information-circle-outline" size={22} color={C.ink2} />
      <View style={{ flex: 1, gap: 4 }}>
        <Text style={st.infoTitle}>{CONVERSION_TITLE}</Text>
        <Text style={st.sub}>{CONVERSION_BODY}</Text>
      </View>
    </View>
  );
}

function Faq({ q, a, initiallyOpen = false }: { q: string; a: string; initiallyOpen?: boolean }) {
  const [open, setOpen] = useState(initiallyOpen);
  return (
    <View style={st.faq}>
      <Pressable onPress={() => setOpen((v) => !v)} accessibilityRole="button" accessibilityState={{ expanded: open }}
        style={({ pressed }) => [st.faqQ, pressed && s.pressed]}>
        <Text style={st.faqText}>{q}</Text>
        <Icon name={open ? "chevron-up" : "chevron-down"} size={20} color={C.ink2} />
      </Pressable>
      {open ? <Text style={[st.sub, { paddingBottom: 14 }]}>{a}</Text> : null}
    </View>
  );
}

// ② 영상별 내역 줄
export function TimePointRow({ x, variant = TIME_POINTS_DESIGN.row }: { x: TimeRow; variant?: DesignChoice }) {
  const len = x.seconds == null ? null : durationText(x.seconds);
  const pts = x.points == null ? null : pointText(x.points);
  const a11y = `${x.title}, ${x.tag}${len ? `, ${len} 영상` : ""}${pts ? `, ${pts}` : ""}`;
  const title = (
    <View style={[s.row, { gap: 6, flexWrap: "wrap" }]}>
      <Text style={st.rowTitle}>{x.title}</Text>
      <Text style={st.tag}>{x.tag}</Text>
    </View>
  );
  const right = <Text style={[st.rowV, !pts && { color: C.ink3 }]}>{pts ? `+${pts}` : "-"}</Text>;
  if (variant === "B") {
    return (
      <View style={st.row} accessible accessibilityLabel={a11y}>
        <View style={{ flex: 1, gap: 3 }}>
          {title}
          <Text style={st.sub}>{md(x.at)}{x.until ? ` · ${md(x.until)} 확정` : ""}</Text>
          <Text style={[st.sub, { color: C.ink }]}>{len ?? "길이 확인 중"} 영상 → {pts ? <Text style={{ fontWeight: "700", color: C.green }}>{pts}</Text> : "심사 뒤 정해져요"}</Text>
        </View>
      </View>
    );
  }
  if (variant === "C") {
    const pct = x.seconds == null ? 0 : Math.min(100, (100 * x.seconds) / 3600);
    return (
      <View style={st.row} accessible accessibilityLabel={a11y}>
        <View style={{ flex: 1, gap: 4 }}>
          {title}
          <View style={st.track}><View style={[st.trackIn, { width: `${pct}%` }]} /></View>
          <Text style={st.sub}>{len ?? "길이 확인 중"} / 1시간 · {md(x.at)}</Text>
        </View>
        {right}
      </View>
    );
  }
  return (
    <View style={st.row} accessible accessibilityLabel={a11y}>
      <View style={{ flex: 1, gap: 3 }}>
        {title}
        <Text style={st.sub}>{md(x.at)}{len ? ` · ${len} 영상` : ""}{x.until ? ` · ${md(x.until)} 확정` : ""}</Text>
      </View>
      {right}
    </View>
  );
}

const st = StyleSheet.create({
  card: { padding: 18, gap: 8, borderRadius: 20 },
  label: { fontSize: 16, fontWeight: "700", color: C.ink2 },
  big: { fontSize: 40, fontWeight: "700", color: C.ink, letterSpacing: -0.8 },
  eq: { fontSize: 22, fontWeight: "700", color: C.brandInk },
  sub: { fontSize: 16, color: C.ink2, lineHeight: 23 },
  strong: { fontWeight: "700", color: C.ink },
  link: { fontSize: 16, fontWeight: "700", color: C.brandInk },
  bar: { height: 14, borderRadius: 7, backgroundColor: C.sunk, overflow: "hidden" },
  barIn: { height: 14, borderRadius: 7, backgroundColor: C.brand },
  two: { flexDirection: "row", borderTopWidth: 1, borderTopColor: C.line, marginTop: 6, paddingTop: 12 },
  cell: { flex: 1, gap: 2 },
  cellRight: { borderLeftWidth: 1, borderLeftColor: C.line, paddingLeft: 14 },
  k: { fontSize: 15, fontWeight: "700", color: C.ink2 },
  v: { fontSize: 22, fontWeight: "700", color: C.ink },
  topLine: { borderTopWidth: 1, borderTopColor: C.line, paddingTop: 10, marginTop: 4 },
  info: { flexDirection: "row", gap: 10, backgroundColor: C.sunk, borderRadius: 14, paddingVertical: 14, paddingHorizontal: 16 },
  infoTitle: { fontSize: 16, fontWeight: "700", color: C.ink },
  h2: { fontSize: 20, fontWeight: "700", color: C.ink, marginTop: 6 },
  faq: { borderTopWidth: 1, borderTopColor: C.line },
  faqQ: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", minHeight: 56, gap: 8 },
  faqText: { flex: 1, fontSize: 17, fontWeight: "700", color: C.ink },
  row: { flexDirection: "row", alignItems: "center", gap: 10, minHeight: 64, paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: C.line },
  rowTitle: { fontSize: 18, fontWeight: "700", color: C.ink },
  rowV: { fontSize: 19, fontWeight: "700", color: C.green },
  tag: { fontSize: 14, fontWeight: "700", color: C.ink2, backgroundColor: C.sunk, borderRadius: 99, paddingHorizontal: 9, paddingVertical: 2, overflow: "hidden" },
  track: { height: 8, borderRadius: 4, backgroundColor: C.sunk, overflow: "hidden", marginTop: 2 },
  trackIn: { height: 8, borderRadius: 4, backgroundColor: C.brand },
});

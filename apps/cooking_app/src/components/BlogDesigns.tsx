// 블로그 스타일 10가지의 앱 미리보기 (S15P31E109-978): the post as the picked design draws it. Blogger gets the same design as inline-styled HTML
// (lib/blogdesign.ts blogDesignHtml); both read the same colours (PALETTE) and the same words (domain.blog's BlogDoc), so the preview and the
// posted post agree in structure, colours, sizes and corners. What differs: the app has only its own fonts (Pretendard), so the serif, mono and
// display faces of the designs show as the app's font here (Blogger shows whatever the reader's device has), and a few finer touches (the
// three-layer shadow, the stripe of an old table) are close, not exact.
// Pictures are drawn at a size measured in pixels (the phone kept the room for a "%" + aspectRatio picture but drew none, S15P31E109-552).
// The layouts are plain functions (no hooks): the helpers inside them are called, not rendered as components, so a redraw (the photo shape
// arrives, the width is measured) keeps the pictures instead of mounting them again.
// `peek`: the small version for the swipe row (BlogStylePicker): only the top of the post, the pictures cut to the first two.
import { useEffect, useState, type ReactNode } from "react";
import { Image as RNImage, Text, View, type LayoutChangeEvent, type TextStyle, type ViewStyle } from "react-native";
import { Image } from "expo-image";
import { keepIn } from "./Photo";
import type { BlogDoc, BlogStep } from "../lib/domain";
import { blogDesignOf, PALETTE, splitHead, splitQty, type BlogDesign } from "../lib/blogdesign";
import { C, FONT } from "../lib/theme";

type LP = { doc: BlogDoc; thumbs: (string | undefined)[]; w: number; aspect: number; portrait: boolean };
type Wt = 400 | 500 | 600 | 700;

// text: the app has two weights, so 600 and up is bold, and 500 is bold only from 18px (a medium title looks thin in the regular weight)
const tx = (size: number, color: string, o: { w?: Wt; lh?: number; ls?: number; up?: boolean; align?: TextStyle["textAlign"] } = {}): TextStyle => ({
  fontSize: size, color, fontFamily: (o.w ?? 400) >= 600 || ((o.w ?? 400) === 500 && size >= 18) ? FONT.bold : FONT.regular,
  lineHeight: o.lh ?? Math.round(size * 1.45), ...(o.ls != null ? { letterSpacing: o.ls } : {}), ...(o.up ? { textTransform: "uppercase" as const } : {}), ...(o.align ? { textAlign: o.align } : {}),
});
const shadow = (opacity: number, radius: number, dy: number, elevation: number): ViewStyle => ({ shadowColor: "#000", shadowOpacity: opacity, shadowRadius: radius, shadowOffset: { width: 0, height: dy }, elevation });
const circle = (size: number, color: string, mr = 0): ViewStyle => ({ width: size, height: size, borderRadius: size / 2, backgroundColor: color, marginRight: mr });
const wrap = (gap: number, extra: ViewStyle = {}): ViewStyle => ({ flexDirection: "row", flexWrap: "wrap", gap, ...extra });
const ph = (h: string) => splitHead(h).label;
const tagsOf = (t: string) => t.split(/\s+/).filter(Boolean);
const photoOf = (p: LP, i: number) => p.thumbs[i] || undefined;

// one picture at a measured size; every step photo comes from one video, so they share one shape (`aspect` = width / height)
function pic(uri: string, w: number, aspect: number, radius = 0) {
  return <Image source={{ uri }} style={{ width: w, height: Math.max(1, Math.round(w / aspect)), borderRadius: radius }} contentFit="cover" cachePolicy={keepIn(uri)} accessible={false} />;
}
// a horizontal pill/chip: padding, radius, a fill and/or a hairline
function chip(key: number | string, text: string, color: string, o: { bg?: string; border?: string; size?: number; w?: Wt; px?: number; py?: number; radius?: number; ls?: number } = {}) {
  const size = o.size ?? 13;
  return (
    <View key={key} style={{ paddingHorizontal: o.px ?? 12, paddingVertical: o.py ?? 5, borderRadius: o.radius ?? 999, backgroundColor: o.bg, ...(o.border ? { borderWidth: 1, borderColor: o.border } : {}) }}>
      <Text style={tx(size, color, { w: o.w ?? 600, lh: Math.round(size * 1.3), ls: o.ls })}>{text}</Text>
    </View>
  );
}

// ---------- 1 에디토리얼 ----------
function Editorial(p: LP) {
  const P = PALETTE.editorial, cw = p.w - 32;
  const label = (t: string) => <View style={{ marginTop: 40, marginBottom: 16, paddingTop: 14, borderTopWidth: 1, borderTopColor: P.hair }}><Text style={tx(12, P.ink, { w: 700, ls: 1.2, up: true })}>{ph(t)}</Text></View>;
  return (
    <View style={{ backgroundColor: P.canvas, padding: 16 }}>
      <Text style={tx(19, P.ink2, { lh: 28 })}>{p.doc.intro[0]}</Text>
      {p.doc.intro.slice(1).map((t, i) => <Text key={i} style={[tx(13, P.muted, { lh: 21 }), { marginTop: 14 }]}>{t}</Text>)}
      <View style={{ marginTop: 20, paddingTop: 12, borderTopWidth: 1, borderTopColor: P.hair }}><Text style={tx(12, P.muted, { w: 700, ls: 0.7 })}>{p.doc.metaLine}</Text></View>
      {p.doc.ingr.length ? <>{label(p.doc.heads.ingr)}{p.doc.ingr.map((x, i) => <View key={i} style={{ paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: P.hair }}><Text style={tx(16, P.ink2, { lh: 24 })}>{x}</Text></View>)}</> : null}
      {label(p.doc.heads.steps)}
      {p.doc.steps.map((s, i) => {
        const u = photoOf(p, i), pw = p.portrait ? Math.round(cw * 0.62) : cw;
        return (
          <View key={i} style={i < p.doc.steps.length - 1 ? { paddingBottom: 32, marginBottom: 32, borderBottomWidth: 1, borderBottomColor: P.hair } : undefined}>
            <Text style={tx(12, P.ink, { w: 700, ls: 1.2, up: true })}>{s.no}</Text>
            <Text style={[tx(26, P.ink, { lh: 30, ls: -0.3 }), { marginTop: 6, marginBottom: 16 }]}>{s.label}</Text>
            {u ? <View style={{ alignSelf: p.portrait ? "center" : "stretch", marginBottom: 18 }}>{pic(u, pw, p.aspect)}</View> : null}
            <Text style={tx(16, P.ink2, { lh: 24 })}>{s.body}</Text>
          </View>
        );
      })}
      {p.doc.tip ? <>{label(p.doc.heads.tip)}<View style={{ padding: 20, backgroundColor: P.soft }}><Text style={tx(19, P.ink2, { lh: 28 })}>{p.doc.tip}</Text></View></> : null}
      <View style={{ marginTop: 48, paddingTop: 24, borderTopWidth: 1, borderTopColor: P.hair, alignItems: "center" }}>
        <Text style={tx(22, P.ink, { lh: 28, align: "center" })}>{p.doc.outro}</Text>
        <Text style={[tx(12, P.link, { lh: 23, align: "center" }), { marginTop: 12 }]}>{p.doc.tags}</Text>
      </View>
    </View>
  );
}

// ---------- 2 사진 카드 ----------
function Photocard(p: LP) {
  const P = PALETTE.photocard, cw = p.w - 32;
  const h = (t: string, top = 32) => <Text style={[tx(22, P.ink, { w: 500, lh: 28, ls: -0.2 }), { marginTop: top, marginBottom: 16 }]}>{ph(t)}</Text>;
  const card = (key: string | number, children: ReactNode) => (
    <View key={key} style={[{ marginBottom: 24, borderRadius: 14, backgroundColor: P.canvas, borderWidth: 1, borderColor: "rgba(0,0,0,.04)" }, shadow(0.1, 8, 4, 3)]}>
      <View style={{ borderRadius: 13, overflow: "hidden" }}>{children}</View>
    </View>
  );
  const badge = (text: string, abs?: boolean) => (
    <View style={[{ flexDirection: "row", alignItems: "center", alignSelf: "flex-start", backgroundColor: P.pill, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6 }, abs ? { position: "absolute", left: 12, top: 12, ...shadow(0.12, 3, 1, 2) } : { borderWidth: 1, borderColor: P.hair, marginBottom: 12 }]}>
      <View style={circle(6, P.dot, 6)} /><Text style={tx(12, P.onPill, { w: 600, lh: 16 })}>{text}</Text>
    </View>
  );
  return (
    <View style={{ backgroundColor: P.canvas, padding: 16 }}>
      <View style={wrap(8)}>{p.doc.meta.map((m, i) => chip(i, m, P.ink, { border: P.hair, size: 13, w: 500, px: 14, py: 6 }))}</View>
      <Text style={[tx(22, P.ink, { w: 500, lh: 29, ls: -0.2 }), { marginTop: 16, marginBottom: 8 }]}>{p.doc.intro[0]}</Text>
      {p.doc.intro.slice(1).map((t, i) => <Text key={i} style={tx(14, P.muted, { lh: 20 })}>{t}</Text>)}
      {p.doc.ingr.length ? <>{h(p.doc.heads.ingr)}{card("ingr", <View style={{ paddingHorizontal: 20, paddingVertical: 4 }}>{p.doc.ingr.map((x, i) => <View key={i} style={{ paddingVertical: 14, ...(i ? { borderTopWidth: 1, borderTopColor: P.hair } : {}) }}><Text style={tx(16, P.body, { lh: 24 })}>{x}</Text></View>)}</View>)}</> : null}
      {h(p.doc.heads.steps)}
      {p.doc.steps.map((s, i) => {
        const u = photoOf(p, i), pw = p.portrait ? Math.round(cw * 0.56) : cw;
        const text = <View style={{ padding: 16, paddingBottom: 20 }}><Text style={tx(18, P.ink, { w: 500, lh: 23 })}>{s.label}</Text><Text style={[tx(16, P.body, { lh: 24 }), { marginTop: 4 }]}>{s.body}</Text></View>;
        return u
          ? card(i, <>
            <View style={{ backgroundColor: P.soft, alignItems: "center", ...(p.portrait ? { paddingVertical: 12 } : {}) }}>
              <View>{pic(u, pw, p.aspect, p.portrait ? 14 : 0)}{badge(s.no, true)}</View>
            </View>
            {text}
          </>)
          : card(i, <><View style={{ padding: 16, paddingTop: 20 }}>{badge(s.no)}</View><View style={{ marginTop: -16 }}>{text}</View></>);
      })}
      {p.doc.tip ? <>{h(p.doc.heads.tip)}<View style={{ backgroundColor: P.soft, borderRadius: 14, padding: 20, marginBottom: 24 }}><Text style={tx(16, P.body, { lh: 24 })}>{p.doc.tip}</Text></View></> : null}
      <Text style={[tx(16, P.ink, { w: 500, lh: 24, align: "center" }), { marginTop: 32, marginBottom: 12 }]}>{p.doc.outro}</Text>
      <View style={wrap(8, { justifyContent: "center" })}>{tagsOf(p.doc.tags).map((t, i) => chip(i, t, P.muted, { border: P.hair, size: 13, w: 400, px: 12, py: 4 }))}</View>
    </View>
  );
}

// ---------- 3 사진 우선 ----------
function Photofirst(p: LP) {
  const P = PALETTE.photofirst, cw = p.w - 32;
  const idx = p.doc.steps.map((_, i) => i).filter((i) => photoOf(p, i));
  const hero = idx.length ? photoOf(p, idx[idx.length - 1]) : undefined;   // the big picture on top is the last photo once more
  const h = (t: string) => <Text style={[tx(28, P.ink, { w: 700, lh: 34, ls: -1 }), { marginTop: 40, marginBottom: 16 }]}>{ph(t)}</Text>;
  const pill = (s: BlogStep, abs?: boolean) => (
    <View style={[{ flexDirection: "row", alignItems: "center", alignSelf: "flex-start", backgroundColor: P.pill, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 8, maxWidth: "92%" }, abs ? { position: "absolute", left: 12, top: 12 } : { marginBottom: 12 }]}>
      <View style={circle(7, P.dot, 7)} /><Text style={[tx(13, P.onPill, { w: 700, lh: 17 }), { flexShrink: 1 }]}>{`${s.no} · ${s.label}`}</Text>
    </View>
  );
  const bigW = p.portrait ? Math.round(cw * 0.72) : cw;
  return (
    <View style={{ backgroundColor: P.canvas, padding: 16 }}>
      {hero ? <View style={{ alignSelf: p.portrait ? "center" : "stretch", marginBottom: 24, borderRadius: 32, overflow: "hidden" }}>{pic(hero, bigW, p.aspect)}</View> : null}
      <Text style={[tx(22, P.ink, { w: 600, lh: 28 }), { marginBottom: 12 }]}>{p.doc.intro[0]}</Text>
      {p.doc.intro.slice(1).map((t, i) => <Text key={i} style={[tx(14, P.muted, { lh: 20 }), { marginBottom: 16 }]}>{t}</Text>)}
      <View style={wrap(8)}>{p.doc.meta.map((m, i) => chip(i, m, P.ink, { bg: P.tile, size: 14, w: 600, px: 14, py: 8, radius: 16 }))}</View>
      {p.doc.ingr.length ? <>{h(p.doc.heads.ingr)}<View style={wrap(8)}>{p.doc.ingr.map((x, i) => chip(i, x, P.ink, { bg: P.tile, size: 16, w: 500, px: 16, py: 10, radius: 16 }))}</View></> : null}
      {h(p.doc.heads.steps)}
      {p.doc.steps.map((s, i) => {
        const u = photoOf(p, i), pw = p.portrait ? Math.round(cw * 0.72) : cw;
        return u ? (
          <View key={i} style={{ marginBottom: 32 }}>
            <View style={{ alignSelf: p.portrait ? "center" : "stretch", borderRadius: 16, overflow: "hidden" }}>{pic(u, pw, p.aspect)}{pill(s, true)}</View>
            <Text style={[tx(16, P.body, { lh: 22 }), { marginTop: 12, marginHorizontal: 4 }]}>{s.body}</Text>
          </View>
        ) : (
          <View key={i} style={{ marginBottom: 32, padding: 16, borderRadius: 16, backgroundColor: P.tile }}>{pill(s)}<Text style={tx(16, P.body, { lh: 22 })}>{s.body}</Text></View>
        );
      })}
      {p.doc.tip ? <>{h(p.doc.heads.tip)}<View style={{ padding: 20, borderRadius: 16, backgroundColor: P.tile }}><Text style={tx(16, P.body, { lh: 22 })}>{p.doc.tip}</Text></View></> : null}
      <Text style={[tx(22, P.ink, { w: 700, lh: 28, ls: -0.5, align: "center" }), { marginTop: 48, marginBottom: 16 }]}>{p.doc.outro}</Text>
      <View style={wrap(8, { justifyContent: "center" })}>{tagsOf(p.doc.tags).map((t, i) => chip(i, t, P.muted, { bg: P.tile, size: 13, w: 400, px: 12, py: 6, radius: 16 }))}</View>
    </View>
  );
}

// ---------- 4 차분한 문서 ----------
function Calmdoc(p: LP) {
  const P = PALETTE.calmdoc, cw = p.w - 16 - 36 - 2;   // paper padding 8, card padding 18, card border 1
  const dotOf = (i: number) => P.dots[i % P.dots.length];
  const eyebrow = (t: string, i: number, up = false) => <View style={{ flexDirection: "row", alignItems: "center" }}><View style={circle(7, dotOf(i), 8)} /><Text style={tx(12, P.muted, { w: 600, lh: 16, ls: 0.1, up })}>{t}</Text></View>;
  const h = (t: string) => <Text style={[tx(26, P.ink, { w: 700, lh: 32, ls: -0.6 }), { marginTop: 48, marginBottom: 16 }]}>{ph(t)}</Text>;
  return (
    <View style={{ backgroundColor: P.paper, padding: 8 }}>
      <View style={{ backgroundColor: P.card, borderWidth: 1, borderColor: P.hair, borderRadius: 12, paddingHorizontal: 18, paddingTop: 24, paddingBottom: 28 }}>
        <View style={{ marginBottom: 12 }}>{eyebrow(p.doc.metaLine, 0)}</View>
        <Text style={[tx(20, P.ink, { w: 600, lh: 28, ls: -0.1 }), { marginBottom: 8 }]}>{p.doc.intro[0]}</Text>
        {p.doc.intro.slice(1).map((t, i) => <Text key={i} style={tx(15, P.muted, { lh: 20 })}>{t}</Text>)}
        {p.doc.ingr.length ? <>{h(p.doc.heads.ingr)}{p.doc.ingr.map((x, i) => (
          <View key={i} style={{ flexDirection: "row", alignItems: "flex-start", paddingVertical: 6 }}>
            <View style={{ width: 16, height: 16, borderRadius: 4, borderWidth: 1.5, borderColor: P.faint, marginTop: 4, marginRight: 12 }} /><Text style={[tx(16, P.ink2, { lh: 24 }), { flex: 1 }]}>{x}</Text>
          </View>))}</> : null}
        {h(p.doc.heads.steps)}
        {p.doc.steps.map((s, i) => {
          const u = photoOf(p, i), pw = p.portrait ? Math.round(cw * 0.56) : cw - 2;
          return (
            <View key={i} style={{ marginBottom: i < p.doc.steps.length - 1 ? 40 : 0 }}>
              {eyebrow(s.no, i, true)}
              <Text style={[tx(20, P.ink, { w: 600, lh: 28, ls: -0.1 }), { marginTop: 8 }]}>{s.label}</Text>
              {u ? <View style={{ alignSelf: p.portrait ? "center" : "stretch", marginVertical: 12, borderWidth: 1, borderColor: P.hair, borderRadius: 12, overflow: "hidden" }}>{pic(u, pw, p.aspect)}</View> : <View style={{ height: 8 }} />}
              <Text style={tx(16, P.ink2, { lh: 24 })}>{s.body}</Text>
            </View>
          );
        })}
        {p.doc.tip ? <>{h(p.doc.heads.tip)}<View style={{ paddingHorizontal: 18, paddingVertical: 16, borderRadius: 12, backgroundColor: P.paper }}><Text style={tx(16, P.ink2, { lh: 24 })}>{p.doc.tip}</Text></View></> : null}
        <Text style={[tx(15, P.muted, { lh: 22, align: "center" }), { marginTop: 56, marginBottom: 12 }]}>{p.doc.outro}</Text>
        <View style={wrap(6, { justifyContent: "center" })}>{tagsOf(p.doc.tags).map((t, i) => chip(i, t, P.muted, { border: P.hair, size: 12, w: 400, px: 8, py: 2, radius: 4 }))}</View>
      </View>
    </View>
  );
}

// ---------- 5 여백 갤러리 ----------
function Gallery(p: LP) {
  const P = PALETTE.gallery;
  const tile = (key: string | number, bg: string, children: ReactNode, top = 56, bottom = 56) => <View key={key} style={{ backgroundColor: bg, paddingTop: top, paddingHorizontal: 20, paddingBottom: bottom }}>{children}</View>;
  const h2 = (t: string) => <Text style={[tx(40, P.ink, { w: 600, lh: 44, ls: -0.3 }), { marginBottom: 24 }]}>{ph(t)}</Text>;
  return (
    <View style={{ backgroundColor: P.canvas }}>
      {tile("intro", P.canvas, <>
        <Text style={[tx(14, P.muted, { lh: 20 }), { marginBottom: 20 }]}>{p.doc.metaLine}</Text>
        <Text style={[tx(21, P.ink, { w: 600, lh: 25, ls: 0.2 }), { marginBottom: 16 }]}>{p.doc.intro[0]}</Text>
        {p.doc.intro.slice(1).map((t, i) => <Text key={i} style={tx(14, P.muted, { lh: 20 })}>{t}</Text>)}
      </>, 56, 48)}
      {p.doc.ingr.length ? tile("ingr", P.parch, <>{h2(p.doc.heads.ingr)}
        <View style={{ backgroundColor: P.canvas, borderWidth: 1, borderColor: P.hair, borderRadius: 18, paddingHorizontal: 24, paddingVertical: 8 }}>
          {p.doc.ingr.map((x, i) => <View key={i} style={{ paddingVertical: 14, ...(i ? { borderTopWidth: 1, borderTopColor: P.divider } : {}) }}><Text style={tx(17, P.ink, { lh: 25, ls: -0.3 })}>{x}</Text></View>)}
        </View></>) : null}
      {tile("steps", P.canvas, h2(p.doc.heads.steps), 56, 0)}
      {p.doc.steps.map((s, i) => {
        const u = photoOf(p, i), bg = i % 2 === 0 ? P.canvas : P.parch, pw = Math.round(p.w * 0.56);
        return (
          <View key={i} style={{ backgroundColor: bg }}>
            {u && !p.portrait ? pic(u, p.w, p.aspect) : null}
            {u && p.portrait ? <View style={[{ alignSelf: "center", marginTop: 56, width: pw, borderRadius: 18, overflow: "hidden" }, shadow(0.22, 15, 5, 6)]}>{pic(u, pw, p.aspect)}</View> : null}
            <View style={{ paddingTop: u ? 32 : 56, paddingHorizontal: 20, paddingBottom: 56 }}>
              <Text style={[tx(14, P.blue, { w: 600, lh: 20 }), { marginBottom: 8 }]}>{s.no}</Text>
              <Text style={[tx(28, P.ink, { w: 600, lh: 32, ls: 0.2 }), { marginBottom: 12 }]}>{s.label}</Text>
              <Text style={tx(17, P.ink, { lh: 25, ls: -0.3 })}>{s.body}</Text>
            </View>
          </View>
        );
      })}
      {p.doc.tip ? tile("tip", P.tile, <><Text style={[tx(14, P.onTileSoft, { w: 600, lh: 20 }), { marginBottom: 16 }]}>{ph(p.doc.heads.tip)}</Text><Text style={tx(28, P.onTile, { lh: 32, ls: 0.2 })}>{p.doc.tip}</Text></>) : null}
      {tile("outro", P.canvas, <>
        <Text style={[tx(21, P.ink, { w: 600, lh: 25, ls: 0.2, align: "center" }), { marginBottom: 16 }]}>{p.doc.outro}</Text>
        <Text style={tx(14, P.blue, { lh: 24, align: "center" })}>{p.doc.tags}</Text>
      </>, 56, 48)}
    </View>
  );
}

// ---------- 6 카페 메뉴판 ----------
function Cafemenu(p: LP) {
  const P = PALETTE.cafemenu, cw = p.w - 32;
  const h2 = (t: string) => <Text style={[tx(24, P.green, { w: 600, lh: 36, ls: -0.2 }), { marginTop: 32, marginBottom: 16 }]}>{ph(t)}</Text>;
  const card = (key: string | number, children: ReactNode) => (
    <View key={key} style={[{ marginBottom: 16, borderRadius: 12, backgroundColor: P.card }, shadow(0.2, 1.5, 1, 1.5)]}><View style={{ borderRadius: 12, overflow: "hidden" }}>{children}</View></View>
  );
  const pill = (t: string, key: number | string = 0) => <View key={key} style={{ alignSelf: "flex-start", borderWidth: 1, borderColor: P.greenLine, borderRadius: 50, paddingHorizontal: 12, paddingVertical: 4 }}><Text style={tx(13, P.greenLine, { w: 700, lh: 19, ls: 0.5 })}>{t}</Text></View>;
  return (
    <View style={{ backgroundColor: P.canvas, padding: 16 }}>
      {card("intro", <View style={{ padding: 20, paddingTop: 24 }}>
        <View style={wrap(8)}>{p.doc.meta.map((m, i) => pill(m, i))}</View>
        <Text style={[tx(24, P.green, { w: 600, lh: 36, ls: -0.2 }), { marginTop: 12, marginBottom: 12 }]}>{p.doc.intro[0]}</Text>
        {p.doc.intro.slice(1).map((t, i) => <Text key={i} style={tx(14, P.soft, { lh: 21 })}>{t}</Text>)}
      </View>)}
      {p.doc.ingr.length ? <>{h2(p.doc.heads.ingr)}{card("ingr", <View style={{ paddingHorizontal: 20, paddingVertical: 4 }}>
        {p.doc.ingr.map((x, i) => {
          const q = splitQty(x);
          return <View key={i} style={{ flexDirection: "row", justifyContent: "space-between", gap: 12, paddingVertical: 14, ...(i ? { borderTopWidth: 1, borderTopColor: P.hair } : {}) }}><Text style={[tx(16, P.text, { lh: 24 }), { flexShrink: 1 }]}>{q.name}</Text>{q.qty ? <Text style={tx(16, P.text, { w: 700, lh: 24 })}>{q.qty}</Text> : null}</View>;
        })}
      </View>)}</> : null}
      {h2(p.doc.heads.steps)}
      {p.doc.steps.map((s, i) => {
        const u = photoOf(p, i);
        const text = <View style={{ padding: 20, paddingTop: 16, gap: 6 }}>{pill(s.no)}<Text style={tx(19, P.text, { w: 600, lh: 28, ls: -0.2 })}>{s.label}</Text><Text style={tx(16, P.text, { lh: 24 })}>{s.body}</Text></View>;
        return card(i, <>
          {u ? (p.portrait
            ? <View style={{ backgroundColor: P.ceramic, alignItems: "center", paddingVertical: 12 }}><View style={{ borderRadius: 12, overflow: "hidden" }}>{pic(u, Math.round(cw * 0.56), p.aspect)}</View></View>
            : pic(u, cw, p.aspect)) : null}
          {text}
        </>);
      })}
      {p.doc.tip ? <View style={{ backgroundColor: P.house, borderRadius: 12, paddingVertical: 28, paddingHorizontal: 24, marginTop: 32, marginBottom: 16 }}>
        <Text style={[tx(13, P.gold, { w: 700, lh: 19, ls: 0.3, up: true }), { marginBottom: 12 }]}>{ph(p.doc.heads.tip)}</Text>
        <Text style={tx(22, P.onHouse, { lh: 31 })}>{p.doc.tip}</Text>
      </View> : null}
      <Text style={[tx(24, P.green, { w: 600, lh: 36, ls: -0.2, align: "center" }), { marginTop: 40, marginBottom: 16, marginHorizontal: 8 }]}>{p.doc.outro}</Text>
      <View style={wrap(8, { justifyContent: "center" })}>{tagsOf(p.doc.tags).map((t, i) => chip(i, t, P.greenLine, { border: P.greenLine, size: 13, w: 600, px: 12, py: 4 }))}</View>
    </View>
  );
}

// ---------- 7 색 블록 ----------
function Colorblock(p: LP) {
  const P = PALETTE.colorblock, cw = p.w - 32 - 27;   // panel padding 16 (both sides), the rail's indent 6 + line 1 + padding 20
  const label = (t: string) => <View style={{ marginTop: 40, marginBottom: 16, paddingTop: 12, borderTopWidth: 1, borderTopColor: P.white }}><Text style={tx(12, P.white, { w: 700, lh: 17, ls: 1.8, up: true })}>{ph(t)}</Text></View>;
  return (
    <View style={{ backgroundColor: P.canvas, padding: 16, paddingTop: 20, paddingBottom: 24 }}>
      <Text style={[tx(11, P.sec, { lh: 15, ls: 1.1, up: true }), { marginBottom: 16 }]}>{p.doc.metaLine}</Text>
      <View style={{ borderRadius: 24, backgroundColor: P.mint, paddingHorizontal: 20, paddingTop: 24, paddingBottom: 28, marginBottom: 16 }}><Text style={tx(30, P.black, { w: 700, lh: 36 })}>{p.doc.intro[0]}</Text></View>
      {p.doc.intro.slice(1).map((t, i) => <Text key={i} style={[tx(13, P.sec, { lh: 21 }), { marginBottom: 16 }]}>{t}</Text>)}
      <View style={wrap(8)}>{p.doc.meta.map((m, i) => chip(i, m, P.white, { bg: P.uv, size: 11, w: 700, px: 12, py: 4, radius: 20, ls: 0.9 }))}</View>
      {p.doc.ingr.length ? <>{label(p.doc.heads.ingr)}<View style={{ borderWidth: 1, borderColor: P.white, borderRadius: 20, paddingHorizontal: 20, paddingVertical: 4 }}>
        {p.doc.ingr.map((x, i) => <View key={i} style={{ paddingVertical: 14, ...(i ? { borderTopWidth: 1, borderTopColor: P.frame } : {}) }}><Text style={tx(16, P.white, { w: 500, lh: 24 })}>{x}</Text></View>)}
      </View></> : null}
      {label(p.doc.heads.steps)}
      {p.doc.steps.map((s, i) => {
        const u = photoOf(p, i), pw = p.portrait ? Math.round(cw * 0.62) : cw, last = i === p.doc.steps.length - 1;
        return (
          <View key={i} style={{ marginLeft: 6, paddingLeft: 20, paddingBottom: last ? 0 : 36, borderLeftWidth: 1, borderLeftColor: last ? "transparent" : P.rail }}>
            <View style={{ alignSelf: "flex-start", backgroundColor: P.mint, borderRadius: 2, paddingHorizontal: 12, paddingTop: 6, paddingBottom: 4, marginBottom: 12 }}><Text style={tx(20, P.black, { w: 700, lh: 22, ls: 0.8, up: true })}>{s.no}</Text></View>
            <Text style={[tx(24, P.white, { w: 700, lh: 29 }), { marginBottom: 14 }]}>{s.label}</Text>
            {u ? <View style={{ alignSelf: p.portrait ? "center" : "stretch", marginBottom: 16, borderWidth: 1, borderColor: P.frame, borderRadius: 4, overflow: "hidden" }}>{pic(u, pw - 2, p.aspect)}</View> : null}
            <Text style={tx(16, P.body, { w: 500, lh: 26 })}>{s.body}</Text>
          </View>
        );
      })}
      {p.doc.tip ? <>{label(p.doc.heads.tip)}<View style={{ paddingVertical: 28, paddingHorizontal: 24, borderRadius: 24, backgroundColor: P.uv }}><Text style={tx(22, P.white, { w: 700, lh: 29 })}>{p.doc.tip}</Text></View></> : null}
      <Text style={[tx(26, P.white, { w: 700, lh: 33, align: "center" }), { marginTop: 48, marginBottom: 16 }]}>{p.doc.outro}</Text>
      <View style={wrap(8, { justifyContent: "center" })}>{tagsOf(p.doc.tags).map((t, i) => chip(i, t, P.mint, { border: P.mint, size: 11, w: 400, px: 12, py: 4, radius: 40, ls: 0.7 }))}</View>
    </View>
  );
}

// ---------- 8 다크 플레이리스트 ----------
function Playlist(p: LP) {
  const P = PALETTE.playlist, cw = p.w - 32 - 24;   // panel padding 16, card padding 12
  const h2 = (t: string) => <Text style={[tx(24, P.white, { w: 700, lh: 31 }), { marginTop: 32, marginBottom: 12 }]}>{ph(t)}</Text>;
  const card = (key: string | number, children: ReactNode, pad = 12) => <View key={key} style={[{ backgroundColor: P.card, borderRadius: 8, padding: pad, marginBottom: 16 }, shadow(0.3, 8, 8, 4)]}>{children}</View>;
  return (
    <View style={{ backgroundColor: P.canvas, padding: 16, paddingTop: 20, paddingBottom: 12 }}>
      <View style={wrap(8, { marginBottom: 12 })}>{p.doc.meta.map((m, i) => chip(i, m, P.sec, { bg: P.mid, size: 12, w: 700, px: 16, py: 8 }))}</View>
      <Text style={[tx(24, P.white, { w: 700, lh: 31 }), { marginBottom: 8 }]}>{p.doc.intro[0]}</Text>
      {p.doc.intro.slice(1).map((t, i) => <Text key={i} style={tx(14, P.muted, { lh: 21 })}>{t}</Text>)}
      {p.doc.ingr.length ? <>{h2(p.doc.heads.ingr)}{card("ingr", p.doc.ingr.map((x, i) => {
        const q = splitQty(x);
        return <View key={i} style={{ flexDirection: "row", justifyContent: "space-between", gap: 12, paddingVertical: 10, paddingHorizontal: 4 }}><Text style={[tx(16, P.white, { lh: 24 }), { flexShrink: 1 }]}>{q.name}</Text>{q.qty ? <Text style={tx(14, P.muted, { lh: 24 })}>{q.qty}</Text> : null}</View>;
      }), 8)}</> : null}
      {h2(p.doc.heads.steps)}
      {p.doc.steps.map((s, i) => {
        const u = photoOf(p, i);
        return card(i, <>
          {u ? <View style={{ alignSelf: p.portrait ? "center" : "stretch", marginBottom: 12, borderRadius: 6, overflow: "hidden" }}>{pic(u, p.portrait ? Math.round(cw * 0.56) : cw, p.aspect)}</View> : null}
          <View style={{ paddingHorizontal: 4, paddingBottom: 6, gap: 4 }}>
            <View style={{ alignSelf: "flex-start", backgroundColor: P.green, borderRadius: 500, paddingHorizontal: 12, paddingVertical: 4, marginBottom: 6 }}><Text style={tx(12, P.black, { w: 700, lh: 18, ls: 1.4, up: true })}>{s.no}</Text></View>
            <Text style={tx(18, P.white, { w: 600, lh: 23 })}>{s.label}</Text>
            <Text style={tx(16, P.sec, { lh: 24 })}>{s.body}</Text>
          </View>
        </>);
      })}
      {p.doc.tip ? <>{h2(p.doc.heads.tip)}<View style={{ backgroundColor: P.green, borderRadius: 8, padding: 20, marginBottom: 16 }}><Text style={tx(18, P.black, { w: 600, lh: 25 })}>{p.doc.tip}</Text></View></> : null}
      <Text style={[tx(24, P.white, { w: 700, lh: 31, align: "center" }), { marginTop: 40, marginBottom: 16, marginHorizontal: 8 }]}>{p.doc.outro}</Text>
      <View style={wrap(8, { justifyContent: "center" })}>{tagsOf(p.doc.tags).map((t, i) => chip(i, t, P.sec, { bg: P.mid, size: 12, w: 700, px: 14, py: 6 }))}</View>
    </View>
  );
}

// ---------- 9 큰 활자 포스터 ----------
function Poster(p: LP) {
  const P = PALETTE.poster;
  const h2 = (t: string) => <Text style={[tx(32, P.ink, { w: 500, lh: 38 }), { marginTop: 40, marginHorizontal: 16, marginBottom: 16 }]}>{ph(t)}</Text>;
  const num = (t: string) => <View style={{ position: "absolute", left: 0, bottom: 0, backgroundColor: P.ink, paddingHorizontal: 16, paddingTop: 6, paddingBottom: 4 }}><Text style={tx(44, P.canvas, { w: 700, lh: 46, up: true })}>{t}</Text></View>;
  return (
    <View style={{ backgroundColor: P.canvas }}>
      <View style={{ paddingHorizontal: 16, paddingTop: 24, paddingBottom: 8 }}>
        <View style={wrap(8)}>{p.doc.meta.map((m, i) => chip(i, m, P.ink, { border: P.hair, size: 14, w: 500, px: 16, py: 8, radius: 30 }))}</View>
        <Text style={[tx(32, P.ink, { w: 500, lh: 38 }), { marginTop: 12, marginBottom: 12 }]}>{p.doc.intro[0]}</Text>
        {p.doc.intro.slice(1).map((t, i) => <Text key={i} style={tx(14, P.mute, { w: 500, lh: 21 })}>{t}</Text>)}
      </View>
      {p.doc.ingr.length ? <>{h2(p.doc.heads.ingr)}<View style={{ marginHorizontal: 16 }}>{p.doc.ingr.map((x, i) => <View key={i} style={{ paddingVertical: 14, borderTopWidth: 1, borderTopColor: P.hair }}><Text style={tx(16, P.ink, { w: 500, lh: 24 })}>{x}</Text></View>)}<View style={{ height: 1, backgroundColor: P.hair }} /></View></> : null}
      {h2(p.doc.heads.steps)}
      {p.doc.steps.map((s, i) => {
        const u = photoOf(p, i), pw = p.portrait ? Math.round(p.w * 0.72) : p.w;
        const text = <View style={{ paddingHorizontal: 16, paddingTop: 16, paddingBottom: 24 }}><Text style={[tx(24, P.ink, { w: 500, lh: 29 }), { marginBottom: 6 }]}>{s.label}</Text><Text style={tx(16, P.charcoal, { lh: 24 })}>{s.body}</Text></View>;
        return u ? (
          <View key={i} style={{ marginBottom: 8 }}>
            {p.portrait ? <View style={{ backgroundColor: P.cloud, alignItems: "center", paddingVertical: 16 }}><View>{pic(u, pw, p.aspect)}{num(s.no)}</View></View> : <View>{pic(u, p.w, p.aspect)}{num(s.no)}</View>}
            {text}
          </View>
        ) : (
          <View key={i} style={{ marginBottom: 8, backgroundColor: P.cloud, paddingTop: 16 }}>
            <Text style={[tx(64, P.ink, { w: 700, lh: 62, up: true }), { marginHorizontal: 16, marginBottom: 8 }]}>{s.no}</Text>{text}
          </View>
        );
      })}
      {p.doc.tip ? <View style={{ marginTop: 32, backgroundColor: P.cloud, paddingVertical: 32, paddingHorizontal: 16 }}><Text style={[tx(16, P.charcoal, { w: 500, lh: 28 }), { marginBottom: 12 }]}>{ph(p.doc.heads.tip)}</Text><Text style={tx(24, P.ink, { w: 500, lh: 31 })}>{p.doc.tip}</Text></View> : null}
      <View style={{ paddingTop: 48, paddingBottom: 32, paddingHorizontal: 16 }}>
        <Text style={[tx(32, P.ink, { w: 500, lh: 38, align: "center" }), { marginBottom: 16 }]}>{p.doc.outro}</Text>
        <View style={wrap(8, { justifyContent: "center" })}>{tagsOf(p.doc.tags).map((t, i) => chip(i, t, P.mute, { border: P.hair, size: 13, w: 500, px: 14, py: 6, radius: 30 }))}</View>
      </View>
    </View>
  );
}

// ---------- 10 종이 서재 ----------
function Paper(p: LP) {
  const P = PALETTE.paper, cw = p.w - 40;
  const h2 = (t: string) => <Text style={[tx(36, P.ink, { w: 500, lh: 41, ls: -0.5 }), { marginBottom: 20 }]}>{ph(t)}</Text>;
  const hr = <View style={{ height: 1, backgroundColor: P.hair, marginVertical: 40 }} />;
  return (
    <View style={{ backgroundColor: P.canvas, paddingHorizontal: 20, paddingVertical: 28 }}>
      <View style={wrap(8, { marginBottom: 12 })}>{p.doc.meta.map((m, i) => chip(i, m, P.ink, { bg: P.card, size: 13, w: 500, px: 12, py: 4 }))}</View>
      <Text style={[tx(22, P.ink, { w: 500, lh: 29 }), { marginBottom: 12 }]}>{p.doc.intro[0]}</Text>
      {p.doc.intro.slice(1).map((t, i) => <Text key={i} style={tx(14, P.muted, { lh: 22 })}>{t}</Text>)}
      {p.doc.ingr.length ? <>{hr}{h2(p.doc.heads.ingr)}<View style={{ backgroundColor: P.card, borderRadius: 12, paddingHorizontal: 24, paddingVertical: 20 }}>
        {p.doc.ingr.map((x, i) => <View key={i} style={{ flexDirection: "row", alignItems: "center", paddingVertical: 10, ...(i ? { borderTopWidth: 1, borderTopColor: P.hairCard } : {}) }}><View style={circle(6, P.coral, 12)} /><Text style={[tx(16, P.body, { lh: 25 }), { flex: 1 }]}>{x}</Text></View>)}
      </View></> : null}
      {hr}{h2(p.doc.heads.steps)}
      {p.doc.steps.map((s, i) => {
        const u = photoOf(p, i), pw = p.portrait ? Math.round(cw * 0.6) : cw;
        return (
          <View key={i} style={{ marginBottom: i < p.doc.steps.length - 1 ? 44 : 0 }}>
            <Text style={[tx(12, P.coralDeep, { w: 500, lh: 17, ls: 1.5, up: true }), { marginBottom: 6 }]}>{s.no}</Text>
            <Text style={[tx(28, P.ink, { w: 500, lh: 34, ls: -0.3 }), { marginBottom: 16 }]}>{s.label}</Text>
            {u ? <View style={{ alignSelf: p.portrait ? "center" : "stretch", marginBottom: 16, borderWidth: 1, borderColor: P.hair, borderRadius: 16, overflow: "hidden" }}>{pic(u, pw - 2, p.aspect)}</View> : null}
            <Text style={tx(16, P.body, { lh: 25 })}>{s.body}</Text>
          </View>
        );
      })}
      {p.doc.tip ? <>{hr}<View style={{ backgroundColor: P.coral, borderRadius: 12, paddingVertical: 32, paddingHorizontal: 24 }}><Text style={[tx(12, P.onCoral, { w: 500, lh: 17, ls: 1.5, up: true }), { marginBottom: 10 }]}>{ph(p.doc.heads.tip)}</Text><Text style={tx(26, P.onCoral, { w: 700, lh: 33 })}>{p.doc.tip}</Text></View></> : null}
      <Text style={[tx(28, P.ink, { w: 500, lh: 34, ls: -0.3, align: "center" }), { marginTop: 48, marginBottom: 16 }]}>{p.doc.outro}</Text>
      <View style={wrap(8, { justifyContent: "center" })}>{tagsOf(p.doc.tags).map((t, i) => chip(i, t, P.body, { bg: P.card, size: 13, w: 500, px: 12, py: 4 }))}</View>
    </View>
  );
}

const LAYOUTS: Record<BlogDesign, (p: LP) => ReactNode> = {
  editorial: Editorial, photocard: Photocard, photofirst: Photofirst, calmdoc: Calmdoc, gallery: Gallery, cafemenu: Cafemenu, colorblock: Colorblock, playlist: Playlist, poster: Poster, paper: Paper,
};

// every step photo comes from one video, so the first one tells the shape of all of them (4:3 until it is known)
function usePhotoShape(thumbs: (string | undefined)[]): { aspect: number; portrait: boolean } {
  const first = thumbs.find((t) => !!t);
  const [aspect, setAspect] = useState(4 / 3);
  useEffect(() => {
    if (!first) return;
    let alive = true;
    RNImage.getSize(first, (w, h) => { if (alive && w > 0 && h > 0) setAspect(Math.min(2, Math.max(0.5, w / h))); }, () => { /* keeps 4:3 */ });
    return () => { alive = false; };
  }, [first]);
  return { aspect, portrait: aspect < 1 };
}

/** the top of a post for the swipe row: a few ingredients and the first two steps (the rest is cut off by the card anyway) */
export const peekDoc = (doc: BlogDoc): BlogDoc => ({ ...doc, ingr: doc.ingr.slice(0, 4), steps: doc.steps.slice(0, 2) });

/** the post in the picked design. `width`: a fixed width (the swipe row's small version); else it takes the width it is given and measures it */
export function BlogDesignView({ doc, design, thumbs, width, peek }: { doc: BlogDoc; design: BlogDesign; thumbs: (string | undefined)[]; width?: number; peek?: boolean }) {
  const [measured, setMeasured] = useState(0);
  const shape = usePhotoShape(thumbs);
  const outer = width ?? measured, w = Math.max(0, Math.floor(outer) - 2);   // minus the thin frame
  const Layout = LAYOUTS[blogDesignOf(design)];
  const shown = peek ? peekDoc(doc) : doc;
  return (
    <View testID={peek ? undefined : "blog-preview"} style={[{ borderRadius: 16, overflow: "hidden", borderWidth: 1, borderColor: C.line, backgroundColor: "#fff" }, width ? { width } : undefined]}
      onLayout={width ? undefined : (e: LayoutChangeEvent) => setMeasured(Math.floor(e.nativeEvent.layout.width))}>
      {/* S15P31E109-980: rendered as a component, not called: React Compiler gives each layout its own memo-cache hook, and calling a different
          layout as a function after a swipe changed this view's hook list (S22: "Array.prototype.map() requires a callable argument") */}
      {w > 0 ? <Layout doc={shown} thumbs={peek ? thumbs.slice(0, 2) : thumbs} w={w} aspect={shape.aspect} portrait={shape.portrait} /> : null}
    </View>
  );
}

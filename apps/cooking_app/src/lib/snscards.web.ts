// Web only: the Instagram-style 4:5 carousel as 1080×1350 JPEG files, drawn on a canvas from full-resolution
// frames of the original video (cover, ingredients, one card per step, one-page recipe). Ported from the PWA.
// Phones draw the same cards as views and capture them instead (snscards.ts, SnsCardViews.tsx).
// S15P31E109-747: the eight styles each draw their own cards (cardskin.ts says what goes on them and how: photo treatment,
// title look, step number, progress bars / dots / count / line). The slow part (frames out of the video) is done once
// (loadFrames); drawing a style is fast (makeCards), so tapping another style redraws the cards at once. Pretendard only.
import { keyTime } from "./domain";
import { cardSet, SHADE_STOPS, type CardSkin, type CoverCard, type IngrCard, type StepCard, type SumCard } from "./cardskin";
import type { Tone } from "./stylecore";
import type { Rec } from "./types";

export type CardImage = { uri: string; name: string };
export type Frames = { frames: (HTMLCanvasElement | null)[]; chosen: HTMLCanvasElement | null };
export const drawsCards = true;

// Pretendard Regular and Bold are the two faces the app loads (_layout.tsx: "Pretendard", "PretendardBold"); weights from 600 up use the Bold face as it is
// (asking the browser for weight 700+ on top of a Bold face would thicken it a second time, so the Bold family is asked for at normal weight)
const REST = '"Apple SD Gothic Neo", "Malgun Gothic", sans-serif';
const FONT_R = `"Pretendard", "Pretendard Variable", ${REST}`, FONT_B = `"PretendardBold", "Pretendard Variable", Pretendard, ${REST}`;
const font = (weight: number, size: number) => (weight >= 600 ? `400 ${size}px ${FONT_B}` : `400 ${size}px ${FONT_R}`);
const W = 1080, H = 1350;
type G = CanvasRenderingContext2D;
type Src = HTMLCanvasElement | null;

function loadVideo(uri: string): Promise<HTMLVideoElement | null> {
  return new Promise((resolve) => {
    const v = document.createElement("video");
    v.muted = true; v.playsInline = true; v.preload = "auto"; v.src = uri;
    v.onloadeddata = () => resolve(v);
    v.onerror = () => resolve(null);
  });
}
// one full-size frame per step, taken at the step's representative moment
async function grabFrames(rec: Rec, uri: string | null): Promise<Src[]> {
  const v = uri ? await loadVideo(uri) : null;
  const out: Src[] = [];
  for (const s of rec.steps) {
    if (!v) { out.push(null); continue; }
    await new Promise<void>((r) => { v.onseeked = () => r(); v.currentTime = Math.max(0, Math.min(keyTime(s), v.duration - 0.1)); });
    // the frames stay in memory while the share screen is open (so another style redraws at once): a card never shows more detail than
    // it needs (the photo fills 1080×1350), so a 4K frame is kept at about 0.6 of its size, not whole
    const keep = Math.min(1, Math.max(W / v.videoWidth, H / v.videoHeight));
    const c = document.createElement("canvas");
    c.width = Math.max(1, Math.round(v.videoWidth * keep)); c.height = Math.max(1, Math.round(v.videoHeight * keep));
    c.getContext("2d")!.drawImage(v, 0, 0, c.width, c.height);
    out.push(c);
  }
  return out;
}

// a picked album photo as a canvas, so it can be drawn like a video frame
function imageCanvas(uri: string): Promise<Src> {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => { const c = document.createElement("canvas"); c.width = img.naturalWidth; c.height = img.naturalHeight; c.getContext("2d")!.drawImage(img, 0, 0); resolve(c); };
    img.onerror = () => resolve(null);
    img.src = uri;
  });
}

const fontsReady = async () => {
  try { await Promise.all([document.fonts.load(font(400, 40), "가"), document.fonts.load(font(700, 40), "가")]); await document.fonts.ready; } catch { /* draw with what is there */ }
};

// the slow part, once per record: a frame per step and the cover photo (-389: the cover the user chose on the recipe card is the SNS cover too)
export async function loadFrames(rec: Rec, videoUri: string | null): Promise<Frames> {
  const frames = await grabFrames(rec, videoUri);
  const chosen = rec.coverPhoto ? await imageCanvas(rec.coverPhoto) : rec.cover != null ? frames[rec.cover] ?? null : null;
  return { frames, chosen };
}

// ---------- drawing helpers ----------
function canvas(): [HTMLCanvasElement, G] {
  const c = document.createElement("canvas");
  c.width = W; c.height = H;
  return [c, c.getContext("2d")!];
}
// object-fit: cover into a w×h box at (x, y)
function cover(g: G, src: HTMLCanvasElement, x: number, y: number, w: number, h: number) {
  const r = Math.max(w / src.width, h / src.height), dw = src.width * r, dh = src.height * r;
  g.save(); g.beginPath(); g.rect(x, y, w, h); g.clip();
  g.drawImage(src, x + (w - dw) / 2, y + (h - dh) / 2, dw, dh); g.restore();
}
function placeholder(g: G, x: number, y: number, w: number, h: number, i: number) {
  g.fillStyle = ["#f2c79a", "#b9d48f", "#e8875f", "#f3d58b", "#b8855a", "#d4875f"][i % 6]; g.fillRect(x, y, w, h);
}
const photo = (g: G, f: Src, x: number, y: number, w: number, h: number, i: number) => (f ? cover(g, f, x, y, w, h) : placeholder(g, x, y, w, h, i));
function rr(g: G, x: number, y: number, w: number, h: number, r: number) { g.beginPath(); g.roundRect(x, y, w, h, r); }
function wrap(g: G, text: string, maxW: number) {
  const lines: string[] = [];
  let line = "";
  for (const w of text.split(" ")) {
    const t = line ? `${line} ${w}` : w;
    if (g.measureText(t).width > maxW && line) { lines.push(line); line = w; } else line = t;
  }
  if (line) lines.push(line);
  return lines;
}
// the biggest size (down to min) at which the text fits in maxLines lines of maxW
function fitLines(g: G, t: string, maxW: number, size: number, min: number, weight: number, maxLines: number) {
  for (let s = size; s >= min; s -= 4) {
    g.font = font(weight, s);
    const ls = wrap(g, t, maxW);
    if (ls.length <= maxLines && ls.every((l) => g.measureText(l).width <= maxW)) return { lines: ls, size: s };
  }
  g.font = font(weight, min);
  return { lines: wrap(g, t, maxW).slice(0, maxLines), size: min };
}
type T = { size: number; weight?: number; color: string; align?: CanvasTextAlign; stroke?: string; strokeK?: number; glow?: string; shadow?: boolean; spacing?: number };
function text(g: G, s: string, x: number, y: number, o: T) {
  g.save();
  g.font = font(o.weight ?? 800, o.size);
  g.textAlign = o.align ?? "left";
  (g as unknown as { letterSpacing: string }).letterSpacing = o.spacing ? `${o.spacing}px` : "0px";
  if (o.stroke) { g.lineJoin = "round"; g.lineWidth = Math.max(5, o.size * (o.strokeK ?? 0.2)); g.strokeStyle = o.stroke; g.strokeText(s, x, y); }
  if (o.shadow) { g.shadowColor = "rgba(0,0,0,.55)"; g.shadowBlur = 16; g.shadowOffsetY = 2; }
  if (o.glow) { g.shadowColor = o.glow; g.shadowBlur = Math.max(18, o.size * 0.45); g.fillStyle = o.color; g.fillText(s, x, y); g.fillText(s, x, y); }
  else { g.fillStyle = o.color; g.fillText(s, x, y); }
  g.restore();
}
const textW = (g: G, s: string, size: number, weight = 800, spacing = 0) => { g.save(); g.font = font(weight, size); (g as unknown as { letterSpacing: string }).letterSpacing = spacing ? `${spacing}px` : "0px"; const w = g.measureText(s).width; g.restore(); return w; };
function fadeDown(g: G, y0: number, alpha: number) {
  if (alpha <= 0) return;
  const gr = g.createLinearGradient(0, y0, 0, H);
  for (const [at, k] of SHADE_STOPS) gr.addColorStop(at, `rgba(0,0,0,${(k * alpha).toFixed(3)})`);   // soft at the top, deepest where the title sits
  g.fillStyle = gr; g.fillRect(0, y0, W, H - y0);
}
function fadeUp(g: G, y1: number, alpha: number) {
  const gr = g.createLinearGradient(0, 0, 0, y1);
  gr.addColorStop(0, `rgba(0,0,0,${alpha})`); gr.addColorStop(1, "rgba(0,0,0,0)");
  g.fillStyle = gr; g.fillRect(0, 0, W, y1);
}
const rule = (g: G, x: number, y: number, w: number, color: string, h = 6) => { g.fillStyle = color; g.fillRect(x, y, w, h); };
function pill(g: G, x: number, y: number, t: string, bg: string, fg: string, size: number) {
  g.font = font(700, size);
  const w = g.measureText(t).width + size * 1.4, h = size * 1.9;
  g.fillStyle = bg; rr(g, x, y, w, h, h / 2); g.fill();
  g.fillStyle = fg; g.textBaseline = "middle"; g.textAlign = "left"; g.fillText(t, x + size * 0.7, y + h / 2); g.textBaseline = "alphabetic";
  return w;
}
// a white sheet turned a little, with a soft shadow; draw() paints in coordinates centred on the sheet
function sheet(g: G, cx: number, cy: number, w: number, h: number, rot: number, draw: () => void, color = "#FFFFFF") {
  g.save(); g.translate(cx, cy); g.rotate(rot);
  g.shadowColor = "rgba(0,0,0,.28)"; g.shadowBlur = 44; g.shadowOffsetY = 20;
  g.fillStyle = color; rr(g, -w / 2, -h / 2, w, h, 8); g.fill();
  g.shadowColor = "transparent"; g.shadowBlur = 0; g.shadowOffsetY = 0;
  draw(); g.restore();
}
const jpeg = (c: HTMLCanvasElement) => new Promise<string>((r) => c.toBlob((b) => r(URL.createObjectURL(b!)), "image/jpeg", 0.9));
const safe = (s: string) => s.replace(/[\\/:*?"<>|]/g, "");

// ---------- 1. cover ----------
function drawCover(g: G, c: CoverCard, sk: CardSkin, src: Src) {
  const cv = sk.cover, P = sk.pal;
  if (cv.kind === "paper") {
    // 폴라로이드: cream table, a white print turned a little, the square photo and the caption written under it
    g.fillStyle = P.bg; g.fillRect(0, 0, W, H);
    sheet(g, 540, 660, 900, 1130, -0.025, () => {
      if (src) cover(g, src, -410, -525, 820, 820); else placeholder(g, -410, -525, 820, 820, 5);
      if (c.kicker) text(g, c.kicker, 0, 340, { size: 28, weight: 800, color: P.accent, align: "center", spacing: 5 });
      const t = fitLines(g, c.title, 800, 76, 40, 800, 1);
      text(g, t.lines[0], 0, 418, { size: t.size, weight: 800, color: cv.title, align: "center" });
      text(g, c.pills.map((p) => p.text).join(" · "), 0, 474, { size: 30, weight: 600, color: P.muted, align: "center" });
      if (c.note) text(g, wrap(g, c.note, 800)[0], 0, 520, { size: 30, weight: 500, color: P.body, align: "center" });
    });
    text(g, c.cta, W / 2, 1300, { size: 40, weight: 800, color: P.accent, align: "center", spacing: 2 });
    return;
  }
  photo(g, src, 0, 0, W, H, 5);
  if (cv.shade) { g.fillStyle = `rgba(0,0,0,${cv.shade})`; g.fillRect(0, 0, W, H); }
  fadeDown(g, 480, cv.fade);
  if (cv.frame === "line") { g.strokeStyle = "rgba(255,255,255,.92)"; g.lineWidth = 5; g.strokeRect(44, 44, W - 88, H - 88); }
  const left = cv.align === "left", x = left ? 88 : W / 2, al: CanvasTextAlign = left ? "left" : "center", ruled = cv.frame === "rules";
  const t = fitLines(g, c.title, W - 176 - (cv.sticker ? 90 : 0), ruled ? 120 : 108, 56, 900, 2);
  // the title block sits higher when a rule pair or a sticker has to fit between it and the one-line note
  const lh = Math.round(t.size * 1.14), lastBase = ruled ? (c.note ? 1096 : 1158) : cv.sticker ? (c.note ? 1108 : 1160) : c.note ? 1148 : 1196, firstBase = lastBase - (t.lines.length - 1) * lh;
  const top = firstBase - t.size * 0.84, bottom = lastBase + t.size * 0.28;
  if (ruled) { rule(g, 60, top - 34, W - 120, cv.pill[0]); rule(g, 60, bottom + 28, W - 120, cv.pill[0]); }
  // what stacks above the title: a small line, then the time / level / servings pills
  let yb = top - (ruled ? 62 : 34);
  if (c.kicker) { text(g, c.kicker, x, yb, { size: 34, weight: 800, color: cv.pill[0], align: al, spacing: 4, shadow: true }); yb -= 34 + 28; }
  {
    const size = 30, ws = c.pills.map((p) => textW(g, p.text, size, 700) + size * 1.4), total = ws.reduce((a, b) => a + b, 0) + 12 * (ws.length - 1);
    let px = left ? x : (W - total) / 2;
    c.pills.forEach((p, i) => { pill(g, px, yb - size * 1.9, p.text, p.hot ? cv.pill[0] : "rgba(255,255,255,.92)", p.hot ? cv.pill[1] : "#1d1814", size); px += ws[i] + 12; });
  }
  g.save();
  if (cv.sticker) {
    // 스티커 라벨: a yellow sticker, turned a little, under the title
    const bw = Math.max(...t.lines.map((l) => textW(g, l, t.size, 900))) + 96, bh = t.lines.length * lh + 56, cy = (top + bottom) / 2;
    g.translate(W / 2, cy); g.rotate(-0.05); g.translate(-W / 2, -cy);
    g.shadowColor = "rgba(0,0,0,.3)"; g.shadowBlur = 24; g.shadowOffsetY = 10;
    g.fillStyle = "#FFE14D"; rr(g, W / 2 - bw / 2, cy - bh / 2, bw, bh, 40); g.fill();
    g.shadowColor = "transparent"; g.shadowBlur = 0; g.shadowOffsetY = 0;
    g.strokeStyle = "#111111"; g.lineWidth = 9; g.stroke();
  }
  t.lines.forEach((l, i) => text(g, l, x, firstBase + i * lh, { size: t.size, weight: 900, color: cv.title, align: al, stroke: cv.stroke, glow: cv.glow, shadow: !cv.sticker && !cv.glow }));
  g.restore();
  if (c.note) { g.font = font(500, 36); text(g, wrap(g, c.note, W - 176)[0], x, ruled ? bottom + 88 : 1218, { size: 36, weight: 500, color: "rgba(255,255,255,.92)", align: al, shadow: true }); }
  text(g, c.cta, x, 1282, { size: 34, weight: 700, color: "#FFFFFF", align: al, spacing: ruled ? 6 : 0, shadow: true });
}

// ---------- 2. ingredients ----------
function drawIngr(g: G, c: IngrCard, sk: CardSkin, src: Src) {
  const P = sk.pal, ig = sk.ingr;
  g.fillStyle = P.bg; g.fillRect(0, 0, W, H);
  if (ig.rules) rule(g, 64, 96, W - 128, P.accent);
  const yk = ig.rules ? 190 : 140;
  if (c.kicker) text(g, c.kicker, 64, yk, { size: 34, weight: 800, color: P.accent, spacing: 3 });
  const hs = fitLines(g, c.head, W - 128, 76, 44, 900, 1), yh = c.kicker ? yk + 92 : yk + 74;
  text(g, hs.lines[0], 64, yh, { size: hs.size, weight: 900, color: P.ink });
  if (ig.rules) rule(g, 64, yh + 38, W - 128, P.accent);
  const list = c.items, gap = list.length <= 6 ? 92 : 64, size = list.length <= 6 ? 52 : 42, y0 = ig.rules ? yh + 130 : 350;
  if (ig.rail && list.length > 1) { g.fillStyle = P.track; g.fillRect(80, y0 - size * 0.32, 5, (list.length - 1) * gap); }
  const tx = ig.bullet === "num" ? 134 : 112;
  list.forEach((x, i) => {
    const y = y0 + i * gap, cy = y - size * 0.32;
    g.fillStyle = P.accent;
    if (ig.bullet === "dot") { g.beginPath(); g.arc(82, cy, 10, 0, Math.PI * 2); g.fill(); }
    else if (ig.bullet === "square") { rr(g, 66, cy - 10, 20, 20, 5); g.fill(); }
    else if (ig.bullet === "bar") g.fillRect(64, cy - 4, 32, 8);
    else { g.beginPath(); g.arc(84, cy, 27, 0, Math.PI * 2); g.fill(); text(g, String(i + 1), 84, cy + 10, { size: 30, weight: 800, color: P.bg, align: "center" }); }
    text(g, x, tx, y, { size, weight: 600, color: P.ink });
  });
  if (c.more > 0) text(g, `외 ${c.more}가지`, 64, y0 + list.length * gap - 6, { size: 34, weight: 600, color: P.muted });
  if (src) { g.save(); rr(g, 64, 990, W - 128, 260, 28); g.clip(); cover(g, src, 64, 990, W - 128, 260); g.restore(); }
  if (c.mark) text(g, c.mark, 64, 1300, { size: 26, weight: 600, color: P.muted });
}

// ---------- 3. one card per step ----------
function progress(g: G, c: StepCard, sk: CardSkin) {
  const st = sk.step, n = c.total;
  if (st.progress === "bars") {
    const bw = Math.min(72, (W - 128 - (n - 1) * 10) / n), total = n * bw + (n - 1) * 10;
    for (let j = 0; j < n; j++) { g.fillStyle = j < c.filled ? st.pc : "rgba(255,255,255,.38)"; rr(g, (W - total) / 2 + j * (bw + 10), 56, bw, 14, 7); g.fill(); }
  } else if (st.progress === "dots") {
    const gapX = Math.min(48, (W - 200) / Math.max(1, n - 1)), total = (n - 1) * gapX, left = sk.cover.align === "left" || st.layout === "top";
    const x0 = left ? 76 : (W - total) / 2, y = st.layout === "top" ? 1296 : 1290;
    for (let j = 0; j < n; j++) {
      g.save();
      if (j < c.filled) { g.fillStyle = st.pc; if (st.noGlow) { g.shadowColor = st.pc; g.shadowBlur = 18; } g.beginPath(); g.arc(x0 + j * gapX, y, 12, 0, Math.PI * 2); g.fill(); }
      else { g.strokeStyle = st.layout === "top" ? sk.pal.track : "rgba(255,255,255,.5)"; g.lineWidth = 4; g.beginPath(); g.arc(x0 + j * gapX, y, 10, 0, Math.PI * 2); g.stroke(); }
      g.restore();
    }
  } else if (st.progress === "line") {
    const x0 = 84, x1 = W - 84, y = 1290, gapX = n > 1 ? (x1 - x0) / (n - 1) : 0;
    g.fillStyle = "rgba(255,255,255,.35)"; g.fillRect(x0, y - 3, x1 - x0, 6);
    g.fillStyle = st.pc; g.fillRect(x0, y - 3, gapX * (c.filled - 1), 6);
    for (let j = 0; j < n; j++) { g.fillStyle = j < c.filled ? st.pc : "#6a625a"; g.beginPath(); g.arc(x0 + j * gapX, y, j === c.i ? 17 : 11, 0, Math.PI * 2); g.fill(); }
  }
}

function drawStep(g: G, c: StepCard, sk: CardSkin, src: Src) {
  const st = sk.step, cv = sk.cover;
  if (st.layout === "top") return drawStepTop(g, c, sk, src);
  if (st.layout === "paper") return drawStepPaper(g, c, sk, src);
  photo(g, src, 0, 0, W, H, c.i);
  if (cv.shade) { g.fillStyle = `rgba(0,0,0,${cv.shade})`; g.fillRect(0, 0, W, H); }
  fadeDown(g, 400, Math.max(cv.fade, 0.62));
  if (st.progress === "bars" || st.noAt !== "stack") fadeUp(g, 320, 0.42);   // the bars and the big number up there must read on a bright picture too
  progress(g, c, sk);
  const left = cv.align === "left", x = left ? 84 : W / 2, al: CanvasTextAlign = left ? "left" : "center", maxW = W - 168;
  // bottom up: the sentence, the step name, the number
  const bar = st.progress === "dots" || st.progress === "line";
  g.font = font(500, 38);
  const body = wrap(g, c.body, maxW).slice(0, 2), bodyBase = bar ? 1196 : 1236, bodyTop = bodyBase - (body.length - 1) * 52;
  body.forEach((l, i) => text(g, l, x, bodyTop + i * 52, { size: 38, weight: 500, color: "rgba(255,255,255,.93)", align: al, shadow: true }));
  const lab = fitLines(g, c.label, maxW, 82, 52, 900, 2), lhl = Math.round(lab.size * 1.12);
  const labLast = bodyTop - (st.rules ? 96 : 66), labFirst = labLast - (lab.lines.length - 1) * lhl;
  lab.lines.forEach((l, i) => {
    const y = labFirst + i * lhl;
    if (st.cap === "marker") { const w = textW(g, l, lab.size, 900); g.fillStyle = "rgba(255,212,0,.96)"; g.fillRect(left ? x - 14 : x - w / 2 - 14, y - lab.size * 0.36, w + 28, lab.size * 0.4); }
    text(g, l, x, y, { size: lab.size, weight: 900, color: "#FFFFFF", align: al, stroke: cv.stroke, strokeK: st.cap === "marker" ? 0.09 : undefined, shadow: true });   // a thin edge keeps the yellow marker strip under the words visible
  });
  const labTop = labFirst - lab.size * 0.84;
  // the number
  if (st.noAt === "top-left") text(g, c.no, 76, 56 + st.noSize * 0.78, { size: st.noSize, weight: 900, color: st.noColor, shadow: true });
  else if (st.noAt === "top-center") text(g, c.no, W / 2, 130 + st.noSize * 0.78, { size: st.noSize, weight: 900, color: st.noColor, align: "center", glow: st.noGlow, spacing: 6 });
  else {
    const base = labTop - (st.rules ? 56 : 26) - (st.progress === "count" ? 6 : 0);
    text(g, c.no, x, base, { size: st.noSize, weight: 900, color: st.noColor, align: al, stroke: cv.stroke, glow: st.noGlow, shadow: true, spacing: st.noSize > 100 ? -6 : 1 });
    if (st.progress === "count") text(g, `/ ${c.total}`, x + textW(g, c.no, st.noSize, 900, -6) + 22, base, { size: Math.round(st.noSize * 0.3), weight: 800, color: st.pc, shadow: true });
    if (st.rules) { rule(g, 60, base - st.noSize * 0.84 - 34, W - 120, cv.pill[0], 4); rule(g, 60, labLast + 34, W - 120, cv.pill[0], 4); }
  }
  if (c.mark) text(g, c.mark, W - 64, 1328, { size: 22, weight: 600, color: "rgba(255,255,255,.75)", align: "right" });
}

// 스티커 라벨: the photo on top, the step name on a white sticker, the step number on a pink one
function drawStepTop(g: G, c: StepCard, sk: CardSkin, src: Src) {
  const st = sk.step, P = sk.pal;
  g.fillStyle = P.bg; g.fillRect(0, 0, W, H);
  photo(g, src, 0, 0, W, 880, c.i);
  const lab = fitLines(g, c.label, W - 128 - 90, 68, 44, 900, 2), lh = Math.round(lab.size * 1.14), bw = Math.max(...lab.lines.map((l) => textW(g, l, lab.size, 900))) + 90, bh = lab.lines.length * lh + 46;
  g.save(); g.translate(64, 1010 + bh / 2); g.rotate(-0.018);
  g.shadowColor = "rgba(0,0,0,.2)"; g.shadowBlur = 0; g.shadowOffsetX = 8; g.shadowOffsetY = 10;
  g.fillStyle = "#FFFFFF"; rr(g, 0, -bh / 2, bw, bh, 30); g.fill();
  g.shadowColor = "transparent"; g.shadowOffsetX = 0; g.shadowOffsetY = 0;
  g.strokeStyle = "#111111"; g.lineWidth = 8; g.stroke();
  lab.lines.forEach((l, i) => text(g, l, 45, -bh / 2 + 23 + lab.size * 0.86 + i * lh, { size: lab.size, weight: 900, color: "#111111" }));
  g.restore();
  const nw = textW(g, c.no, st.noSize, 900) + 64, nh = st.noSize * 1.7;
  g.save(); g.translate(64, 880); g.rotate(-0.045);
  g.shadowColor = "rgba(0,0,0,.28)"; g.shadowBlur = 16; g.shadowOffsetY = 6;
  g.fillStyle = P.accent; rr(g, 0, -nh / 2, nw, nh, nh / 2); g.fill();
  g.restore();
  g.save(); g.translate(64, 880); g.rotate(-0.045); text(g, c.no, 32, st.noSize * 0.36, { size: st.noSize, weight: 900, color: st.noColor }); g.restore();
  g.font = font(500, 36);
  wrap(g, c.body, W - 128).slice(0, 2).forEach((l, i) => text(g, l, 64, 1010 + bh + 62 + i * 48, { size: 36, weight: 500, color: P.body }));
  progress(g, c, sk);
  if (c.mark) text(g, c.mark, W - 64, 1324, { size: 22, weight: 600, color: P.muted, align: "right" });
}

// 폴라로이드: the photo as a square print on a white sheet, "3번째 컷 / 10" written under it
function drawStepPaper(g: G, c: StepCard, sk: CardSkin, src: Src) {
  const st = sk.step, P = sk.pal;
  g.fillStyle = P.bg; g.fillRect(0, 0, W, H);
  sheet(g, 540, 690, 900, 1130, 0.02, () => {
    if (src) cover(g, src, -410, -525, 820, 820); else placeholder(g, -410, -525, 820, 820, c.i);
    text(g, c.no, -410, 372, { size: st.noSize, weight: 800, color: st.noColor, spacing: 1 });
    const lab = fitLines(g, c.label, 820, 62, 38, 800, 1);
    text(g, lab.lines[0], -410, 444, { size: lab.size, weight: 800, color: P.ink });
    g.font = font(500, 32);
    text(g, wrap(g, c.body, 820)[0], -410, 500, { size: 32, weight: 500, color: P.body });
  });
  if (c.mark) text(g, c.mark, W - 64, 1324, { size: 22, weight: 600, color: P.muted, align: "right" });
}

// ---------- 4. the whole recipe on one page ----------
function drawSum(g: G, c: SumCard, sk: CardSkin, frames: Src[]) {
  const P = sk.pal;
  g.fillStyle = P.bg; g.fillRect(0, 0, W, H);
  text(g, c.head, 64, 110, { size: 32, weight: 800, color: P.accent, spacing: 2 });
  const ts = fitLines(g, c.title, W - 128, 68, 40, 900, 1);
  text(g, ts.lines[0], 64, 190, { size: ts.size, weight: 900, color: P.ink });
  text(g, c.meta, 64, 244, { size: 32, weight: 600, color: P.muted });
  const n = c.rows.length, rowH = Math.min(200, Math.floor(980 / n)), nw = Math.max(...c.rows.map((r) => textW(g, r.no, 30, 800)));
  c.rows.forEach((r, i) => {
    const y = 290 + i * rowH, th = rowH - 22, tw = Math.round(th * 1.33);
    photo(g, frames[i] ?? null, 64, y, tw, th, i);
    const nx = 64 + tw + 30, lx = nx + nw + 26, lab = fitLines(g, r.label, W - 64 - lx, Math.round(Math.min(40, th / 2.4)), 24, 700, 1);
    text(g, r.no, nx, y + th / 2 + 11, { size: 30, weight: 800, color: P.accent });
    text(g, lab.lines[0], lx, y + th / 2 + 13, { size: lab.size, weight: 700, color: P.ink });
  });
  if (c.mark) text(g, c.mark, 64, 1305, { size: 26, weight: 600, color: P.muted });
}

// the cards of one style, drawn from the frames taken once (loadFrames)
export async function makeCards(rec: Rec, fr: Frames, tone: Tone): Promise<CardImage[]> {
  if (!rec.steps.length) return [];
  await fontsReady();
  const { skin, cards } = cardSet(rec, tone), n = rec.steps.length;
  const last = fr.chosen || fr.frames[n - 1] || fr.frames.find(Boolean) || null, out: CardImage[] = [];
  for (const c of cards) {
    const [cv, g] = canvas();
    let name: string;
    if (c.kind === "cover") { drawCover(g, c, skin, last); name = `00a_${safe(rec.dish)}_표지.jpg`; }
    else if (c.kind === "ingr") { drawIngr(g, c, skin, last); name = `00b_${safe(rec.dish)}_재료.jpg`; }
    else if (c.kind === "step") { drawStep(g, c, skin, fr.frames[c.i] ?? null); name = `${String(c.i + 1).padStart(2, "0")}_${safe(c.label)}.jpg`; }
    else { drawSum(g, c, skin, fr.frames); name = `${String(n + 1).padStart(2, "0")}_한장레시피.jpg`; }
    out.push({ uri: await jpeg(cv), name });
  }
  return out;
}

// Web only: a vertical 9:16 short from the original video, recorded from a canvas in the browser
// (title over the finished dish, ~2.6 s of every step with a caption, ending card). Ported from the PWA.
// Phones get this from the server later (see short.ts).
import { call } from "./appsvc";
import { keyTime, mmss, shortWords } from "./domain";
import { shortExtras } from "./shortframes";
import { personaOf, type Persona, type Tone } from "./stylecore";
import type { Rec } from "./types";

export type Short = { uri: string; mime: string; name: string };
export const shortSupported = () => typeof MediaRecorder !== "undefined" && !!HTMLCanvasElement.prototype.captureStream;

const FONT = '"Pretendard Variable", Pretendard, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif';
const BRAND = "#c7403a";
const mins = (s: number) => Math.max(1, Math.round(s / 60));

// 크리에이터 스타일 (S15P31E109-398): the plain captions drawn in the browser itself when the server's cards are not available (see
// serverCards). S15P31E109-747: the designs are the server's (ShortRender.Look, drawn with the REATIC font that never leaves the server);
// this fallback only has the simple Pretendard captions of the six speech styles, so a design uses those of the style it inherits (PERSONA).
type Look = { step: number; cap: string; capSize: number; stroke: number; pill: string | null; box: boolean; badge: boolean; hook: string; fade: boolean };
const LOOKS: Record<Persona, Look> = {
  speed: { step: 1.8, cap: "#fff", capSize: 56, stroke: 4, pill: "#e53935", box: false, badge: false, hook: "#fff", fade: true },
  vlog: { step: 3.2, cap: "#fff", capSize: 40, stroke: 0, pill: null, box: false, badge: false, hook: "#fff", fade: true },
  diet: { step: 2.4, cap: "#fff", capSize: 52, stroke: 4, pill: "#2e9e5b", box: false, badge: true, hook: "#fff", fade: true },
  meme: { step: 2.0, cap: "#fff", capSize: 62, stroke: 6, pill: "#7b3fe4", box: false, badge: false, hook: "#fff", fade: true },
  info: { step: 2.6, cap: "#fff", capSize: 56, stroke: 0, pill: BRAND, box: false, badge: false, hook: "#fff", fade: true },
  story: { step: 3.0, cap: "#fff", capSize: 44, stroke: 0, pill: null, box: true, badge: false, hook: "#fff", fade: false },
};
// The style's cards drawn by the server (ShortRender, S15P31E109-398), so the browser and the phone share one design.
// null (offline, not signed in, more than 10 steps): fall back to the simple captions drawn here (Pretendard only: no REATIC font in the browser).
// S15P31E109-747: the eight designs (레트로 예능, 매거진 커버, 네온 야식, 큰 숫자 카운터, 스티커 라벨, 폴라로이드, 진행 타임라인, 와이드 스트레치) come the same
// way, as PNG cards with the progress (the retro bar, the timeline dots) already drawn in. The answer also says where the footage goes
// (box: the polaroid look keeps it in the square photo box, null = the whole screen) and which progress bar to draw over the video
// (bar: its colour, null = none, which is every design now; undefined = an older server, the red bar as before).
type Cards = { step: number; imgs: HTMLImageElement[]; bar?: string | null; barH?: number; box?: { x: number; y: number; w: number; h: number } | null };
async function serverCards(rec: Rec, tone: Tone, cta: string): Promise<Cards | null> {
  if (rec.steps.length > 10) return null;
  try {
    const x = shortExtras(rec, rec.steps);
    const r = await call("/publish/short/cards", { method: "POST", body: JSON.stringify({
      dish: rec.dish, minutes: mins(rec.duration), labels: rec.steps.map((st) => st.label.replace(/\s*\(뒤\)$/, "")),
      // hook: only what the person wrote (S15P31E109-747); empty lets the design write its own line (a made-up "…단계별 요리 기록" used to be sent)
      mark: rec.mark !== false, style: tone, hook: x.note, cta, level: x.level, serv: x.serv, date: x.date, at: x.at.map(Number) }) });
    if (r.caption_facts_version !== 1) return null;
    const imgs = await Promise.all((r.cards as string[]).map((src) => new Promise<HTMLImageElement>((ok, bad) => {
      const im = new Image(); im.onload = () => ok(im); im.onerror = bad; im.src = src;
    })));
    return { step: r.step, imgs, bar: r.bar, barH: r.bar_height, box: r.box };
  } catch { return null; }
}
// safe zone (research §2.2): clear of YouTube's right-hand buttons and the bottom channel/caption area
const SAFE_X = 48;
function say(g: CanvasRenderingContext2D, t: string, x: number, y: number, color: string, stroke: number) {
  if (stroke > 0) { g.lineJoin = "round"; g.lineWidth = stroke * 2; g.strokeStyle = "rgba(0,0,0,.9)"; g.strokeText(t, x, y); }
  else { g.fillStyle = "rgba(0,0,0,.43)"; g.fillText(t, x + 2, y + 3); }
  g.fillStyle = color; g.fillText(t, x, y);
}

function loadVideo(uri: string): Promise<HTMLVideoElement | null> {
  return new Promise((resolve) => {
    const v = document.createElement("video");
    v.muted = true; v.playsInline = true; v.preload = "auto"; v.src = uri;
    v.onloadeddata = () => resolve(v);
    v.onerror = () => resolve(null);
  });
}
const seek = (v: HTMLVideoElement, t: number) =>
  new Promise<void>((r) => { v.onseeked = () => r(); v.currentTime = Math.max(0, Math.min(t, v.duration - 0.1)); });

// object-fit: cover into a w x h box at (x, y); nothing is drawn outside the box
function cover(g: CanvasRenderingContext2D, v: HTMLVideoElement, w: number, h: number, x = 0, y = 0, fit: "contain" | "cover" = "contain") {
  const r = (fit === "cover" ? Math.max : Math.min)(w / v.videoWidth, h / v.videoHeight), dw = v.videoWidth * r, dh = v.videoHeight * r;
  g.save(); g.fillStyle = "#161616"; g.fillRect(x, y, w, h); g.beginPath(); g.rect(x, y, w, h); g.clip();
  g.drawImage(v, x + (w - dw) / 2, y + (h - dh) / 2, dw, dh);
  g.restore();
}
function wrap(g: CanvasRenderingContext2D, text: string, maxW: number) {
  const lines: string[] = [];
  let line = "";
  for (const w of text.split(" ")) {
    const t = line ? `${line} ${w}` : w;
    if (g.measureText(t).width > maxW && line) { lines.push(line); line = w; } else line = t;
  }
  if (line) lines.push(line);
  return lines;
}
function pill(g: CanvasRenderingContext2D, x: number, y: number, text: string, size: number, color = BRAND) {
  g.font = `700 ${size}px ${FONT}`;
  const w = g.measureText(text).width + size * 1.4, h = size * 1.9;
  g.fillStyle = color; g.beginPath(); g.roundRect(x, y, w, h, h / 2); g.fill();
  g.fillStyle = "#fff"; g.textBaseline = "middle"; g.fillText(text, x + size * 0.7, y + h / 2); g.textBaseline = "alphabetic";
}
function fade(g: CanvasRenderingContext2D, y0: number, y1: number, w: number, alpha: number) {
  const gr = g.createLinearGradient(0, y0, 0, y1);
  gr.addColorStop(0, "rgba(0,0,0,0)"); gr.addColorStop(1, `rgba(0,0,0,${alpha})`);
  g.fillStyle = gr; g.fillRect(0, y0, w, y1 - y0);
}

// takes as long as the result plays (steps x 2.6 s + about 3 s); null when the browser cannot record a canvas
export async function makeShort(rec: Rec, uri: string, onProgress?: (i: number, n: number) => void, tone: Tone = "retro", fit: "contain" | "cover" = "contain"): Promise<Short | null> {
  const v = await loadVideo(uri);
  if (!v || !shortSupported() || !rec.steps.length) return null;
  const look = LOOKS[personaOf(tone)], words = shortWords(rec, tone);
  const cards = await serverCards(rec, tone, words.cta);
  const W = 720, H = 1280, SEG = cards ? cards.step : look.step, n = rec.steps.length, CAP = H * 0.6;
  const c = document.createElement("canvas");
  c.width = W; c.height = H;
  const g = c.getContext("2d")!;
  const type = ["video/mp4;codecs=avc1,mp4a.40.2", "video/mp4", "video/webm;codecs=vp9,opus", "video/webm"].find((t) => MediaRecorder.isTypeSupported(t)) || "";
  const stream = c.captureStream(30);
  let audio: AudioContext | undefined, source: MediaElementAudioSourceNode | undefined, recorder: MediaRecorder | undefined;
  try {
    audio = new AudioContext();
    source = audio.createMediaElementSource(v);
    const destination = audio.createMediaStreamDestination();
    source.connect(destination);
    // 스피커에는 연결하지 않고 녹음 스트림에만 원본 소리를 넣는다.
    v.muted = false;
    await audio.resume();
    if (audio.state !== "running") throw new Error("화면을 눌러 소리를 허용한 뒤 다시 만들어 주세요.");
    destination.stream.getAudioTracks().forEach((t) => stream.addTrack(t));
    recorder = new MediaRecorder(stream, { ...(type ? { mimeType: type } : {}), videoBitsPerSecond: 4_000_000 });
  } catch (error) {
    stream.getTracks().forEach((t) => t.stop()); source?.disconnect();
    if (audio && audio.state !== "closed") await audio.close();
    v.pause(); v.removeAttribute("src"); v.load();
    throw error;
  }
  const mr = recorder;
  const chunks: Blob[] = [];
  mr.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
  const total = SEG * n + 3.2;
  let t0 = 0, label = "", idx = -1;
  const draw = () => {
    // the clean look keeps the footage in a box under its cream title area; the card covers the rest
    const box = cards?.box;
    if (box) { g.fillStyle = "#000"; g.fillRect(0, 0, W, H); cover(g, v, box.w, box.h, box.x, box.y, fit); } else cover(g, v, W, H, 0, 0, fit);
    const el = (performance.now() - t0) / 1000;
    if (cards) g.drawImage(cards.imgs[Math.min(idx + 1, cards.imgs.length - 1)], 0, 0, W, H);
    else if (idx === -1) { // the first seconds: the hook line, the dish, steps and minutes
      g.fillStyle = "rgba(0,0,0,.45)"; g.fillRect(0, 0, W, H);
      g.textAlign = "center";
      let y = H * 0.36;
      g.font = `900 60px ${FONT}`;
      const hl = wrap(g, words.hook, W - 100).slice(0, 2);
      hl.forEach((l, i) => say(g, l, W / 2, y + i * 74, look.hook, Math.max(4, look.stroke)));
      y += hl.length * 74 + 40;
      g.font = `700 40px ${FONT}`; say(g, rec.dish, W / 2, y, "#fff", 0);
      g.font = `600 30px ${FONT}`; say(g, `${n}단계 · 촬영 영상 ${mmss(rec.duration)}`, W / 2, y + 56, "#fff", 0);
      g.textAlign = "left";
    } else if (idx < n) { // step caption inside the safe zone, in the style's look
      if (look.fade) fade(g, H * 0.48, H, W, 0.78);
      if (look.badge && look.pill) pill(g, SAFE_X, 70, `촬영 영상 ${mmss(rec.duration)}`, 24, look.pill);
      let y = CAP;
      if (look.pill) { pill(g, SAFE_X, y, `STEP ${idx + 1}`, 28, look.pill); y += 28 * 1.9 + 16; }
      else { g.font = `600 26px ${FONT}`; say(g, String(idx + 1).padStart(2, "0"), SAFE_X, y + 26, "rgba(255,255,255,.86)", 0); y += 44; }
      g.font = `900 ${look.capSize}px ${FONT}`;
      const lines = wrap(g, label, W * 0.78).slice(0, 2), lh = look.capSize * 1.18;
      if (look.box) {
        const bw = Math.max(...lines.map((l) => g.measureText(l).width)) + 56, bh = lines.length * lh + 36;
        g.fillStyle = "rgba(0,0,0,.63)"; g.beginPath(); g.roundRect(SAFE_X - 8, y, bw, bh, 14); g.fill();
        lines.forEach((l, i) => say(g, l, SAFE_X + 20, y + 18 + look.capSize + i * lh, "#fff", 0));
      } else lines.forEach((l, i) => say(g, l, SAFE_X, y + look.capSize + i * lh, look.cap, look.stroke));
    } else { // ending: 완성!, the dish and the style's call to action
      g.fillStyle = "rgba(0,0,0,.55)"; g.fillRect(0, 0, W, H);
      g.textAlign = "center";
      g.font = `900 68px ${FONT}`; say(g, "완성!", W / 2, 560, look.hook, Math.max(4, look.stroke));
      g.font = `700 40px ${FONT}`; say(g, rec.dish, W / 2, 630, "#fff", 0);
      g.font = `700 32px ${FONT}`;
      const cw = g.measureText(words.cta).width + 56;
      g.fillStyle = look.pill || "rgba(255,255,255,.24)"; g.beginPath(); g.roundRect(W / 2 - cw / 2, 700, cw, 64, 32); g.fill();
      g.fillStyle = "#fff"; g.textBaseline = "middle"; g.fillText(words.cta, W / 2, 732); g.textBaseline = "alphabetic";
      if (rec.mark) { g.font = `600 26px ${FONT}`; say(g, "쿠킹테이블로 만든 숏폼", W / 2, H * 0.8, "#fff", 0); }
      g.textAlign = "left";
    }
    // progress bar on top: the server says whether this look has one (A: yellow, story: red, the others none); an older server: red as before
    const bar = cards && cards.bar !== undefined ? cards.bar : BRAND, bh = cards?.barH || 8;
    if (bar) {
      g.fillStyle = "rgba(255,255,255,.3)"; g.fillRect(0, 0, W, bh);
      g.fillStyle = bar; g.fillRect(0, 0, W * Math.min(1, el / total), bh);
    }
    if (mr.state === "recording") requestAnimationFrame(draw);
  };
  const play = async (t: number, secs: number) => {
    await seek(v, t);
    await v.play();
    await new Promise((r) => setTimeout(r, secs * 1000));
    v.pause();
  };
  try {
  mr.start(); t0 = performance.now(); requestAnimationFrame(draw);
  idx = -1; await play(keyTime(rec.steps[n - 1]), 1.6);
  for (let i = 0; i < n; i++) {
    const s = rec.steps[i];
    idx = i; label = s.label; onProgress?.(i + 1, n);
    await play(Math.max(s.start, Math.min(keyTime(s) - SEG / 2, s.end - SEG)), SEG);
  }
  idx = n; await play(Math.max(0, rec.steps[n - 1].end - 1.6), 1.6);
  const done = new Promise((r) => (mr.onstop = r));
  mr.stop(); await done;
  const mime = mr.mimeType || "video/webm";
  return { uri: URL.createObjectURL(new Blob(chunks, { type: mime })), mime, name: `${rec.dish}_숏폼.${mime.includes("mp4") ? "mp4" : "webm"}` };
  } finally {
    v.pause(); if (mr.state !== "inactive") mr.stop();
    stream.getTracks().forEach((t) => t.stop()); source.disconnect(); await audio.close();
    v.removeAttribute("src"); v.load();
  }
}

// SNS 카드의 스타일별 디자인 (S15P31E109-747, 제품 책임자 신고: 스타일을 눌러도 카드가 거의 안 달라진다).
// 스타일 8가지마다 색·표지 처리·단계 카드 배치·단계 번호·진행 표시(막대·점·숫자·선)·마무리 문구가 다르다. 서버가 리틱체로 그리는 숏폼 시안 8가지와
// 같은 분위기를 클라이언트에서 Pretendard 로 그린다: 리틱체 글꼴 파일은 라이선스상 앱·웹으로 내보낼 수 없어서 이 카드에는 쓰지 않는다.
//
// 이 파일은 순수 데이터와 함수만 있다(그림도 저장소도 없음). cardSet(rec, tone) 이 카드 한 벌의 "명세"(어떤 카드에 어떤 글이 들어가는가)를 만들고,
// 웹 캔버스(snscards.web.ts)와 휴대폰 화면(SnsCards.tsx)이 같은 명세를 읽어 그린다. 그래서 단위 시험이 스타일마다 카드가 달라지는지 바로 확인한다.
import { facts, mmss, stepSaid } from "./domain";
import { fill, kitOf } from "./poststyle";
import { toneOf, type Tone } from "./stylecore";
import type { Rec } from "./types";

export type Palette = { bg: string; ink: string; body: string; muted: string; accent: string; track: string };

export type CardSkin = {
  pal: Palette;                                  // 글 카드(재료·한 장 레시피)와 단계 카드 아래쪽의 바탕·글자색
  cover: {
    kind: "photo" | "paper";                     // photo: 완성 사진 위에 글, paper: 폴라로이드 종이에 정사각형 사진
    shade: number;                               // 사진 전체를 어둡게(0~1): 사진 카드(표지·단계)에 같이 쓴다
    fade: number;                                // 아래쪽 어두운 그늘의 짙기(0~1)
    align: "left" | "center";                    // 사진 카드 글의 정렬
    title: string; stroke: string; glow: string; // 제목 색, 테두리색(없으면 ""), 빛번짐 색(없으면 "")
    sticker: boolean;                            // 제목을 기울어진 노란 스티커 위에
    kicker: string;                              // 제목 위 작은 글자({n} 단계 수, {dur} 촬영 길이, {brand} 앱 이름)
    pill: [string, string];                      // 촬영 시간 알약의 바탕·글자색. kicker 글자색도 바탕색을 쓴다
    frame: "none" | "line" | "rules";            // 흰 테두리 선 / 제목 위아래의 가는 줄 두 개
    cta: string;                                 // 맨 아래 한 줄
  };
  ingr: {
    kicker: string; head: string;                // 재료 카드의 작은 글자와 제목({n} 재료 가짓수)
    bullet: "dot" | "num" | "bar" | "square";    // 재료 앞 표시
    rail: boolean;                               // 표시들을 세로선으로 잇기(타임라인)
    rules: boolean;                              // 제목 위아래 가는 줄 두 개(와이드)
  };
  step: {
    layout: "full" | "top" | "paper";            // 사진이 카드 전체 | 위 65 % | 종이 위 정사각형
    no: string;                                  // 단계 번호 글({i} {nn} {n} {t})
    noSize: number; noColor: string; noGlow: string;   // 번호 크기(1080 폭 기준 px)·색·빛번짐 색
    noAt: "stack" | "top-left" | "top-center";   // 번호 자리: 제목 위에 쌓기 | 왼쪽 위 | 가운데 위
    progress: "bars" | "dots" | "count" | "line" | "none";   // 위쪽 막대 | 아래 점 | 번호 옆 "/ 10" | 아래 선 위의 점 | 없음
    pc: string;                                  // 진행 표시 색
    cap: "plain" | "marker" | "sticker";         // 단계 이름: 그냥 | 노란 마커 | 흰 스티커
    rules: boolean;                              // 번호와 단계 이름 위아래의 가는 줄 두 개(와이드)
  };
  sum: { head: string; row: string };            // 한 장 레시피의 제목과 줄 번호 글
};

const pal = (bg: string, ink: string, body: string, muted: string, accent: string, track: string): Palette => ({ bg, ink, body, muted, accent, track });

export const SKINS: Record<Tone, CardSkin> = {
  retro: {
    pal: pal("#FFFBE6", "#161616", "#3D3A2E", "#7A6A1E", "#C98A00", "#EBDDA0"),
    cover: { kind: "photo", shade: 0.12, fade: 0.92, align: "center", title: "#FFD400", stroke: "#000000", glow: "", sticker: false, kicker: "오늘의 요리", pill: ["#FFD400", "#111111"], frame: "none", cta: "저장하고 따라 해요!" },
    ingr: { kicker: "오늘의 재료", head: "재료 대공개!", bullet: "square", rail: false, rules: false },
    step: { layout: "full", no: "STEP {nn}", noSize: 66, noColor: "#FFD400", noGlow: "", noAt: "stack", progress: "bars", pc: "#FFD400", cap: "marker", rules: false },
    sum: { head: "한 장 요약", row: "STEP {nn}" },
  },
  magazine: {
    pal: pal("#FFFFFF", "#111111", "#333333", "#777777", "#111111", "#DCDCDC"),
    cover: { kind: "photo", shade: 0.15, fade: 0.5, align: "left", title: "#FFFFFF", stroke: "", glow: "", sticker: false, kicker: "{brand}", pill: ["#FFFFFF", "#111111"], frame: "line", cta: "다음 호에서 만나요" },
    ingr: { kicker: "재료", head: "INGREDIENTS", bullet: "bar", rail: false, rules: false },
    step: { layout: "full", no: "{nn}", noSize: 230, noColor: "#FFFFFF", noGlow: "", noAt: "top-left", progress: "none", pc: "#FFFFFF", cap: "plain", rules: false },
    sum: { head: "STEPS", row: "No.{nn}" },
  },
  neon: {
    pal: pal("#0F0A1F", "#FFFFFF", "#CFC6EE", "#9A8FC4", "#FF4FC0", "#3A2D66"),
    cover: { kind: "photo", shade: 0.45, fade: 0.5, align: "center", title: "#FFFFFF", stroke: "", glow: "#28E7FF", sticker: false, kicker: "야식 타임", pill: ["#FF4FC0", "#FFFFFF"], frame: "none", cta: "오늘도 맛있게" },
    ingr: { kicker: "야식 재료", head: "재료", bullet: "dot", rail: false, rules: false },
    step: { layout: "full", no: "{nn}", noSize: 210, noColor: "#FFFFFF", noGlow: "#FF4FC0", noAt: "top-center", progress: "dots", pc: "#FF4FC0", cap: "plain", rules: false },
    sum: { head: "한 장 레시피", row: "{nn}" },
  },
  counter: {
    pal: pal("#FFF8F2", "#241710", "#5B4A3F", "#8A7364", "#E8631A", "#F4DCCB"),
    cover: { kind: "photo", shade: 0, fade: 0.9, align: "left", title: "#FFFFFF", stroke: "", glow: "", sticker: false, kicker: "{n}단계 레시피", pill: ["#E8631A", "#FFFFFF"], frame: "none", cta: "1부터 따라 해요" },
    ingr: { kicker: "먼저 준비", head: "재료 {n}가지", bullet: "num", rail: false, rules: false },
    step: { layout: "full", no: "{i}", noSize: 360, noColor: "#FF7A2F", noGlow: "", noAt: "stack", progress: "count", pc: "#FFFFFF", cap: "plain", rules: false },
    sum: { head: "{n}단계 한눈에", row: "{i}" },
  },
  sticker: {
    pal: pal("#FFF3B0", "#111111", "#3A3320", "#6E5F20", "#E0457B", "#F2D98C"),
    cover: { kind: "photo", shade: 0.05, fade: 0.5, align: "center", title: "#111111", stroke: "", glow: "", sticker: true, kicker: "", pill: ["#E0457B", "#FFFFFF"], frame: "none", cta: "저장하고 따라 해요" },
    ingr: { kicker: "스티커", head: "재료 스티커", bullet: "dot", rail: false, rules: false },
    step: { layout: "top", no: "STEP {i}", noSize: 46, noColor: "#FFFFFF", noGlow: "", noAt: "stack", progress: "dots", pc: "#E0457B", cap: "sticker", rules: false },
    sum: { head: "스티커북", row: "{i}" },
  },
  polaroid: {
    pal: pal("#F6EFE6", "#2B1D14", "#5B4636", "#7A6656", "#B04A1D", "#E3D8C8"),
    cover: { kind: "paper", shade: 0, fade: 0, align: "center", title: "#2B1D14", stroke: "", glow: "", sticker: false, kicker: "{brand}", pill: ["#B04A1D", "#FFFFFF"], frame: "none", cta: "오늘의 앨범" },
    ingr: { kicker: "그날의", head: "그날의 재료", bullet: "bar", rail: false, rules: false },
    step: { layout: "paper", no: "{i}번째 컷 / {n}", noSize: 46, noColor: "#B04A1D", noGlow: "", noAt: "stack", progress: "none", pc: "#B04A1D", cap: "plain", rules: false },
    sum: { head: "오늘의 앨범", row: "{i}" },
  },
  timeline: {
    pal: pal("#211E1B", "#FFFFFF", "#D6CEC6", "#A39A91", "#FF7A2F", "#4A443E"),
    cover: { kind: "photo", shade: 0.1, fade: 0.85, align: "left", title: "#FFFFFF", stroke: "", glow: "", sticker: false, kicker: "0:00 ~ {dur}", pill: ["#FF7A2F", "#111111"], frame: "none", cta: "타임라인으로 따라 해요" },
    ingr: { kicker: "0:00 이전", head: "재료 준비", bullet: "dot", rail: true, rules: false },
    step: { layout: "full", no: "{i}단계 · {t}", noSize: 50, noColor: "#FF7A2F", noGlow: "", noAt: "stack", progress: "line", pc: "#FF7A2F", cap: "plain", rules: false },
    sum: { head: "타임라인", row: "{t}" },
  },
  wide: {
    pal: pal("#0E0E0E", "#FFFFFF", "#CFCFCF", "#9A9A9A", "#FFD400", "#3A3A3A"),
    cover: { kind: "photo", shade: 0, fade: 0.75, align: "center", title: "#FFFFFF", stroke: "#111111", glow: "", sticker: false, kicker: "", pill: ["#FFD400", "#111111"], frame: "rules", cta: "{brand}" },
    ingr: { kicker: "", head: "INGREDIENTS", bullet: "bar", rail: false, rules: true },
    step: { layout: "full", no: "STEP {nn}", noSize: 56, noColor: "#FFD400", noGlow: "", noAt: "stack", progress: "none", pc: "#FFD400", cap: "plain", rules: true },
    sum: { head: "STEP 한눈에", row: "STEP {nn}" },
  },
};

export const skinOf = (tone: Tone): CardSkin => SKINS[toneOf(tone)];

// 사진 아래쪽 그늘(숏폼 시안의 부드러운 아래쪽 그늘과 같은 모양): 위는 옅고 아래로 갈수록 빨리 짙어져서 제목이 놓이는 아래쪽 4분의 1이 가장 어둡다.
// t = 0(그늘이 시작하는 곳)~1(카드 맨 아래), A = 맨 아래의 짙기(0~1). 웹 캔버스는 이 점들로 그라데이션을, 휴대폰은 같은 값으로 겹친 층의 짙기를 정한다.
export const SHADE_STOPS: [number, number][] = [[0, 0], [0.4, 0.35], [0.7, 0.78], [1, 1]];
export function shadeAt(t: number, A: number): number {
  const x = Math.min(1, Math.max(0, t));
  for (let i = 1; i < SHADE_STOPS.length; i++) {
    const [x0, y0] = SHADE_STOPS[i - 1], [x1, y1] = SHADE_STOPS[i];
    if (x <= x1) return A * (y0 + ((x - x0) / (x1 - x0)) * (y1 - y0));
  }
  return A;
}

// ---------- 카드 한 벌의 명세 ----------
export type Pill = { text: string; hot: boolean };   // hot: 스타일의 알약 색, 아니면 흰 알약
export type CoverCard = { kind: "cover"; kicker: string; title: string; note: string; pills: Pill[]; cta: string };
export type IngrCard = { kind: "ingr"; kicker: string; head: string; items: string[]; more: number; mark: string };
export type StepCard = { kind: "step"; i: number; n: number; no: string; label: string; body: string; filled: number; total: number; mark: string };
export type SumCard = { kind: "sum"; head: string; title: string; meta: string; rows: { no: string; label: string }[]; mark: string };
export type CardSpec = CoverCard | IngrCard | StepCard | SumCard;
export type CardSet = { tone: Tone; skin: CardSkin; cards: CardSpec[] };

const BRAND = "COOKING TABLE", NO_BRAND = "RECIPE";

// 이 기록을 이 스타일로 만든 카드 한 벌. 표지, (사람이 재료를 적었을 때만) 재료, 단계마다 한 장, 한 장 레시피.
// 글은 요리 이름·단계 이름·길이·사람이 쓴 정보뿐이고 스타일의 틀(skin)과 말투(kit)만 다르다. 모델 호출 없음.
export function cardSet(rec: Rec, tone: Tone): CardSet {
  const skin = skinOf(tone), kit = kitOf(tone), f = facts(rec), n = f.n, dur = mmss(rec.duration);
  const mark = rec.mark ? "쿠킹테이블로 만든 레시피" : "";
  // {brand}: the app's name only when the user left the brand mark on (rec.mark), else a plain word
  const sub = (t: string, extra: { n?: number } = {}) => fill(t.replace(/\{brand\}/g, rec.mark ? BRAND : NO_BRAND), { n, dur, ...extra });
  const cards: CardSpec[] = [];
  const pills: Pill[] = [{ text: `촬영 ${dur}`, hot: true }, ...(f.level ? [{ text: `난이도 ${f.level}`, hot: false }] : []), ...(f.serv ? [{ text: `${f.serv}인분`, hot: false }] : [])];
  cards.push({ kind: "cover", kicker: sub(skin.cover.kicker), title: rec.dish, note: f.note, pills, cta: sub(skin.cover.cta) });
  if (f.ingr.length) {
    const items = f.ingr.slice(0, 10);
    cards.push({ kind: "ingr", kicker: sub(skin.ingr.kicker), head: sub(skin.ingr.head, { n: f.ingr.length }) + (f.serv ? ` · ${f.serv}인분` : ""), items, more: f.ingr.length - items.length, mark });
  }
  rec.steps.forEach((s, i) => {
    cards.push({ kind: "step", i, n, no: fill(skin.step.no, { i: i + 1, n, t: mmss(s.start) }), label: s.label, body: stepSaid(s.label, s.start, s.end, kit.reg), filled: i + 1, total: n, mark: rec.mark ? "쿠킹테이블" : "" });
  });
  cards.push({
    kind: "sum", head: sub(skin.sum.head), title: rec.dish,
    meta: [`촬영 ${dur}`, `${n}단계`, f.level, f.serv && `${f.serv}인분`].filter(Boolean).join(" · "),
    rows: rec.steps.map((s, i) => ({ no: fill(skin.sum.row, { i: i + 1, n, t: mmss(s.start) }), label: s.label })), mark,
  });
  return { tone, skin, cards };
}

// ---------- 휴대폰 화면용: 글 크기 맞추기 ----------
// 휴대폰은 글을 그리기 전에 폭을 잴 수 없어서(웹 캔버스는 잰다) 글자 폭을 어림한다: 한글·한자 1em, 공백 0.3em, 그 밖(숫자·영문) 0.6em.
export const emOf = (t: string) => [...t].reduce((a, ch) => a + (/[ㄱ-ㆎ가-힣一-鿿]/.test(ch) ? 1 : ch === " " ? 0.3 : 0.6), 0);
function wrapEm(t: string, cap: number): string[] {
  const out: string[] = [];
  let line = "";
  for (const w of t.split(" ")) {
    const x = line ? `${line} ${w}` : w;
    if (emOf(x) > cap && line) { out.push(line); line = w; } else line = x;
  }
  if (line) out.push(line);
  return out;
}
// 폭 maxW(1080 폭 기준 px)에 maxLines 줄 안으로 들어가는 가장 큰 글자 크기(min 까지)와 줄 나눔
export function fitText(t: string, maxW: number, base: number, min: number, maxLines: number): { lines: string[]; size: number } {
  for (let s = base; s >= min; s -= 4) {
    const ls = wrapEm(t, maxW / s);
    if (ls.length <= maxLines && ls.every((l) => emOf(l) <= maxW / s)) return { lines: ls, size: s };
  }
  return { lines: wrapEm(t, maxW / min).slice(0, maxLines), size: min };
}

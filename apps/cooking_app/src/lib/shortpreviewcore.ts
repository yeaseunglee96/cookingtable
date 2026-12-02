// 숏폼 스타일 카드에 '내 영상 장면' (0.4.17, 장효준 2026-11-22 최종 미리보기 (b)): 스타일 카드가 모두 같은 파스타 샘플 사진이 아니라, 이 기록의 단계 사진 위에
// 서버가 그린 그 스타일의 단계 카드(POST /publish/short/cards, ShortRender — 웹 숏폼이 영상 위에 얹는 바로 그 투명 PNG)를 얹어 보여 준다.
// 이 파일은 순수 규칙(무엇을 보내고, 어느 단계를 보여 줄지)만 둔다. 보내고 받는 것은 shortpreview.ts.
// 서버 쪽은 바꾸지 않는다: 이미 있는 웹용 카드 요청을 그대로 쓴다(보내는 값도 short.web.ts 와 같다).
import { shortExtras } from "./shortframes";
import { TONES, type Tone } from "./stylecore";
import type { Rec, Step } from "./types";

/** the server draws cards for 1~10 steps (ShortRender.MAX_STEPS) */
export const PREVIEW_MAX_STEPS = 10;
/** the card PNGs are 720×1280 (ShortRender.W/H); a look's box (폴라로이드의 사진 칸) is in that space */
export const CARD_W = 720, CARD_H = 1280;
export type PreviewBox = { x: number; y: number; w: number; h: number };

/** the body of POST /publish/short/cards, the same as the web short sends (short.web.ts serverCards) */
export function previewBody(rec: Pick<Rec, "dish" | "duration" | "steps" | "mark" | "info" | "date">, tone: Tone) {
  const x = shortExtras(rec, rec.steps);
  return {
    dish: rec.dish, minutes: Math.max(1, Math.round(rec.duration / 60)),
    labels: rec.steps.map((st) => st.label.replace(/\s*\(뒤\)$/, "")),
    mark: rec.mark !== false, style: tone, hook: x.note, cta: "", level: x.level, serv: x.serv, date: x.date, at: x.at.map(Number),
  };
}

/** a record that can show its own scenes: a name, 1~10 steps, and at least one step photo that is still on the phone */
export function previewable(rec: Pick<Rec, "dish" | "steps" | "sample">, alive: (uri: string | undefined) => boolean): boolean {
  return !!rec.dish?.trim() && rec.dish.trim().length <= 40 && rec.steps.length > 0 && rec.steps.length <= PREVIEW_MAX_STEPS && rec.steps.some((s) => alive(s.thumb));
}

/**
 * which step a style's card shows: the steps that have a photo are spread over the eight styles, so neighbouring cards show different scenes
 * (시안: 3·5·7단계). -1 = no step has a photo.
 */
export function previewStep(steps: Pick<Step, "thumb">[], tone: Tone, alive: (uri: string | undefined) => boolean): number {
  const withPhoto = steps.map((s, i) => (alive(s.thumb) ? i : -1)).filter((i) => i >= 0);
  if (!withPhoto.length) return -1;
  const t = Math.max(0, TONES.findIndex(([k]) => k === tone));
  return withPhoto[Math.floor(((t + 0.5) * withPhoto.length) / TONES.length) % withPhoto.length];
}

/** how long one card request may take before the card says it could not load (the server draws every card of the short: 12 PNGs for 10 steps) */
export const PREVIEW_TIMEOUT_MS = 60_000;

/** the answer's step card for step i (cards = opening, each step, ending) and the box its scene goes in, or why it is not usable (for the log) */
export function readPreviewWhy(r: unknown, i: number, steps: number): { card: string; box: PreviewBox | null } | { why: string } {
  const o = r as { caption_facts_version?: number; cards?: unknown; box?: unknown } | null;
  if (!o || typeof o !== "object") return { why: "not json" };
  if (o.caption_facts_version !== 1) return { why: `caption_facts_version=${String(o.caption_facts_version)}` };
  if (!Array.isArray(o.cards)) return { why: "no cards" };
  if (o.cards.length !== steps + 2) return { why: `cards=${o.cards.length} expected=${steps + 2}` };
  const card = o.cards[i + 1];
  if (typeof card !== "string" || !card.startsWith("data:image/")) return { why: `card ${i + 1} is not an image` };
  const b = o.box as PreviewBox | null | undefined;
  const box = b && [b.x, b.y, b.w, b.h].every((v) => typeof v === "number" && Number.isFinite(v)) && b.w > 0 && b.h > 0 ? { x: b.x, y: b.y, w: b.w, h: b.h } : null;
  return { card, box };
}
/** the same, null when not usable */
export function readPreview(r: unknown, i: number, steps: number): { card: string; box: PreviewBox | null } | null {
  const got = readPreviewWhy(r, i, steps);
  return "why" in got ? null : got;
}

/** a box in card space, scaled to a card drawn `w` wide (the card keeps 9:16) */
export const scaleBox = (b: PreviewBox | null, w: number, h: number): PreviewBox =>
  b ? { x: (b.x * w) / CARD_W, y: (b.y * h) / CARD_H, w: (b.w * w) / CARD_W, h: (b.h * h) / CARD_H } : { x: 0, y: 0, w, h };

/** the same record drawn the same way: what makes a fetched card reusable (a renamed step or a new cover photo needs a new one) */
export const previewKey = (rec: Pick<Rec, "id" | "dish" | "steps" | "mark" | "info" | "duration">, tone: Tone) =>
  JSON.stringify([rec.id, tone, rec.dish, rec.mark !== false, Math.round(rec.duration / 60), rec.info?.note ?? "", rec.info?.level ?? "", rec.info?.serv ?? "", rec.steps.map((s) => [s.label, s.thumb ?? ""])]);

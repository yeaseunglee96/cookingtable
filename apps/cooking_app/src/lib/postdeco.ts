// Blog and cafe posts that look like a person wrote them on a real blog (S15P31E109-533, 이예승 11-10: "이모티콘이 전혀
// 없고, 글자 크기도 너무 동일해서 재미가 없다"). The words come from domain.ts blog()/cafe(); this file dresses them up.
//   The blog's look is the ten 블로그 스타일 designs of blogdesign.ts (S15P31E109-978): picked on their own, not tied to the eight
//   short-form styles. blogDecoHtml() below only hands the post to the picked design (inline styles, which Blogger keeps).
//   The Naver cafe API refuses any style attribute (403, code 999, S15P31E109-391), so the cafe gets one opening emoji, bold lines
//   and a ━ divider before the closing question only (S15P31E109-862: no emoji on every paragraph, no 【】 headings: it read like a bot).
//   cafeLines() says which paragraph gets what, so the in-app preview shows exactly that.
// No React, no device APIs, so it is unit tested.
import { CAFE_MAX_PHOTOS } from "./cafevoice";
import type { BlogDoc, CafeBlock } from "./domain";
import { blogDesignHtml, youtubeId, type BlogDesign } from "./blogdesign";
import { KITS } from "./poststyle";
import { toneOf, type Tone } from "./stylecore";

// -546: "https://youtube.com/shorts/<id>" → the id (it moved to blogdesign.ts with the blog designs; tests and publish.ts still read it here)
export { youtubeId };

export type Deco = {
  accent: string;      // badges and rules (the style's vivid colour)
  soft: string;        // box background
  open: string;        // emoji at the top of the post
  steps: string[];     // emoji that ride on step headings, in turn
  ingr: string; tip: string; done: string; line: string;
};

// one dressing per style (S15P31E109-747: the eight short designs each have their own colours, emoji and divider; the numbers
// and words come from poststyle.ts, so this table is just the dressing part of each style's kit)
export const DECO: Record<Tone, Deco> = Object.fromEntries((Object.keys(KITS) as Tone[]).map((t) => {
  const k = KITS[t];
  return [t, { accent: k.accent, soft: k.soft, open: k.mark, steps: k.steps, ingr: k.ingr, tip: k.tip, done: k.done, line: k.line }];
})) as Record<Tone, Deco>;
export const decoOf = (tone: Tone | undefined): Deco => DECO[toneOf(tone)];

const esc = (t: string) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
/**
 * The 블로그 글 as Blogger HTML in the picked 블로그 스타일 (one of the ten designs, blogdesign.ts): inline styles only, so Blogger keeps them.
 * <img src='#k' /> marks where the k-th attached photo goes; `photo(i)` says whether step i has one (the caller keeps the list of photos in the
 * same order; the design asks it once per step). `opts.portrait`: the photos are taller than wide.
 */
export function blogDecoHtml(doc: BlogDoc, design: BlogDesign, photo: (step: number) => boolean, shortUrl?: string, opts: { portrait?: boolean } = {}): string {
  return blogDesignHtml(doc, design, photo, shortUrl, opts);
}

/**
 * The cafe post body, as paragraphs (S15P31E109-862). No style attribute is allowed there, so a style shows as one emoji opening the
 * post, a bold closing question and a divider before it. Everything else is a plain paragraph in
 * the order of cafe(): the opening first, then (the ingredients and) every step, the person's tip, the closing question, and last the
 * one quiet line about the app. A step line carries its photo, which goes right ABOVE the step's paragraph, so photo and words
 * alternate step by step instead of all photos first. `block` is the cafe() block the line came from: a blank paragraph goes
 * between blocks. The same lines feed the HTML below and the in-app preview, so what the preview shows is what gets posted.
 */
export type CafeLine = { block: number; text: string; lead?: string; bold?: boolean; rule?: boolean; ask?: boolean; photo?: number };
export function cafeLines(blocks: CafeBlock[], tone: Tone): CafeLine[] {
  const d = decoOf(tone), out: CafeLine[] = [];
  blocks.forEach((b, i) => {
    // kind says what the paragraph is (domain.cafe); a block from an older caller falls back to reading its words
    const kind = b.kind ?? (i === 0 ? "open" : b.photo != null || /^(먼저|그다음|이어서|그리고|마지막으로)/.test(b.text) ? "step" : /\?/.test(b.text) && !b.text.startsWith("(") ? "ask" : undefined);
    if (kind === "open") out.push({ block: i, lead: d.open, text: b.text });
    else if (kind === "step") out.push({ block: i, text: b.text, photo: b.photo });
    else if (kind === "ask") out.push({ block: i, rule: true, ask: true, text: d.line }, { block: i, lead: "💬", text: b.text, bold: true });
    else out.push({ block: i, text: b.text });
  });
  return out;
}

// The cafe takes CAFE_MAX_PHOTOS photos in a post (the server's NaverPublish.MAX_PHOTOS), and a short's address in the post makes the
// server draw one more picture, the ▶ thumbnail, which goes first and takes one of those places (CafeShortThumb.withFirst). So with a
// short, steps get one photo fewer. Counted by the same address check the post uses.
export const cafePhotoCap = (shortUrl?: string) => CAFE_MAX_PHOTOS - (youtubeId(shortUrl) ? 1 : 0);

/**
 * The steps whose photo goes into the post, in post order: the first `max` steps that carry a photo place (cafe() gives them to the
 * first CAFE_MAX_PHOTOS steps) and have a photo now (`has`: on the phone, or shown in the preview). The other steps keep their words
 * without a photo. The k-th step in this list is the k-th attached image, <img src='#k' />.
 */
export const cafePhotoSteps = (blocks: CafeBlock[], has: (step: number) => boolean, max = CAFE_MAX_PHOTOS): number[] =>
  blocks.flatMap((b) => (b.photo != null && has(b.photo) ? [b.photo] : [])).slice(0, Math.max(0, max));

/**
 * What the in-app preview draws, line by line, in the order of the post: the picture to draw right above the line (its step's photo,
 * when that step is among the photo steps) and whether the line starts a new block (a gap above it). The preview takes this list as it
 * is, so photo and words alternate there exactly as in the posted HTML (cafeDecoHtml), and a test can compare the two.
 */
export type CafeShow = { line: CafeLine; photo?: string; gap: boolean };
export function cafeShow(blocks: CafeBlock[], tone: Tone, thumbs: (string | undefined)[]): CafeShow[] {
  const shown = cafePhotoSteps(blocks, (k) => !!thumbs[k]);
  const lines = cafeLines(blocks, tone);
  return lines.map((line, i) => ({ line, photo: line.photo != null && shown.includes(line.photo) ? thumbs[line.photo] : undefined, gap: i > 0 && lines[i - 1].block !== line.block }));
}

export function cafeDecoHtml(blocks: CafeBlock[], tone: Tone, hasPhoto: (step: number) => boolean, shortUrl?: string): string {
  // the cafe API refuses a straight double quote (403, code 999): curly quotes instead
  const q = (t: string) => esc(t).replace(/"([^"]*)"/g, "“$1”").replace(/"/g, "”").replace(/\n/g, "<br>");
  let k = 0, prev = -1;
  return cafeLines(blocks, tone).map((l) => {
    let p: string;
    if (l.rule) {
      // -546: the short's link goes right above the closing question (a link, not a player: the cafe API refuses iframes)
      p = (l.ask && youtubeId(shortUrl) ? `<p>${esc(l.text)}</p><p><b>🎬 숏폼으로 보기</b></p><p>${esc(shortUrl!)}</p>` : "") + `<p>${esc(l.text)}</p>`;
    } else {
      const t = `${l.lead ? `${esc(l.lead)} ` : ""}${q(l.text)}`;
      p = `<p>${l.bold ? `<b>${t}</b>` : t}</p>`;
    }
    // -862: <img src='#k' /> places the k-th attached photo; it goes right above the paragraph of its own step
    const photo = l.photo != null && hasPhoto(l.photo) ? `<p><img src='#${k++}' /></p>` : "";
    const gap = prev !== -1 && l.block !== prev ? "<p><br></p>" : "";
    prev = l.block;
    return gap + photo + p;
  }).join("");
}

// The same post without a style (an older caller): plain <p>/<br> only, a photo right above its step's paragraph, an empty line between
// paragraphs (the cafe drops <p> margins). The cafe API refuses a body with a style attribute (403, code 999) and a straight double
// quote (found again on the phone test, S15P31E109-391): curly quotes in the post instead.
export function cafeHtml(blocks: CafeBlock[], hasPhoto: (step: number) => boolean): string {
  const esc2 = (t: string) => esc(t).replace(/"([^"]*)"/g, "“$1”").replace(/"/g, "”");
  let k = 0;
  return blocks.map((b) => (b.photo != null && hasPhoto(b.photo) ? `<p><img src='#${k++}' /></p>` : "") + `<p>${esc2(b.text).replace(/\n/g, "<br>")}</p>`)
    .join("<p><br></p>");
}

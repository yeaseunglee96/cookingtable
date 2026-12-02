// S15P31E109-533: blog and cafe posts dressed (S15P31E109-747: the eight short designs, each with its own colours, emoji and headings)
// S15P31E109-978: the blog post is no longer dressed in the short-form style: it is drawn in the picked 블로그 스타일, one of ten designs of their own.
// What the ten designs are is tested in tests/blogdesign.test.ts; here the hand-over from postdeco.blogDecoHtml to them, and the cafe post, which still
// follows the short-form style.
import assert from "node:assert/strict";
import { test } from "node:test";
import { blogDecoHtml, cafeDecoHtml, cafeLines, DECO, decoOf, youtubeId } from "../src/lib/postdeco";
import { BLOG_DESIGNS, blogDesignHtml, DEFAULT_BLOG_DESIGN, PALETTE } from "../src/lib/blogdesign";
import { blog, cafe } from "../src/lib/domain";
import { accentText, contrast, inkOn, KITS } from "../src/lib/poststyle";
import { TONES } from "../src/lib/stylecore";
import type { Rec } from "../src/lib/types";

const rec: Rec = {
  id: "r1", dish: "불고기", date: "2026-11-10", duration: 248, train: false, mark: true, mime: "video/mp4",
  steps: [
    { label: "팬에 기름 두르기", start: 0, end: 42 }, { label: "양파 볶기", start: 42, end: 111 },
    { label: "양념 소고기 넣고 볶기", start: 111, end: 183 }, { label: "팽이버섯 넣고 마무리", start: 183, end: 248 },
  ],
} as Rec;

test("every style has its own accent, opening emoji and divider", () => {
  const all = Object.values(DECO);
  assert.equal(all.length, 8);
  for (const key of ["accent", "open", "line"] as const) assert.equal(new Set(all.map((d) => d[key])).size, 8, key);
  assert.equal(decoOf(undefined), DECO.retro);
  // an older style name still has the dressing of the design that feels the same; one nobody knows is the default design
  assert.equal(decoOf("diet" as never), DECO.counter);
  assert.equal(decoOf("vlog" as never), DECO.polaroid);
  assert.equal(decoOf("never heard of it" as never), DECO.retro);
});

test("text that sits on a style's colours can be read: accent as text and the ink on a filled badge both reach 4.5:1", () => {
  for (const [tone] of TONES) {
    const k = KITS[tone];
    assert.ok(contrast(accentText(tone), k.bg) >= 4.5, `${tone}: accent text on its background`);
    assert.ok(contrast(k.ink, k.bg) >= 7, `${tone}: body text on its background`);
    assert.ok(contrast(inkOn(k.accent), k.accent) >= 4.5, `${tone}: text on an accent badge`);
  }
});

// ---------- the blog: handed to the picked design ----------
test("blog: blogDecoHtml is the picked design's HTML, one block in that design's own surface; the short-form style does not change it", () => {
  for (const [id] of BLOG_DESIGNS) {
    const doc = blog(rec, "sticker").doc;
    const html = blogDecoHtml(doc, id, (i) => i !== 1);
    assert.equal(html, blogDesignHtml(doc, id, (i) => i !== 1), id);
    assert.ok(html.startsWith('<div style="background:'), `${id}: one block in the design's colours`);
    assert.equal((html.match(/<img src='#/g) || []).length, id === "photofirst" ? 4 : 3, `${id}: a place per photo`);
    assert.match(html, /<img src='#0' \/>[\s\S]*<img src='#1' \/>[\s\S]*<img src='#2' \/>/, id);
    assert.ok(!/<script/i.test(html), id);
  }
  // the same post in two short-form styles is two different texts but the same design: the look is the design's, the words are the style's
  const a = blogDecoHtml(blog(rec, "retro").doc, "calmdoc", () => false), b = blogDecoHtml(blog(rec, "polaroid").doc, "calmdoc", () => false);
  assert.notEqual(a, b);
  assert.ok(a.includes(PALETTE.calmdoc.paper) && b.includes(PALETTE.calmdoc.paper), "both sit on the design's paper");
  assert.ok(!a.includes(KITS.retro.accent) && !b.includes(KITS.polaroid.accent), "no short-form style colour leaks into the design");
});

test("blog: every design shows each step's number in its style's own form, and the step's name beside it", () => {
  const html = (tone: Parameters<typeof blog>[1], id: (typeof BLOG_DESIGNS)[number][0]) => blogDecoHtml(blog(rec, tone).doc, id, () => false);
  for (const [id] of BLOG_DESIGNS) {
    assert.match(html("polaroid", id), /1번째 컷[\s\S]*팬에 기름 두르기/, id);
    assert.match(html("counter", id), /2\/4[\s\S]*양파 볶기/, id);
    assert.match(html("retro", id), /STEP 03[\s\S]*양념 소고기 넣고 볶기/, id);
    assert.match(html("magazine", id), /No\.04[\s\S]*팽이버섯 넣고 마무리/, id);
    assert.match(html("timeline", id), /\[0:42\][\s\S]*양파 볶기/, id);
  }
});

test("blog: the closing line and the tags are the post's own words in every design, with the default design for a name nobody knows", () => {
  for (const [tone] of TONES) {
    const { doc } = blog(rec, tone);
    for (const [id] of BLOG_DESIGNS) {
      const html = blogDecoHtml(doc, id, () => false);
      assert.ok(html.includes(doc.outro), `${tone}/${id}: the closing sentence as it is`);
      assert.ok(html.includes(doc.tags.split(" ")[0]), `${tone}/${id}: the tags`);
    }
  }
  const doc = blog(rec, "retro").doc;
  assert.equal(blogDecoHtml(doc, "never heard of it" as never, () => true), blogDecoHtml(doc, DEFAULT_BLOG_DESIGN, () => true));
});

// ---------- the cafe post: still the short-form style's ----------
test("cafe: no style attribute and no straight double quote (the cafe API refuses both)", () => {
  for (const [tone] of TONES) {
    const c = cafe(rec, tone);
    const html = cafeDecoHtml(c.blocks, tone, () => true);
    assert.ok(!/style=/.test(html), tone);
    assert.ok(!/"/.test(html.replace(/<img src='#\d+' \/>/g, "")), tone);
    assert.match(html, /<b>/);
    assert.ok(html.includes(DECO[tone].open), tone);
    assert.ok(html.includes(DECO[tone].line), `${tone}: the divider before the closing question`);
  }
});

test("cafe: the preview lines and the posted HTML are the same paragraphs", () => {
  for (const [tone] of TONES) {
    const c = cafe(rec, tone), lines = cafeLines(c.blocks, tone), html = cafeDecoHtml(c.blocks, tone, () => true);
    for (const b of c.blocks) assert.ok(lines.some((l) => l.text === b.text), `${tone}: a line carries "${b.text.slice(0, 12)}"`);
    for (const l of lines) assert.ok(html.includes(l.text), `${tone}: "${l.text.slice(0, 12)}" is in the HTML`);
    assert.equal(lines.filter((l) => l.photo != null).length, c.blocks.filter((b) => b.photo != null).length, tone);
  }
});

test("cafe: photos stay right above their step paragraph, in order", () => {
  const c = cafe(rec, "retro");
  const html = cafeDecoHtml(c.blocks, "retro", () => true);
  assert.equal((html.match(/<img src='#/g) || []).length, c.blocks.filter((b) => b.photo != null).length);
  // S15P31E109-862: photo k, then that step's words, then photo k+1…: never the photos together and the words after
  const steps = c.blocks.filter((b) => b.kind === "step");
  steps.forEach((b, k) => assert.ok(html.includes(`<p><img src='#${k}' /></p><p>${b.text}</p>`), `photo ${k} sits right above "${b.text}"`));
});

// S15P31E109-546: the short goes into the post
test("youtubeId reads shorts, watch and youtu.be addresses, nothing else", () => {
  assert.equal(youtubeId("https://youtube.com/shorts/wCfzqSHLCl0"), "wCfzqSHLCl0");
  assert.equal(youtubeId("https://www.youtube.com/watch?v=lJ9Y1OELwrM"), "lJ9Y1OELwrM");
  assert.equal(youtubeId("https://youtu.be/abcDEF12345"), "abcDEF12345");
  assert.equal(youtubeId("https://example.com/shorts/x"), "");
  assert.equal(youtubeId(undefined), "");
});

test("blog: a YouTube player for the short, only when there is one", () => {
  const { doc } = blog(rec, "timeline");
  for (const [id] of BLOG_DESIGNS) {
    const withShort = blogDecoHtml(doc, id, () => false, "https://youtube.com/shorts/wCfzqSHLCl0");
    assert.match(withShort, /<iframe[^>]*src="https:\/\/www\.youtube\.com\/embed\/wCfzqSHLCl0"/, id);
    assert.ok(!/<iframe/.test(blogDecoHtml(doc, id, () => false)), id);
    assert.ok(!/<iframe/.test(blogDecoHtml(doc, id, () => false, "https://evil.example/x")), id);
  }
});

test("cafe: the short as a link above the question, never an iframe or a style", () => {
  const c = cafe(rec, "retro");
  const html = cafeDecoHtml(c.blocks, "retro", () => true, "https://youtube.com/shorts/wCfzqSHLCl0");
  assert.match(html, /숏폼으로 보기[\s\S]*https:\/\/youtube\.com\/shorts\/wCfzqSHLCl0[\s\S]*💬/);
  assert.ok(!/<iframe|style=/.test(html));
  assert.ok(!/숏폼으로 보기/.test(cafeDecoHtml(c.blocks, "retro", () => true)));
});

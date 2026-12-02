// S15P31E109-978: the blog's ten designs (lib/blogdesign.ts) — a style of their own, apart from the eight short-form styles.
// Pure: the designs are Blogger HTML strings plus a colour table, so every rule below runs without a phone, a server or a model.
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  BLOG_DESIGN_INFO, BLOG_DESIGN_KEY, BLOG_DESIGNS, blogDesignHtml, blogDesignOf, DEFAULT_BLOG_DESIGN, designContrastPairs, isPortrait, migrateBlogDesign,
  PALETTE, serializeBlogDesign, splitQty, youtubeId, type BlogDesign,
} from "../src/lib/blogdesign";
import { blog } from "../src/lib/domain";
import { blogDecoHtml } from "../src/lib/postdeco";
import { contrast } from "../src/lib/poststyle";
import { DEFAULT_STYLE, TONES } from "../src/lib/stylecore";
import { cardAt, offsetOf, sidePad } from "../src/lib/swipepick";
import type { Rec } from "../src/lib/types";

const IDS = BLOG_DESIGNS.map(([k]) => k);
const rec: Rec = {
  id: "r1", dish: "불고기", date: "2026-11-19", duration: 312, train: false, mark: true, mime: "video/mp4",
  steps: [
    { label: "재료 손질하기", start: 0, end: 48 }, { label: "양념에 고기 재우기", start: 48, end: 96 }, { label: "팬 달구기", start: 96, end: 130 },
    { label: "양파 볶기", start: 130, end: 205 }, { label: "양념 소고기 넣고 볶기", start: 205, end: 312 },
  ],
  info: { ingr: "소고기(불고기용) 300g, 양파 1개, 대파 1대, 팽이버섯 1봉, 불고기 양념 4큰술", serv: "2", servConfirmed: true, level: "쉬움", levelConfirmed: true, note: "", tip: "고기는 양념에 20분 이상 재워 두면 훨씬 부드러워요." },
} as Rec;
const manySteps = (n: number): Rec => ({ ...rec, id: "r30", steps: Array.from({ length: n }, (_, i) => ({ label: `재료 ${i + 1} 볶기`, start: i * 40, end: i * 40 + 40 })) });
const markers = (html: string) => [...html.matchAll(/<img src='#(\d+)' \/>/g)].map((m) => +m[1]);

// ---------- the ten designs, their names and where they are kept ----------
test("ten blog designs come in the shown order, each with a Korean name and a Korean description", () => {
  assert.deepEqual(IDS, ["editorial", "photocard", "photofirst", "calmdoc", "gallery", "cafemenu", "colorblock", "playlist", "poster", "paper"]);
  const names = BLOG_DESIGNS.map(([, n]) => n);
  assert.equal(new Set(names).size, 10, "no two designs share a name");
  for (const [k, name] of BLOG_DESIGNS) {
    assert.ok(/[가-힣]/.test(name), `${k}: the name is Korean`);
    assert.ok(/^[a-z]+$/.test(k) && k.length <= 20, `${k}: a plain ascii id (the server keeps made_with.theme up to 20 characters)`);
    assert.ok(/[가-힣]/.test(BLOG_DESIGN_INFO[k]) && BLOG_DESIGN_INFO[k].length >= 20, `${k}: a description`);
  }
  assert.deepEqual(Object.keys(BLOG_DESIGN_INFO).sort(), [...IDS].sort());
  assert.deepEqual(Object.keys(PALETTE).sort(), [...IDS].sort());
});

test("the blog style is its own value: not one of the eight short-form styles, and the default is the photo card", () => {
  const tones = TONES.map(([t]) => t as string);
  for (const id of IDS) assert.ok(!tones.includes(id), `${id} is not a short-form style name`);
  assert.equal(DEFAULT_BLOG_DESIGN, "photocard");
  assert.deepEqual(DEFAULT_STYLE, { tone: "retro" }, "the short-form style is as it was");
  assert.equal(blogDesignOf(undefined), "photocard");
  for (const id of IDS) assert.equal(blogDesignOf(id), id);
  for (const bad of [null, "", "nonsense", "retro", "WIRED", 5, {}, "toString", "__proto__"]) assert.equal(blogDesignOf(bad), DEFAULT_BLOG_DESIGN, String(bad));
});

test("the chosen design is saved apart from the short-form style and read back: nothing saved → the default; a broken value → the default, to be written again", () => {
  assert.equal(BLOG_DESIGN_KEY, "recipick-blog-design");
  assert.notEqual(BLOG_DESIGN_KEY, "recipick-share-style", "its own key, not the short-form style's");
  for (const id of IDS) assert.deepEqual(migrateBlogDesign(serializeBlogDesign(id)), { design: id, changed: false }, id);
  assert.deepEqual(migrateBlogDesign(null), { design: DEFAULT_BLOG_DESIGN, changed: false });
  assert.deepEqual(migrateBlogDesign(undefined), { design: DEFAULT_BLOG_DESIGN, changed: false });
  assert.deepEqual(migrateBlogDesign(""), { design: DEFAULT_BLOG_DESIGN, changed: false });
  for (const bad of ["not json", "[]", "5", "null", '{"design":"neon"}', '{"design":5}', '{"tone":"retro"}', '"photocard"']) assert.deepEqual(migrateBlogDesign(bad), { design: DEFAULT_BLOG_DESIGN, changed: true }, bad);
  // the short-form style's saved value does not decide the blog design
  assert.deepEqual(migrateBlogDesign(JSON.stringify({ tone: "neon" })), { design: DEFAULT_BLOG_DESIGN, changed: true });
});

// ---------- colours ----------
test("text on a design's own colours can be read: every text/surface pair of every design reaches 4.5:1", () => {
  for (const id of IDS) {
    const pairs = designContrastPairs(id);
    assert.ok(pairs.length >= 4, `${id}: its text pairs are listed`);
    for (const [fg, bg, what] of pairs) assert.ok(contrast(fg, bg) >= 4.5, `${id}: ${what} ${fg} on ${bg} = ${contrast(fg, bg).toFixed(2)}`);
  }
});

test("each design keeps its own look: the page surface differs, and the two dark ones are dark", () => {
  const html = (id: BlogDesign) => blogDesignHtml(blog(rec, "retro").doc, id, () => true);
  const firsts = IDS.map((id) => /^<div style="background:(#[0-9A-F]{6})/.exec(html(id))?.[1]);
  for (const f of firsts) assert.ok(f, "the post is one block with a background");
  assert.ok(new Set(firsts).size >= 6, `the page surfaces are not all the same: ${firsts.join(" ")}`);
  assert.equal(PALETTE.colorblock.canvas, "#131313");
  assert.equal(PALETTE.playlist.canvas, "#121212");
  assert.ok(contrast(PALETTE.colorblock.canvas, "#FFFFFF") > 15 && contrast(PALETTE.playlist.canvas, "#FFFFFF") > 15);
  // two designs differ in much more than a colour: different markup, not a recolour
  const sizes = new Set(IDS.map((id) => html(id).length));
  assert.ok(sizes.size >= 9, "ten different structures");
});

// ---------- the HTML ----------
// a small balance check: every opened tag is closed in order (void tags and the <img src='#k' /> marker have no end)
function balanced(html: string): string | null {
  const VOID = new Set(["img", "br", "hr", "input", "meta", "link"]);
  const stack: string[] = [];
  for (const m of html.matchAll(/<(\/?)([a-zA-Z][a-zA-Z0-9]*)\b[^>]*?(\/?)>/g)) {
    const [, close, tag, selfClose] = m;
    const t = tag.toLowerCase();
    if (VOID.has(t) || selfClose) continue;
    if (!close) stack.push(t);
    else if (stack.pop() !== t) return `</${t}> closes a different tag at ${m.index}`;
  }
  return stack.length ? `not closed: ${stack.join(",")}` : null;
}

test("every design is well-formed HTML in every kind of post: tags balance, with and without photos, portrait or landscape, with a short", () => {
  for (const id of IDS) for (const tone of ["retro", "polaroid", "magazine", "neon"] as const) {
    const doc = blog(rec, tone).doc;
    for (const photo of [() => true, () => false, (i: number) => i !== 2]) for (const portrait of [false, true]) for (const short of [undefined, "https://youtube.com/shorts/wCfzqSHLCl0"]) {
      const html = blogDecoHtml(doc, id, photo, short, { portrait });
      assert.equal(balanced(html), null, `${id}/${tone}/portrait=${portrait}/short=${!!short}`);
    }
  }
  // a record with no steps and no information at all
  const bare = blog({ ...rec, id: "bare", steps: [], info: undefined } as Rec, "retro").doc;
  for (const id of IDS) assert.equal(balanced(blogDesignHtml(bare, id, () => true)), null, id);
});

test("only inline styles: no script, no external stylesheet or font, no import, and no address except the short's YouTube player", () => {
  for (const id of IDS) {
    const html = blogDesignHtml(blog(rec, "retro").doc, id, () => true, "https://youtube.com/shorts/wCfzqSHLCl0");
    // the short's player is the one allowed address; take it out and nothing external may be left
    const rest = html.replace(/<iframe[^>]*src="https:\/\/www\.youtube\.com\/embed\/[A-Za-z0-9_-]+"[^>]*><\/iframe>/g, "");
    assert.ok(!/<script|<link|<style|@import|<iframe/i.test(rest), id);
    assert.ok(!/url\(|https?:\/\//i.test(rest), `${id}: no other address`);
    assert.ok(html.includes('style="'), `${id}: inline style`);
  }
});

test("no brand name, logo or wordmark is written into a post (the designs only borrow numbers: colours, sizes, corners)", () => {
  const names = /WIRED|Airbnb|Pinterest|Notion|Apple|Starbucks|Verge|Spotify|Nike|Claude|Anthropic|getdesign|에어비앤비|핀터레스트|노션|애플|스타벅스|스포티파이|나이키|클로드/i;
  for (const id of IDS) for (const portrait of [false, true]) {
    const html = blogDesignHtml(blog(rec, "retro").doc, id, () => true, "https://youtube.com/shorts/wCfzqSHLCl0", { portrait });
    assert.doesNotMatch(html, names, id);
  }
});

test("the words of the post are the same in every design: nothing is added, nothing is left out", () => {
  for (const tone of ["retro", "polaroid", "timeline"] as const) {
    const doc = blog(rec, tone).doc;
    for (const id of IDS) {
      const text = blogDesignHtml(doc, id, () => true).replace(/<[^>]*>/g, "\n").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">");
      for (const piece of [doc.intro[0], doc.intro[1], doc.tip, doc.outro, ...doc.ingr.flatMap((x) => [splitQty(x).name, splitQty(x).qty].filter(Boolean)), ...doc.steps.flatMap((s) => [s.no, s.label, s.body]), ...doc.meta]) {
        assert.ok(text.includes(piece), `${id}/${tone}: "${piece}" is in the post`);
      }
      for (const t of doc.tags.split(/\s+/).filter(Boolean)) assert.ok(text.includes(t), `${id}/${tone}: ${t}`);
    }
  }
});

test("text a person typed is escaped in every design: a tag in a step name or a dish name never becomes markup", () => {
  const r = { ...rec, dish: "김치<b>볶음</b>밥", steps: [{ label: "<script>alert(1)</script> 볶기", start: 0, end: 60 }, { label: "간장 & \"설탕\" 넣기 <img src=x onerror=1>", start: 60, end: 160 }],
    info: { ingr: "<i>소금</i> 1꼬집, 물 2컵", serv: "", level: "", note: "<u>내 소개</u>", tip: "<script>팁</script>" } } as Rec;
  for (const id of IDS) {
    const html = blogDesignHtml(blog(r, "retro").doc, id, () => true);
    assert.ok(!/<script/i.test(html) && !/<img src=x/i.test(html) && !/<b>볶음/.test(html) && !/<i>소금/.test(html) && !/<u>내 소개/.test(html), id);
    assert.ok(html.includes("&lt;script&gt;"), `${id}: shown as text`);
  }
});

// ---------- photos ----------
test("a photo place is <img src='#k' /> in the order of the photos, so the server's photo swap keeps working: as many places as photos", () => {
  for (const id of IDS) {
    const doc = blog(rec, "retro").doc;
    // photos on steps 1, 2, 4, 5 (the third has none)
    const got = markers(blogDesignHtml(doc, id, (i) => i !== 2));
    const own = id === "photofirst" ? got.slice(1) : got;   // the big picture on top of photofirst uses the last photo's place once more
    assert.deepEqual(own, [0, 1, 2, 3], `${id}: one place per photo, in order`);
    if (id === "photofirst") assert.equal(got[0], 3, "the big picture is the last photo again, not a new photo");
    assert.equal((blogDesignHtml(doc, id, (i) => i !== 2).match(/<img/g) || []).length, got.length, `${id}: every <img is a place`);
    assert.deepEqual(markers(blogDesignHtml(doc, id, () => false)), [], `${id}: no photos, no places`);
    assert.ok(!/<img/.test(blogDesignHtml(doc, id, () => false)), `${id}: nothing that looks like a picture`);
  }
});

test("a design asks 'does step i have a photo' once per step, in order, before drawing: an answer that uses up a photo each time it says yes stays right", () => {
  for (const id of IDS) {
    const doc = blog(rec, "retro").doc, asked: number[] = [];
    const photos: string[] = [];
    const html = blogDesignHtml(doc, id, (i) => { asked.push(i); return i !== 2 && !!photos.push(`p${i}`); });
    assert.deepEqual(asked, [0, 1, 2, 3, 4], `${id}: once each, in order`);
    assert.equal(photos.length, 4);
    assert.ok(Math.max(...markers(html)) === photos.length - 1, `${id}: no place beyond the last photo`);
  }
});

test("the big picture of 'photofirst' comes only with photos, and only one: the last one", () => {
  const doc = blog(rec, "polaroid").doc;
  assert.equal(markers(blogDesignHtml(doc, "photofirst", () => false)).length, 0);
  assert.deepEqual(markers(blogDesignHtml(doc, "photofirst", (i) => i === 1)), [0, 0], "one photo: it tops the post and sits in its step");
  assert.deepEqual(markers(blogDesignHtml(doc, "photofirst", () => true)), [4, 0, 1, 2, 3, 4]);
  for (const id of IDS.filter((x) => x !== "photofirst")) assert.equal(markers(blogDesignHtml(doc, id, () => true)).length, 5, id);
});

test("a long record (30 steps, 10 photos) stays under the 100,000 characters the server takes, in every design", () => {
  const doc = blog(manySteps(30), "retro").doc;
  for (const id of IDS) for (const portrait of [false, true]) {
    const html = blogDesignHtml(doc, id, (i) => i < 10, "https://youtube.com/shorts/wCfzqSHLCl0", { portrait });
    assert.ok(html.length < 100_000, `${id}: ${html.length}`);
    assert.equal(markers(html).filter((k) => k < 10).length, markers(html).length, `${id}: no place beyond the 10th photo`);
  }
});

test("portrait photos are kept narrower, landscape ones fill the width", () => {
  const doc = blog(rec, "retro").doc;
  for (const id of IDS) {
    const land = blogDesignHtml(doc, id, () => true, undefined, { portrait: false }), port = blogDesignHtml(doc, id, () => true, undefined, { portrait: true });
    assert.notEqual(land, port, `${id}: the portrait version differs`);
    assert.match(port, /width:\d\d%/, `${id}: a narrower picture`);
  }
  assert.equal(isPortrait(1080, 1920), true);
  assert.equal(isPortrait(1920, 1080), false);
  assert.equal(isPortrait(1080, 1080), false);
  assert.equal(isPortrait(0, 0), false);
});

// ---------- the short ----------
test("a YouTube player for the short, only when there is one, in every design", () => {
  const doc = blog(rec, "timeline").doc;
  for (const id of IDS) {
    const withShort = blogDesignHtml(doc, id, () => false, "https://youtube.com/shorts/wCfzqSHLCl0");
    assert.match(withShort, /<iframe[^>]*src="https:\/\/www\.youtube\.com\/embed\/wCfzqSHLCl0"/, id);
    assert.ok(withShort.includes("숏폼으로 먼저 보기"), id);
    assert.ok(!/<iframe/.test(blogDesignHtml(doc, id, () => false)), id);
    assert.ok(!/<iframe/.test(blogDesignHtml(doc, id, () => false, "https://evil.example/x")), id);
  }
  assert.equal(youtubeId("https://youtu.be/abcDEF12345"), "abcDEF12345");
});

// ---------- ingredients as name and amount ----------
test("an ingredient reads as a name and an amount where the amount can be read, else it is all name", () => {
  assert.deepEqual(splitQty("소고기(불고기용) 300g"), { name: "소고기(불고기용)", qty: "300g" });
  assert.deepEqual(splitQty("불고기 양념 4큰술"), { name: "불고기 양념", qty: "4큰술" });
  assert.deepEqual(splitQty("2% 우유 200ml"), { name: "2% 우유", qty: "200ml" });
  assert.deepEqual(splitQty("물 1/2컵 (100ml)"), { name: "물", qty: "1/2컵 (100ml)" });
  assert.deepEqual(splitQty("소금 약간"), { name: "소금 약간", qty: "" });
  assert.deepEqual(splitQty("후추"), { name: "후추", qty: "" });
  assert.deepEqual(splitQty("  달걀 2개  "), { name: "달걀", qty: "2개" });
});

// ---------- swiping through the ten ----------
test("a swipe row of ten cards: the card nearest where it rests is the one picked, the ends hold, and every card can be brought to the middle", () => {
  const STEP = 168 + 12;
  for (let i = 0; i < 10; i++) {
    assert.equal(cardAt(offsetOf(i, STEP), STEP, 10), i, `card ${i}`);
    assert.equal(cardAt(offsetOf(i, STEP) + STEP * 0.49, STEP, 10), i, `${i} just before the half`);
    assert.equal(cardAt(offsetOf(i, STEP) - STEP * 0.49, STEP, 10), i, `${i} just after the half`);
  }
  assert.equal(cardAt(-300, STEP, 10), 0);
  assert.equal(cardAt(STEP * 50, STEP, 10), 9);
  assert.equal(cardAt(offsetOf(4, STEP) + STEP / 2 + 1, STEP, 10), 5, "past the half goes to the next card");
  // the first and the last card sit in the middle of a 360 wide row
  assert.equal(sidePad(320, 168), 76);
  assert.equal(BLOG_DESIGNS.findIndex(([k]) => k === DEFAULT_BLOG_DESIGN), 1, "the default starts as the second card, so the first peeks at its left");
});

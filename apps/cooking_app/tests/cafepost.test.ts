// S15P31E109-862 (제품 책임자: 카페 후기가 "사진 줄줄이, 글 줄줄이"로 나오고 AI 가 쓴 티가 난다):
//   1. 올라가는 글과 미리보기가 단계마다 [그 단계 사진] → [그 단계 글]로 번갈아 나온다 (소개가 맨 앞, 마무리가 맨 뒤, 사진은 처음 6단계, 숏폼 썸네일은 맨 위)
//   2. 8가지 스타일 모두 집에서 요리한 사람이 카페에 남기는 말투로 읽힌다 (광고 문구·번호 목록·이모지 남발 없이, 기록에 있는 것만)
// 순수 함수만 쓴다(모델·서버·화면 없음): 글은 cafevoice.ts·domain.ts, HTML 은 postdeco.ts, 틀은 poststyle.ts.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { CAFE_MAX_PHOTOS, MIN_TIMED, ordinal, said, spoken } from "../src/lib/cafevoice";
import { cafe } from "../src/lib/domain";
import { cafeDecoHtml, cafeHtml, cafeLines, cafePhotoCap, cafePhotoSteps, cafeShow } from "../src/lib/postdeco";
import { KITS } from "../src/lib/poststyle";
import { TONES } from "../src/lib/stylecore";
import type { Rec, Step } from "../src/lib/types";

const tones = TONES.map(([t]) => t);
const NAMES = ["팬에 기름 두르기", "양파 볶기", "양념 소고기 넣고 볶기", "밥 넣고 섞기", "간장 넣기", "계란 프라이 부치기", "그릇에 담기", "참기름 두르기", "깨 뿌리기", "마무리"];
const steps = (n: number, each = 40, thumbs = true): Step[] =>
  Array.from({ length: n }, (_, i) => ({ label: `${NAMES[i % NAMES.length]}${i >= NAMES.length ? ` ${Math.floor(i / NAMES.length) + 1}` : ""}`, start: i * each, end: (i + 1) * each, ...(thumbs ? { thumb: `t${i}` } : {}) }));
const full = { ingr: "소고기 300g, 양파 1개, 팽이버섯 1봉", serv: "2", servConfirmed: true, level: "쉬움", levelConfirmed: true, note: "퇴근하고 급하게 만들었어요", tip: "양파는 투명해질 때까지 볶아요" };
const rec = (n: number, over: Partial<Rec> = {}): Rec => ({
  id: "r862", dish: "불고기", date: "2026-11-16", duration: n * 40, train: false, mark: true, mime: "video/mp4", steps: steps(n), info: full, ...over,
});
const bare = (n: number, over: Partial<Rec> = {}) => rec(n, { info: undefined, ...over });

// the posted HTML as a list of paragraphs, without the blank spacer paragraphs
const paragraphs = (html: string) => (html.match(/<p>.*?<\/p>/g) ?? []).filter((p) => p !== "<p><br></p>");
const isPhoto = (p: string) => /^<p><img src='#\d+' \/><\/p>$/.test(p);
const plain = (p: string) => p.replace(/<[^>]+>/g, "");
const post = (r: Rec, tone: (typeof tones)[number], has: (k: number) => boolean = () => true, shortUrl?: string) => {
  const c = cafe(r, tone);
  return { c, html: cafeDecoHtml(c.blocks, tone, has, shortUrl) };
};
const emoji = (t: string) => (t.match(/\p{Extended_Pictographic}/gu) ?? []).length;

// ---------- 1. 번갈아 나오는 차례 ----------
test("글은 단계마다 사진과 글이 번갈아 나온다: 소개가 맨 앞, 사진 k 는 k 번째 단계 글 바로 위, 마무리가 맨 뒤 (1·3·6·10단계, 스타일 8가지)", () => {
  for (const n of [1, 3, 6, 10]) for (const tone of tones) {
    const r = rec(n), { c, html } = post(r, tone);
    const ps = paragraphs(html);
    const words = c.blocks.filter((b) => b.kind === "step").map((b) => b.text);
    assert.equal(words.length, n, `${tone} ${n}: a paragraph for every step`);
    // the opening is the first paragraph and carries no picture
    assert.ok(!isPhoto(ps[0]) && plain(ps[0]).includes(c.blocks[0].text), `${tone} ${n}: the opening comes first`);
    // each photo is followed at once by the words of its own step; the markers count 0, 1, 2… in the order they appear; never two photos in a row
    const at = ps.flatMap((p, i) => (isPhoto(p) ? [i] : []));
    assert.equal(at.length, Math.min(n, CAFE_MAX_PHOTOS), `${tone} ${n}: a photo for each of the first ${CAFE_MAX_PHOTOS} steps`);
    at.forEach((i, k) => {
      assert.equal(ps[i], `<p><img src='#${k}' /></p>`, `${tone} ${n}: photo ${k}`);
      assert.equal(plain(ps[i + 1]), words[k], `${tone} ${n}: photo ${k} sits right above step ${k + 1}'s words`);
      if (k) assert.ok(i > at[k - 1] + 1, `${tone} ${n}: photo ${k} does not follow another photo`);
    });
    // every step's words are there, in step order, and a step without a photo keeps its words
    const where = words.map((w) => ps.findIndex((p) => plain(p) === w));
    where.forEach((i, k) => { assert.ok(i >= 0, `${tone} ${n}: step ${k + 1}`); if (k) assert.ok(i > where[k - 1], `${tone} ${n}: step ${k + 1} after step ${k}`); });
    // the closing is last: the question, then the one quiet line about the app
    assert.equal(plain(ps.at(-1)!), "(쿠킹테이블 앱으로 찍고 정리했어요)", `${tone} ${n}`);
    assert.ok(/^<p><b>💬 /.test(ps.at(-2)!), `${tone} ${n}: the question is the paragraph before it`);
    assert.ok(where.at(-1)! < ps.length - 2, `${tone} ${n}: the steps come before the closing`);
  }
});

test("미리보기 줄과 올라가는 HTML 은 같은 차례다: 사진이 있는 줄의 차례가 사진 고르기와 같다", () => {
  for (const tone of tones) {
    const r = rec(8), c = cafe(r, tone), lines = cafeLines(c.blocks, tone);
    assert.deepEqual(lines.filter((l) => l.photo != null).map((l) => l.photo), cafePhotoSteps(c.blocks, () => true));
    // the step lines come in step order, each with its own photo place, and no line is only a picture: the preview draws it above that line's words
    const stepLines = lines.filter((l) => l.photo != null || c.blocks[l.block].kind === "step");
    assert.deepEqual(stepLines.map((l) => l.block), c.blocks.flatMap((b, i) => (b.kind === "step" ? [i] : [])));
  }
});

test("미리보기가 그리는 차례와 올라가는 글의 차례가 같다: 사진, 글, 사진, 글… (사진이 일부 없는 기록도, 7단계 넘는 기록도)", () => {
  for (const tone of tones) for (const n of [3, 6, 9]) {
    const r = rec(n, { steps: steps(n).map((s, i) => (i === 1 ? { ...s, thumb: undefined } : s)) });
    const c = cafe(r, tone), thumbs = r.steps.map((s) => s.thumb);
    const shown = cafePhotoSteps(c.blocks, (k) => !!thumbs[k]);
    const html = cafeDecoHtml(c.blocks, tone, (k) => shown.includes(k));
    // the k-th marker of the post is the k-th shown step's photo
    const post = paragraphs(html).map((p) => { const m = /<img src='#(\d+)'/.exec(p); return m ? `photo:${thumbs[shown[Number(m[1])]]}` : plain(p); });
    const preview = cafeShow(c.blocks, tone, thumbs).flatMap((x) => [...(x.photo ? [`photo:${x.photo}`] : []), `${x.line.lead ? `${x.line.lead} ` : ""}${x.line.text}`]);
    assert.deepEqual(preview, post, `${tone} ${n}`);
    assert.equal(cafeShow(c.blocks, tone, thumbs).filter((x) => x.gap).length, (html.match(/<p><br><\/p>/g) ?? []).length, `${tone} ${n}: the same blank lines between blocks`);
    assert.equal(cafeShow(c.blocks, tone, thumbs).filter((x) => x.photo).length, Math.min(n, CAFE_MAX_PHOTOS) - 1, `${tone} ${n}: a photo for each of the first six steps, but the second has none`);
    assert.ok(!cafeShow(c.blocks, tone, []).some((x) => x.photo), `${tone} ${n}: no photos, none drawn`);
  }
});

// ---------- 2. 사진 상한 ----------
test("사진은 처음 6단계에만 붙고 나머지 단계는 글만 남는다", () => {
  assert.equal(CAFE_MAX_PHOTOS, 6);
  for (const tone of tones) {
    const r = rec(10), { c, html } = post(r, tone);
    assert.deepEqual(c.picks, [0, 1, 2, 3, 4, 5]);
    assert.deepEqual(cafePhotoSteps(c.blocks, () => true), [0, 1, 2, 3, 4, 5]);
    assert.equal((html.match(/<img src='#/g) ?? []).length, 6, tone);
    assert.ok(!html.includes("<img src='#6'"), tone);
    // all ten steps are still in the post
    assert.equal(c.blocks.filter((b) => b.kind === "step").length, 10);
    assert.equal(paragraphs(html).filter((p) => !isPhoto(p) && c.blocks.some((b) => b.kind === "step" && plain(p) === b.text)).length, 10, tone);
  }
});

test("사진은 이 휴대폰에 있는 것만 붙는다: 없는 단계는 사진 없이 글만, 7번째 단계가 그 자리를 채우지 않는다", () => {
  const c = cafe(rec(10), "retro");
  const noSecond = cafePhotoSteps(c.blocks, (k) => k !== 1);
  assert.deepEqual(noSecond, [0, 2, 3, 4, 5]);
  const html = cafeDecoHtml(c.blocks, "retro", (k) => noSecond.includes(k));
  assert.equal((html.match(/<img src='#/g) ?? []).length, 5);
  assert.ok(html.includes(`<p><img src='#1' /></p><p>${c.blocks.filter((b) => b.kind === "step")[2].text}</p>`), "the third step's photo is photo #1 now");
  assert.deepEqual(cafePhotoSteps(c.blocks, () => false), []);
  assert.ok(!/<img/.test(cafeDecoHtml(c.blocks, "retro", () => false)));
  assert.deepEqual(cafePhotoSteps(c.blocks, () => true, 0), []);
});

// ---------- 3. 숏폼 썸네일은 맨 위 ----------
const SHORT = "https://youtube.com/shorts/Bsve87pc88Q";
// What the server's CafeShortThumb.withThumb does to a post that carries a short's address (services/app-service): the ▶ thumbnail becomes photo #0,
// every other marker moves up one (one pushed past the limit goes), and the linked thumbnail goes right after the post's FIRST paragraph.
// The same steps in TypeScript, so the new layout can be run through it; CafeShortThumbTest checks the Java itself on the same layout.
function withThumb(content: string, url: string, max: number) {
  const body = content.replace(/<img src='#(\d+)' \/>/g, (_m, k) => (Number(k) + 1 < max ? `<img src='#${Number(k) + 1}' />` : ""));
  const block = `<p><a href='${url}'><img src='#0' /></a></p><p><b>▶ 사진을 누르면 숏폼이 재생돼요</b></p>`;
  const end = body.indexOf("</p>");
  return end < 0 ? block + body : body.slice(0, end + 4) + "<p><br></p>" + block + body.slice(end + 4);
}

test("숏폼 주소가 들어가면 사진 자리가 하나 줄고, 서버가 그리는 ▶ 썸네일이 소개 바로 다음 맨 위에 오며 단계 사진은 그대로 자기 글 위에 있다", () => {
  assert.equal(cafePhotoCap(), 6);
  assert.equal(cafePhotoCap(SHORT), 5);
  assert.equal(cafePhotoCap("https://youtu.be/abcDEF12345"), 5);
  assert.equal(cafePhotoCap("https://example.com/shorts/x"), 6, "an address that is not a YouTube one makes no thumbnail");
  for (const tone of tones) {
    const r = rec(8), c = cafe(r, tone);
    const chosen = cafePhotoSteps(c.blocks, () => true, cafePhotoCap(SHORT));
    assert.deepEqual(chosen, [0, 1, 2, 3, 4], `${tone}: five step photos, so the thumbnail and the step photos together are the cafe's six`);
    const html = cafeDecoHtml(c.blocks, tone, (k) => chosen.includes(k), SHORT);
    assert.equal(paragraphs(html)[0].includes("<a "), false, `${tone}: the app's own post starts with the opening`);
    const after = withThumb(html, SHORT, CAFE_MAX_PHOTOS);
    const ps = paragraphs(after);
    // the opening, then the thumbnail (linked, photo #0), then the first step photo #1 and its words…
    assert.equal(plain(ps[0]), plain(paragraphs(html)[0]), `${tone}: the opening stays first`);
    assert.equal(ps[1], `<p><a href='${SHORT}'><img src='#0' /></a></p>`, `${tone}: the thumbnail comes right after the opening`);
    const marks = [...after.matchAll(/<img src='#(\d+)' \/>/g)].map((m) => Number(m[1]));
    assert.deepEqual(marks, [0, 1, 2, 3, 4, 5], `${tone}: the thumbnail and then every step photo, none pushed out`);
    const words = c.blocks.filter((b) => b.kind === "step").map((b) => b.text);
    chosen.forEach((_, k) => assert.ok(after.includes(`<p><img src='#${k + 1}' /></p><p>${words[k]}</p>`), `${tone}: step ${k + 1}'s photo is #${k + 1} above its words`));
    assert.ok(after.indexOf("<img src='#0' />") < after.indexOf("<img src='#1' />"), `${tone}: the thumbnail is above the first step photo`);
    // the link line sits above the closing question, as before
    assert.match(html, /숏폼으로 보기[\s\S]*https:\/\/youtube\.com\/shorts\/Bsve87pc88Q[\s\S]*💬/);
  }
  // with six step photos the server would push the sixth out (and its marker): the app takes one fewer so that never happens
  const c = cafe(rec(8), "retro");
  const six = cafeDecoHtml(c.blocks, "retro", (k) => k < 6);
  assert.equal([...withThumb(six, SHORT, 6).matchAll(/<img src='#(\d+)' \/>/g)].length, 6, "the sixth step photo's marker went");
});

test("카페가 받는 사진 수는 서버와 같다 (NaverPublish.MAX_PHOTOS)", { skip: !fs.existsSync(path.resolve("..", "..", "services", "app-service", "src", "main", "java", "com", "robotable", "app", "NaverPublish.java")) && "the server source is not checked out here" }, () => {
  const java = fs.readFileSync(path.resolve("..", "..", "services", "app-service", "src", "main", "java", "com", "robotable", "app", "NaverPublish.java"), "utf8");
  assert.equal(Number(/MAX_PHOTOS\s*=\s*(\d+)/.exec(java)?.[1]), CAFE_MAX_PHOTOS);
});

// ---------- 4. 사람이 쓴 말투 ----------
// 광고·번역투·로봇 목록 같은 말. 이 가운데 하나라도 글에 있으면 AI 가 쓴 티가 난다.
const BANNED = /완벽|환상적|최고의|대박|강추|추천드|소개해 ?드|소개합니다|알아보겠|살펴보겠|해 ?보세요|해 ?보시|놓치지 ?마|지금 바로|여러분 ?[,!]|에 있어서|을 통해|에 의해|이러한|결론적으로|!{2,}|\?{2,}|ㅋ{4,}|\d+\s*단계\s*[:：]|STEP|No\.|【|】|분이면|조리 시간은/;
const shapes: [string, Rec][] = [
  ["정보를 다 적은 4단계", rec(4)],
  ["정보 없는 1단계", bare(1)],
  ["정보 없는 3단계, 표시 끔", bare(3, { mark: false })],
  ["6단계", rec(6, { dish: "김치볶음밥" })],
  ["10단계", rec(10)],
  ["30단계", rec(30, { duration: 1200 })],
];

test("어느 스타일도 광고 문구·번호 목록·소제목·이모지 남발이 없다 (글 모양 6가지 × 스타일 8가지)", () => {
  for (const [name, r] of shapes) for (const tone of tones) {
    const { c, html } = post(r, tone);
    const lines = [c.title, ...paragraphs(html).filter((p) => !isPhoto(p)).map(plain)];
    for (const t of lines) {
      assert.doesNotMatch(t, BANNED, `${name} / ${tone}: "${t.slice(0, 40)}"`);
      assert.doesNotMatch(t, /^\s*(\d+\s*[.)]|[①-⑩])\s/, `${name} / ${tone}: a numbered list line "${t.slice(0, 20)}"`);
      assert.ok(emoji(t) <= 1 || t === lines[0] && emoji(t) <= 2, `${name} / ${tone}: too many emoji in "${t.slice(0, 40)}"`);
    }
    assert.ok(emoji(lines.slice(1).join("")) <= 3, `${name} / ${tone}: emoji in the whole post`);
    assert.ok(emoji(c.title) <= 1, `${name} / ${tone}: emoji in the title`);
    // short paragraphs: the opening carries three sentences at most and a step two
    const steps = c.blocks.filter((b) => b.kind === "step");
    steps.forEach((b) => assert.ok((b.text.match(/[.!?]|ㅋㅋ/g) ?? []).length <= 3, `${name} / ${tone}: a step paragraph is too long: ${b.text}`));
  }
});

test("모든 스타일의 틀이 갖춰져 있고 채우지 못한 자리표가 글에 남지 않는다", () => {
  for (const tone of tones) {
    const k = KITS[tone].cafe;
    for (const pool of [k.lead.first, k.lead.mid, k.lead.last, k.tail, k.titles]) assert.ok(pool.length > 0, `${tone}`);
    assert.ok(k.lead.first.every(Boolean) && k.lead.last.every(Boolean), `${tone}: the first and the last step always begin with a word`);
    assert.ok(k.tail.every((x) => /^[.!]$| ㅋㅋ$/.test(x)), `${tone}: a step ends with a mark or a laugh`);
  }
  for (const [name, r] of shapes) for (const tone of tones) assert.doesNotMatch(cafe(r, tone).text, /\{[a-z]+\}|undefined|NaN|null/, `${name} / ${tone}`);
});

test("단계마다 말이 다르다: 이웃한 단계가 같은 말로 시작하지 않고, 시간 말투가 세 가지 이상 돌아간다", () => {
  for (const tone of tones) {
    const c = cafe(rec(6), tone);
    const words = c.blocks.filter((b) => b.kind === "step").map((b) => b.text);
    assert.equal(new Set(words).size, 6, `${tone}: six different paragraphs`);
    const first = words.map((w) => w.split(" ")[0]);
    first.forEach((w, i) => { if (i) assert.notEqual(w, first[i - 1], `${tone}: steps ${i} and ${i + 1} begin with the same word "${w}"`); });
    const forms = new Set(words.map((w) => (/걸렸어요|걸렸네요|영상으로는|시간은|쯤 [가-힣 ]*했어요|쯤 [가-힣 ]*어요\./.exec(w) ?? ["none"])[0]));
    assert.ok(forms.size >= 3, `${tone}: ${[...forms].join(" / ")}`);
  }
});

test("같은 기록은 늘 같은 글이다 (모델·무작위 없음): 백 번 만들어도 같고, 다른 기록은 다른 말로 시작할 수 있다", () => {
  const r = rec(5);
  for (const tone of tones) {
    const once = JSON.stringify(cafe(r, tone));
    for (let i = 0; i < 100; i++) assert.equal(JSON.stringify(cafe(r, tone)), once);
  }
  const openings = new Set(["a", "b", "c", "d", "e", "f", "g", "h"].map((id) => cafe(rec(5, { id }), "retro").blocks.find((b) => b.kind === "step")!.text.split(" ")[0]));
  assert.ok(openings.size >= 2, "the first step does not begin the same way for every record");
});

// ---------- 5. 기록에 있는 것만, 있는 것은 모두 ----------
const LABELS: [string, RegExp][] = [
  ["팬에 기름 두르기", /팬에 기름 .*둘렀어요/],
  ["양파 볶기", /양파 .*볶았어요/],
  ["양념 소고기 넣고 볶기", /양념 소고기 넣고 .*볶았어요/],
  ["팽이버섯 넣고 마무리", /팽이버섯 넣고 마무리했어요/],
  ["소고기·채소 볶기", /소고기하고 채소 .*볶았어요/],   // 고기의 "기" 를 동사로 읽어 "소고고" 가 되지 않는다
  ["양파·마늘 볶기", /양파하고 마늘 .*볶았어요/],
  ["볶기·섞기", /볶고 섞었어요/],
  ["재료 손질·넣기", /재료 손질하고 넣었어요/],
  ["끓이거나 익히기", /끓이거나 .*익혔어요/],   // "끓이거나를" 같은 조사를 붙이지 않는다
  ["고기 재우기", /고기 .*재워 뒀어요/],
  ["팬 달구기", /팬 .*달궜어요/],
  ["파스타 면 삶기", /파스타 면 .*삶았어요/],
  ["소스 만들기", /소스 .*만들었어요/],
  ["재료 손질하기", /재료 손질했어요/],
  ["고기 밑간", /고기 밑간했어요/],
  ["소스", /소스는 이렇게 했어요/],
];

test("모든 단계가 글에 있고 단계 이름의 말이 그대로 쓰인다 (스타일 8가지)", () => {
  for (const tone of tones) {
    const r = rec(LABELS.length, { steps: LABELS.map(([label], i) => ({ label, start: i * 30, end: i * 30 + 30, thumb: `t${i}` })), duration: LABELS.length * 30 });
    const words = cafe(r, tone).blocks.filter((b) => b.kind === "step").map((b) => b.text);
    assert.equal(words.length, LABELS.length, tone);
    LABELS.forEach(([label, want], i) => assert.match(words[i], want, `${tone}: "${label}" -> "${words[i]}"`));
  }
});

test("긴 기록(30단계)에서도 모든 단계의 글이 순서대로 있고, 사진은 처음 6개에만 붙는다", () => {
  const r = rec(30, { duration: 1200 });
  const c = cafe(r, "wide");
  const words = c.blocks.filter((b) => b.kind === "step");
  assert.equal(words.length, 30);
  assert.equal(words.filter((b) => b.photo != null).length, 6);
  words.forEach((b, i) => assert.match(b.text, new RegExp(NAMES[i % NAMES.length].split(" ")[0]), `step ${i + 1}`));
});

test("걸린 시간은 영상 속 단계 길이에서만 온다: 8초 이상인 단계만, 가까운 5초로 읽고, 영상 기준이라고 첫머리에서 밝힌다", () => {
  const r = bare(4, { steps: [{ label: "팬에 기름 두르기", start: 0, end: 42 }, { label: "양파 볶기", start: 42, end: 111 }, { label: "간장 넣기", start: 111, end: 117 }, { label: "그릇에 담기", start: 117, end: 182 }], duration: 182 });
  for (const tone of tones) {
    const c = cafe(r, tone), words = c.blocks.filter((b) => b.kind === "step").map((b) => b.text);
    assert.match(words[0], /40초/, `${tone}: 42 s`);
    assert.match(words[1], /1분 10초/, `${tone}: 69 s`);
    assert.doesNotMatch(words[2], /\d+초|\d+분/, `${tone}: a 6 s step has no time`);
    assert.match(words[3], /1분 5초/, `${tone}: 65 s`);
    assert.match(c.blocks[0].text, /영상은 3분쯤 찍었고 단계별 시간은 영상 기준이에요/, tone);
  }
  // no step is long enough: nothing about time is claimed at all
  const quick = bare(2, { steps: [{ label: "볶기", start: 0, end: 5 }, { label: "담기", start: 5, end: 9 }], duration: 9 });
  const c = cafe(quick, "retro");
  assert.doesNotMatch(c.blocks.filter((b) => b.kind === "step").map((b) => b.text).join(" "), /초|분/);
  assert.doesNotMatch(c.blocks[0].text, /단계별 시간/);
  assert.equal(MIN_TIMED, 8);
});

test("사람이 적은 것은 글에 그대로 쓰이고, 적지 않은 것은 지어내지 않는다 (소개·재료·인분·난이도·팁)", () => {
  for (const tone of tones) {
    const c = cafe(rec(4), tone), b = c.blocks;
    assert.equal(b[0].kind, "open");
    assert.ok(b[0].text.startsWith("퇴근하고 급하게 만들었어요."), `${tone}: the person's own intro is the first sentence`);
    assert.match(b[0].text, /2인분 만들었고 난이도는 쉬운 편이에요\./, tone);
    assert.equal(b[1].kind, "ingr");
    assert.ok(b[1].text.includes("소고기 300g, 양파 1개, 팽이버섯 1봉"), tone);
    const tip = b.find((x) => x.kind === "tip")!;
    assert.ok(tip.text.endsWith("양파는 투명해질 때까지 볶아요."), `${tone}: the tip as written, after the lead-in`);
    assert.equal(b.findIndex((x) => x.kind === "tip"), b.length - 3, `${tone}: the tip is after the steps and before the question and the app line`);
    // and nothing is made up when the person wrote nothing
    const none = cafe(bare(4), tone).text;
    assert.doesNotMatch(none, /인분|난이도|재료는|재료부터|그날은|팁|메모 한 줄/, tone);
  }
});

test("쿠킹테이블 표시는 표시를 켠 기록에만, 끝에 조용한 한 줄로 나온다", () => {
  for (const tone of tones) {
    const on = cafe(rec(4), tone), ps = paragraphs(cafeDecoHtml(on.blocks, tone, () => true));
    assert.equal(ps.filter((p) => /쿠킹테이블/.test(p)).length, 1, tone);
    assert.equal(on.blocks.at(-1)!.kind, "mark");
    assert.ok(!ps.at(-1)!.includes("<b>") && !/\p{Extended_Pictographic}/u.test(ps.at(-1)!), `${tone}: low-key: no bold, no emoji`);
    assert.ok(plain(ps.at(-1)!).length <= 25, tone);
    const off = cafe(rec(4, { mark: false }), tone);
    assert.doesNotMatch(off.text + JSON.stringify(cafeDecoHtml(off.blocks, tone, () => true)), /쿠킹테이블|COOKING/, tone);
    assert.notEqual(off.blocks.at(-1)!.kind, "mark");
  }
});

// ---------- 6. 복사해서 붙이는 글, 표시 없는 글, 낱말 ----------
test("복사하는 글에는 사진이 들어갈 자리가 (사진 k) 줄로 그 단계 글 바로 위에 있다 (사진이 있는 단계만, 처음 6개)", () => {
  const r = rec(8, { steps: steps(8).map((s, i) => (i === 1 ? { ...s, thumb: undefined } : s)) });
  const c = cafe(r, "retro");
  const lines = c.text.split("\n");
  const words = c.blocks.filter((b) => b.kind === "step").map((b) => b.text);
  [0, 2, 3, 4, 5].forEach((k, n) => assert.equal(lines[lines.indexOf(words[k]) - 1], `(사진 ${n + 1})`, `step ${k + 1} gets photo ${n + 1}`));
  assert.equal(lines[lines.indexOf(words[1]) - 1], "", "a step without a photo has no mark");
  assert.ok(!c.text.includes("(사진 6)") && !lines[lines.indexOf(words[7]) - 1].startsWith("(사진"), "steps past the sixth have none");
  assert.ok(!/\(사진/.test(cafe(rec(4, { steps: steps(4, 40, false) }), "retro").text), "no photos, no marks");
  assert.ok(c.text.startsWith(c.title + "\n\n"));
});

test("스타일 없이 올리는 글(cafeHtml)도 같은 차례다: 사진이 그 단계 글 바로 위, 따옴표와 태그는 정리된다", () => {
  const r = rec(3, { dish: "김치<b>볶음밥</b>", steps: [{ label: "\"설탕\" 넣기 <script>x</script>", start: 0, end: 60, thumb: "t0" }, { label: "볶기", start: 60, end: 120, thumb: "t1" }, { label: "담기", start: 120, end: 180 }] });
  const c = cafe(r, "retro"), html = cafeHtml(c.blocks, (k) => k < 2);
  const ps = paragraphs(html), words = c.blocks.filter((b) => b.kind === "step");
  assert.equal(ps[ps.findIndex((p) => p === "<p><img src='#0' /></p>") + 1].includes("설탕"), true);
  assert.equal(ps.filter(isPhoto).length, 2);
  assert.ok(html.indexOf("<img src='#1' />") > html.indexOf("<img src='#0' />"));
  assert.ok(!/<script|<b>/.test(html) && !/"/.test(html.replace(/<img src='#\d+' \/>/g, "")));
  assert.equal(words.length, 3);
});

test("말로 읽는 낱말: 시간, 차례, 단계 이름", () => {
  assert.equal(spoken(42), "40초");
  assert.equal(spoken(69), "1분 10초");
  assert.equal(spoken(65), "1분 5초");
  assert.equal(spoken(120), "2분");
  assert.equal(spoken(248, 30), "4분");
  assert.equal(spoken(3720), "1시간 2분");
  assert.equal(spoken(0), "");
  assert.equal(spoken(Number.NaN), "");
  assert.equal(spoken(-5), "");
  assert.deepEqual([1, 2, 3, 10, 11].map(ordinal), ["첫 번째", "두 번째", "세 번째", "열 번째", "11번째"]);
  const sentence = (l: string) => { const s = said(l); return `${s.head}${s.verb}`; };
  assert.equal(sentence("양파 볶기"), "양파 볶았어요");
  assert.equal(sentence("집어넣기"), "집어넣었어요");
  assert.equal(sentence("지켜보기"), "지켜봤어요");   // 긴 끝말이 먼저: "보기" 가 아니라 "지켜보기"
  assert.equal(sentence("달걀 풀기."), "달걀 풀었어요");
  assert.equal(sentence("볶기 (뒤)"), "볶았어요");
  assert.equal(sentence(""), "이 단계도 했어요");
  assert.equal(sentence("   "), "이 단계도 했어요");
  assert.deepEqual(said("양파 볶기"), { lead: true, head: "양파 ", verb: "볶았어요", durative: true });
  assert.deepEqual(said("간장 넣기"), { lead: true, head: "간장 ", verb: "넣었어요", durative: false });
  assert.equal(said("소스").lead, false, "a name that is not an action is only named: no lead word in front of it");
  assert.equal(sentence("밥"), "밥은 이렇게 했어요");
  assert.equal(sentence("김치"), "김치는 이렇게 했어요");
});

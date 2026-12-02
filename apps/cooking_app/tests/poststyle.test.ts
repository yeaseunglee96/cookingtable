// S15P31E109-747 (제품 책임자 신고: "블로그 글, SNS 카드, 카페 후기에서 스타일 옵션을 눌러도 대부분 변하지 않는다"):
// 스타일 8가지를 누르면 블로그 글·카페 후기·SNS 캡션·SNS 카드가 눈에 띄게 달라지는지 확인한다. 같은 기록으로 어느 두 스타일을 골라도 다르다.
// 순수 함수만 쓴다(모델·서버·화면 없음): 글은 domain.ts, 틀은 poststyle.ts, 카드는 cardskin.ts.
import assert from "node:assert/strict";
import { test } from "node:test";
import { cardSet, fitText, shadeAt, SKINS, skinOf, type CardSpec } from "../src/lib/cardskin";
import { BLOG_DESIGNS } from "../src/lib/blogdesign";
import { blog, cafe, did, phrase, sentence, shortWords, sns } from "../src/lib/domain";
import { blogDecoHtml, cafeDecoHtml } from "../src/lib/postdeco";
import { contrast, fill, KITS, verbTable, type Register } from "../src/lib/poststyle";
import { TONES, type Tone } from "../src/lib/stylecore";
import type { Rec } from "../src/lib/types";

const tones = TONES.map(([t]) => t);
const pairs: [Tone, Tone][] = tones.flatMap((a, i) => tones.slice(i + 1).map((b) => [a, b] as [Tone, Tone]));
const base: Rec = {
  id: "r1", dish: "김치볶음밥", date: "2026-10-27", duration: 300, train: true, mark: true, mime: "video/mp4",
  steps: [{ label: "팬 달구기", start: 0, end: 30 }, { label: "김치 넣고 볶기", start: 30, end: 200 }, { label: "그릇에 담기", start: 200, end: 300 }],
  info: { ingr: "김치 1컵, 밥 1공기", serv: "1", servConfirmed: true, level: "쉬움", levelConfirmed: true, note: "야식으로 최고", tip: "김치를 먼저 볶아요" },
};
// 여러 모양의 기록: 정보를 다 적은 기록, 아무것도 안 적은 기록, 단계 하나, 단계 열 개와 긴 이름
const records: [string, Rec][] = [
  ["정보를 다 적은 기록", base],
  ["정보 없는 기록", { ...base, id: "r2", info: undefined }],
  ["단계 하나", { ...base, id: "r3", steps: [{ label: "볶기·섞기", start: 0, end: 60 }], info: undefined }],
  ["단계 열 개, 긴 이름", {
    ...base, id: "r4", dish: "매콤한 크림치즈 해물 리조또 덮밥", mark: false, duration: 640,
    steps: Array.from({ length: 10 }, (_, i) => ({ label: i % 2 ? "새우와 베이컨과 버섯을 넣고 볶기" : "쌀 넣기", start: i * 60, end: i * 60 + 60 })),
  }],
];

const lines = (t: string) => t.split("\n").filter((l) => l.trim());
// the share of a's non-empty lines that b does not have
const differing = (a: string, b: string) => { const B = new Set(lines(b)); const A = lines(a); return A.filter((l) => !B.has(l)).length / A.length; };

test("어느 두 스타일을 골라도 블로그 글이 다르다: 줄의 40 % 이상이 서로 다르다", () => {
  for (const [name, r] of records) for (const [a, b] of pairs) {
    const x = blog(r, a).text, y = blog(r, b).text;
    assert.notEqual(x, y, `${name}: ${a} / ${b}`);
    assert.ok(differing(x, y) >= 0.4 && differing(y, x) >= 0.4, `${name}: ${a} / ${b} 블로그 글이 거의 같다 (${differing(x, y).toFixed(2)})`);
  }
});

test("어느 두 스타일을 골라도 카페 후기가 다르다: 줄의 40 % 이상이 서로 다르다", () => {
  for (const [name, r] of records) for (const [a, b] of pairs) {
    const x = cafe(r, a).text, y = cafe(r, b).text;
    assert.notEqual(x, y, `${name}: ${a} / ${b}`);
    assert.ok(differing(x, y) >= 0.4 && differing(y, x) >= 0.4, `${name}: ${a} / ${b} 카페 후기가 거의 같다 (${differing(x, y).toFixed(2)})`);
    assert.notEqual(cafe(r, a).title, cafe(r, b).title, `${name}: ${a} / ${b} 카페 제목`);
  }
});

test("어느 두 스타일을 골라도 SNS 캡션이 다르다: 줄의 절반 이상이 서로 다르다", () => {
  for (const [name, r] of records) for (const [a, b] of pairs) {
    const x = sns(r, a).text, y = sns(r, b).text;
    assert.notEqual(x, y, `${name}: ${a} / ${b}`);
    assert.ok(differing(x, y) >= 0.5 && differing(y, x) >= 0.5, `${name}: ${a} / ${b} 캡션이 거의 같다 (${differing(x, y).toFixed(2)})`);
  }
});

test("블로그 글은 제목 틀·첫 문장·소제목·단계 이름표·마무리·해시태그가 스타일마다 모두 다르다", () => {
  for (const [name, r] of records) {
    const docs = tones.map((t) => blog(r, t).doc);
    const unique = (pick: (d: (typeof docs)[number]) => string) => new Set(docs.map(pick)).size;
    assert.equal(unique((d) => d.title), 8, `${name}: 제목`);
    assert.equal(unique((d) => (r.info?.note ? d.intro[1] : d.intro[0])), 8, `${name}: 첫 문장`);
    assert.equal(unique((d) => d.heads.steps), 8, `${name}: 소제목`);
    assert.equal(unique((d) => d.steps[0].title), 8, `${name}: 첫 단계 이름표`);
    assert.equal(unique((d) => d.outro), 8, `${name}: 마무리`);
    assert.equal(unique((d) => d.tags), 8, `${name}: 해시태그`);
  }
});

test("단계 문장은 스타일의 말투로 끝난다: 합쇼·해요·느낌표·과거·권유", () => {
  const step = (t: Tone) => blog(base, t).doc.steps[1].body;   // 김치 넣고 볶기
  assert.match(step("magazine"), /^김치 넣고 볶아 줍니다\./);
  assert.match(step("neon"), /^김치 넣고 볶아요\./);
  assert.match(step("retro"), /^김치 넣고 볶아요!/);
  assert.match(step("polaroid"), /^김치 넣고 볶았어요\./);
  assert.match(step("wide"), /^김치 넣고 볶아 보세요\./);
  assert.match(step("counter"), /^3단계 중 2번째, 김치 넣고 볶아요\./);   // 큰 숫자 카운터는 문장 앞에 "몇 번째"를 붙인다
  assert.ok(new Set(tones.map((t) => step(t).replace(/\(.*\)/, ""))).size >= 6);
});

test("SNS 카드: 어느 두 스타일을 골라도 카드 디자인이 다르다(색·표지·단계 번호·진행 표시를 합쳐 스무 군데 가까이 다르다)", () => {
  const flat = (o: unknown, p = ""): Record<string, string> => Object.fromEntries(Object.entries(o as object).flatMap(([k, v]) => (v && typeof v === "object" ? Object.entries(flat(v, `${p}${k}.`)) : [[`${p}${k}`, String(v)]])));
  for (const [a, b] of pairs) {
    const x = flat(SKINS[a]), y = flat(SKINS[b]);
    const diff = Object.keys(x).filter((k) => x[k] !== y[k]);
    assert.ok(diff.length >= 15, `${a} / ${b}: ${diff.length}군데만 다르다`);
    for (const key of ["pal.bg", "pal.accent", "sum.head"]) assert.notEqual(x[key], y[key], `${a} / ${b}: ${key}`);
    // 표지도 사진 처리(어둡게·그늘)·제목 모양(정렬·색·테두리·빛번짐·스티커)·작은 글·테두리·맺음말 가운데 둘 이상이 다르다
    const cover = Object.keys(x).filter((k) => k.startsWith("cover.") && x[k] !== y[k]);
    assert.ok(cover.length >= 2, `${a} / ${b}: 표지가 거의 같다 (${cover.join(", ")})`);
    // 단계 카드의 모양(번호 글·사진 배치·번호 자리·진행 표시·단계 이름 꾸밈·가는 줄)에서도 하나 이상 다르다
    assert.ok(["step.no", "step.layout", "step.noAt", "step.progress", "step.cap", "step.rules"].some((key) => x[key] !== y[key]), `${a} / ${b}: 단계 카드가 같은 모양`);
  }
  // 단계 카드를 그리는 방식도 갈린다: 사진 전체 / 위 65 % + 스티커 / 폴라로이드 종이, 진행 표시는 막대·점·숫자·선·없음
  assert.deepEqual([...new Set(tones.map((t) => skinOf(t).step.layout))].sort(), ["full", "paper", "top"]);
  assert.deepEqual([...new Set(tones.map((t) => skinOf(t).step.progress))].sort(), ["bars", "count", "dots", "line", "none"]);
  assert.deepEqual([...new Set(tones.map((t) => skinOf(t).cover.kind))].sort(), ["paper", "photo"]);
});

test("SNS 카드 명세: 어느 두 스타일을 골라도 카드의 글이 다르다(한 장만 같을 수 있다)", () => {
  for (const [name, r] of records) for (const [a, b] of pairs) {
    const x = cardSet(r, a).cards.map((c) => JSON.stringify(c)), y = new Set(cardSet(r, b).cards.map((c) => JSON.stringify(c)));
    const same = x.filter((c) => y.has(c)).length;
    assert.ok(same <= 1, `${name}: ${a} / ${b}: 같은 카드 ${same}장`);
    assert.notEqual(JSON.stringify(cardSet(r, a)), JSON.stringify(cardSet(r, b)), `${name}: ${a} / ${b}`);
  }
});

test("SNS 카드 구성: 표지, (재료를 적었을 때만) 재료, 단계마다 한 장, 한 장 레시피 — 모든 스타일이 같은 구성이다", () => {
  for (const [name, r] of records) for (const t of tones) {
    const { cards } = cardSet(r, t);
    const hasIngr = !!r.info?.ingr;
    assert.deepEqual(cards.map((c) => c.kind), ["cover", ...(hasIngr ? ["ingr"] : []), ...r.steps.map(() => "step"), "sum"], `${name}: ${t}`);
    const steps = cards.filter((c): c is Extract<CardSpec, { kind: "step" }> => c.kind === "step");
    steps.forEach((c, i) => { assert.equal(c.label, r.steps[i].label, `${name}: ${t} 단계 이름`); assert.equal(c.i, i); });
  }
});

test("진행 표시는 단계 수만큼 칸이 있고 단계마다 하나씩 채워진다", () => {
  for (const [name, r] of records) for (const t of tones) {
    const steps = cardSet(r, t).cards.filter((c) => c.kind === "step") as Extract<CardSpec, { kind: "step" }>[];
    steps.forEach((c, i) => { assert.equal(c.total, r.steps.length, `${name}: ${t}`); assert.equal(c.filled, i + 1, `${name}: ${t} ${i + 1}번째`); });
  }
});

test("단계 번호는 스타일의 모양으로 나온다", () => {
  const no = (t: Tone, i = 1) => (cardSet(base, t).cards.filter((c) => c.kind === "step") as Extract<CardSpec, { kind: "step" }>[])[i].no;
  assert.equal(no("retro"), "STEP 02");
  assert.equal(no("magazine"), "02");
  assert.equal(no("neon"), "02");
  assert.equal(no("counter"), "2");
  assert.equal(no("sticker"), "STEP 2");
  assert.equal(no("polaroid"), "2번째 컷 / 3");
  assert.equal(no("timeline"), "2단계 · 0:30");
  assert.equal(no("wide"), "STEP 02");
});

test("글에 채우지 못한 자리표나 undefined·NaN 이 남지 않는다 (글·카드·HTML 모두)", () => {
  for (const [name, r] of records) for (const t of tones) {
    const texts = [blog(r, t).text, cafe(r, t).text, sns(r, t).text, JSON.stringify(cardSet(r, t).cards), ...BLOG_DESIGNS.map(([d]) => blogDecoHtml(blog(r, t).doc, d, () => true)), cafeDecoHtml(cafe(r, t).blocks, t, () => true)];
    for (const x of texts) assert.doesNotMatch(x, /\{[a-z]+\}|undefined|NaN|\[object Object\]|null/, `${name}: ${t}: ${x.match(/.{0,20}(\{[a-z]+\}|undefined|NaN|\[object Object\]|null).{0,20}/)?.[0]}`);
  }
});

test("틀(KITS)의 자리표는 아는 것만 쓴다: 요리 이름·단계 수·길이·인분·번호·시각·재료", () => {
  const known = new Set(["d", "n", "nn", "dur", "sv", "i", "t", "x", "no", "label", "s", "o"]);   // o: 첫 번째·두 번째 (카페 후기, S15P31E109-862)
  const all = (o: unknown): string[] => (typeof o === "string" ? [o] : Array.isArray(o) ? o.flatMap(all) : o && typeof o === "object" ? Object.values(o).flatMap(all) : []);
  for (const t of tones) for (const tpl of all(KITS[t])) for (const m of tpl.matchAll(/\{([^}]*)\}/g)) assert.ok(known.has(m[1]), `${t}: 모르는 자리표 {${m[1]}} in ${tpl}`);
  assert.equal(fill("{d} {n}단계", { d: "불고기", n: 4 }), "불고기 4단계");
  assert.equal(fill("STEP {nn}", { i: 3 }), "STEP 03");
  assert.equal(fill("{d}", {}), "{d}", "값이 없는 자리표는 그대로 둔다(시험이 잡아낸다)");
});

test("정보를 적지 않은 기록에는 인분·난이도·조리 경험을 지어내지 않는다 (카드와 캡션까지)", () => {
  const r = records[1][1];
  for (const t of tones) {
    const text = JSON.stringify(cardSet(r, t).cards) + sns(r, t).text + blog(r, t).text + cafe(r, t).text;
    assert.doesNotMatch(text, /냉장고|팬 하나|퇴근|2인분|난이도|분 컷|분이면|조리 시간은|불 켜고 다 될/, t);
    assert.match(text, /촬영/, t);
  }
});

test("브랜드 이름은 사용자가 표시를 켠 기록에만 나온다", () => {
  const brand = /COOKING TABLE|쿠킹테이블/;
  for (const t of tones) {
    assert.doesNotMatch(JSON.stringify(cardSet({ ...base, mark: false }, t).cards), brand, `${t}: 표시 끔`);
    assert.doesNotMatch(blog({ ...base, mark: false }, t).text, brand, `${t}: 표시 끔 (블로그)`);
  }
  assert.match(JSON.stringify(cardSet(base, "wide").cards), /COOKING TABLE/);
  assert.match(JSON.stringify(cardSet(base, "polaroid").cards), /COOKING TABLE/);
});

test("옛 스타일 이름은 느낌이 같은 새 스타일의 카드와 글이 된다", () => {
  assert.deepEqual(cardSet(base, "diet" as Tone).cards, cardSet(base, "counter").cards);
  assert.deepEqual(cardSet(base, "never heard of it" as Tone).cards, cardSet(base, "retro").cards);
  assert.equal(skinOf("warm" as Tone), SKINS.polaroid);
});

test("숏폼의 첫 줄·끝 줄(서버가 그리고 목소리가 읽는 말)은 이번 변경으로 바뀌지 않는다", () => {
  // 말투 여섯 가지가 그대로다: 같은 말투를 이어받는 스타일은 같은 말, 다른 말투는 다른 말
  assert.equal(shortWords(base, "retro").cta, "저장해두고 오늘 바로 해보세요");
  assert.equal(shortWords(base, "wide").cta, shortWords(base, "retro").cta);
  assert.equal(shortWords(base, "polaroid").cta, "오늘 하루도 수고했어요");
  assert.equal(shortWords(base, "counter").cta, "저장해두고 필요할 때 보세요");
  assert.equal(shortWords(base, "magazine").cta, "다음 편에서 계속");
  assert.equal(shortWords(base, "sticker").cta, "댓글로 꿀조합 알려줘요");
});

test("휴대폰용 글 크기 맞추기: 긴 제목은 작아지고 줄 수를 넘기지 않는다", () => {
  const short = fitText("불고기", 900, 108, 56, 2);
  assert.equal(short.size, 108);
  assert.deepEqual(short.lines, ["불고기"]);
  const long = fitText("매콤한 크림치즈 해물 리조또 덮밥 한 그릇", 900, 108, 56, 2);
  assert.ok(long.size < 108 && long.size >= 56);
  assert.ok(long.lines.length <= 2);
  const huge = fitText("가".repeat(60), 900, 108, 56, 2);
  assert.equal(huge.size, 56);
  assert.ok(huge.lines.length <= 2);
});

test("사진 위 제목은 밝은 장면에서도 읽힌다: 아래쪽 그늘이 부드럽게 짙어지고 제목 자리의 대비가 4.5:1 이상이다", () => {
  assert.equal(shadeAt(0, 0.9), 0);
  assert.equal(shadeAt(1, 0.9), 0.9);
  let prev = -1;
  for (let i = 0; i <= 20; i++) { const v = shadeAt(i / 20, 0.9); assert.ok(v >= prev, `${i}/20`); prev = v; }
  assert.ok(shadeAt(0.71, 1) > 0.7, "제목이 놓이는 곳에 그늘의 대부분이 있다");
  const gray = (v: number) => `#${[v, v, v].map((x) => Math.round(x).toString(16).padStart(2, "0")).join("")}`.toUpperCase();
  for (const t of tones) {
    const cv = skinOf(t).cover;
    if (cv.kind !== "photo" || cv.sticker) continue;   // 스티커는 제목 뒤에 자기 바탕이 있고, 폴라로이드는 종이 위에 쓴다
    assert.ok(cv.fade >= 0.5, `${t}: 아래쪽 그늘이 옅다 (${cv.fade})`);
    // 밝은 부엌(회색 70 %)에 사진 전체 어둡게와 아래쪽 그늘을 겹친 자리(그늘이 시작해서 70 % 내려온 곳)에서 제목의 대비
    const back = 178 * (1 - cv.shade) * (1 - shadeAt(0.71, cv.fade));
    assert.ok(contrast(cv.title, gray(back)) >= 4.5, `${t}: 제목 ${cv.title}이 ${gray(back)} 위에서 안 읽힌다`);
  }
  assert.equal(skinOf("retro").cover.stroke, "#000000", "레트로 제목은 검은 테두리를 두른다");
  assert.ok(skinOf("retro").cover.fade >= 0.9);
});

test("카페 후기 제목은 스타일마다 모양이 있다: 큰 숫자 카운터는 숫자로, 진행 타임라인은 시각순으로, 와이드는 단계로 펼쳐서", () => {
  const all = tones.flatMap((t) => KITS[t].cafe.titles.map((x) => [t, x] as const));
  assert.equal(new Set(all.map(([, x]) => x)).size, all.length, "같은 제목 틀이 두 스타일에 없다");
  for (const x of KITS.counter.cafe.titles) assert.ok(/숫자/.test(x) && x.includes("🔢"), x);
  for (const x of KITS.timeline.cafe.titles) assert.ok(/시각/.test(x), x);
  for (const x of KITS.wide.cafe.titles) assert.ok(/와이드/.test(x), x);
  // 어느 기록에서도 제목이 요리 이름과 단계 수 말고는 지어내지 않는다(자리표가 모두 채워진다)
  for (const [, r] of records) for (const t of tones) assert.doesNotMatch(cafe(r, t).title, /\{[a-z]+\}/, t);
});

// ---------- S15P31E109-963: a step name that ends in "~기" becomes a sentence in every style ----------
// In a blog post only "기름 달구기" stayed the bare name ("기름 달구기!") between lines such as "양파를 볶아요!": the verb table (poststyle.ts ROWS) had
// 22 verbs and 달구기 was not one of them. The table now holds 65 more cooking verbs (all but 누르기·쌓기·안치기 are ones the cafe voice, cafevoice.ts, already knows).
const REGISTERS: Register[] = ["합쇼", "해요", "느낌표", "과거", "권유"];

test("963 달구기: 어느 말투에서도 이름 그대로 남지 않고 그 말투의 문장이 된다", () => {
  const said: Record<Register, string> = {
    합쇼: "기름을 달궈 줍니다.", 해요: "기름을 달궈요.", 느낌표: "기름을 달궈요!", 과거: "기름을 달궜어요.", 권유: "기름을 달궈 보세요.",
  };
  for (const reg of REGISTERS) assert.equal(phrase("기름 달구기", reg), said[reg], reg);
  // the post of one record: the first step reads like the others in that style (느낌표 · 합쇼 · 과거 · 권유)
  const r: Rec = { ...base, steps: [{ label: "기름 달구기", start: 0, end: 20 }, { label: "양파 볶기", start: 20, end: 80 }] };
  assert.match(blog(r, "retro").doc.steps[0].body, /^기름을 달궈요!/);
  assert.match(blog(r, "magazine").doc.steps[0].body, /^기름을 달궈 줍니다\./);
  assert.match(blog(r, "polaroid").doc.steps[0].body, /^기름을 달궜어요\./);
  assert.match(blog(r, "wide").doc.steps[0].body, /^기름을 달궈 보세요\./);
  assert.match(blog(r, "retro").doc.steps[1].body, /^양파를 볶아요!/, "the verbs that were there keep their sentences");
  for (const t of tones) assert.doesNotMatch(blog(r, t).doc.steps[0].body, /구기[.!]/, `${t}: 이름 그대로 남지 않는다`);
  // the same for the older sentence helpers (domain.ts sentence / did), which read the same table now
  assert.equal(sentence("기름 달구기"), "기름을 달궈 줍니다.");
  assert.equal(did("기름 달구기"), "기름을 달궜어요.");
});

test("963 자주 나오는 요리 동사가 바르게 활용된다(ㅂ·ㅅ·르 불규칙과 받침에 따른 을/를 포함)", () => {
  const cases: [string, string][] = [
    ["팬 달구기", "팬을 달궈요."], ["웍 달구기", "웍을 달궈요."], ["물 붓기", "물을 부어요."], ["만두 찌기", "만두를 쪄요."],
    ["닭 튀기기", "닭을 튀겨요."], ["파 다지기", "파를 다져요."], ["감자 자르기", "감자를 잘라요."], ["쌀 씻기", "쌀을 씻어요."],
    ["물기 빼기", "물기를 빼요."], ["달걀 풀기", "달걀을 풀어요."], ["밥 짓기", "밥을 지어요."], ["김밥 말기", "김밥을 말아요."],
    ["반죽 누르기", "반죽을 눌러요."], ["뜸 들이기", "뜸을 들여요."], ["뚜껑 덮기", "뚜껑을 덮어요."], ["간 맞추기", "간을 맞춰요."],
    ["시금치 데치기", "시금치를 데쳐요."], ["다시마 우리기", "다시마를 우려요."], ["양념 버무리기", "양념을 버무려요."], ["소스 바르기", "소스를 발라요."],
    ["불 낮추기", "불을 낮춰요."], ["접시에 옮기기", "접시에 옮겨요."], ["불 지켜보기", "불을 지켜봐요."], ["5분 기다리기", "5분을 기다려요."],
    ["양파 볶기", "양파를 볶아요."], ["고기 굽기", "고기를 구워요."], ["고기 재우기", "고기를 재워 둬요."],   // the rows that were there before
  ];
  for (const [label, want] of cases) assert.equal(phrase(label, "해요"), want, label);
  assert.equal(phrase("5분 기다리기", "합쇼"), "5분을 기다립니다.", "a verb that is no 해 주는 action gets the plain polite ending");
  assert.equal(phrase("불 지켜보기", "권유"), "불을 지켜보세요.");
  assert.equal(phrase("쌀 안치기", "과거"), "쌀을 안쳤어요.");
});

test("963 더 긴 끝말이 먼저 맞는다: 곁들이기는 들이기보다, 꺼내기는 내기보다 먼저", () => {
  assert.equal(phrase("고명 곁들이기", "해요"), "고명을 곁들여요.", "'고명 곁을 들여요'가 되지 않는다");
  assert.equal(phrase("고명 곁들이기", "과거"), "고명을 곁들였어요.");
  assert.equal(phrase("냄비에서 꺼내기", "해요"), "냄비에서 꺼내요.");
  // 짧은 끝말이 긴 끝말의 끝에 붙는 쌍이 표 안에서 짧은 쪽이 앞서면 안 된다(sentence()는 위에서부터 처음 맞는 끝말을 쓴다)
  const ends = verbTable("해요").map(([end]) => end);
  assert.equal(new Set(ends).size, ends.length, "같은 끝말이 두 번 없다");
  ends.forEach((a, i) => ends.slice(i + 1).forEach((b) => assert.ok(!b.endsWith(a), `'${a}'가 더 긴 '${b}' 앞에 있다`)));
});

test("963 말투 표의 한 줄은 해요 칸을 바탕으로 과거·합쇼·권유 칸이 서로 맞는다(오타 방지)", () => {
  const eo = verbTable("해요"), past = verbTable("과거"), formal = verbTable("합쇼"), invite = verbTable("권유");
  const ssang = (ch: string) => String.fromCharCode(ch.charCodeAt(0) + 20);   // 받침 ㅆ을 더한다: 아 -> 았, 궈 -> 궜, 둬 -> 뒀
  const plainFormal = new Set(["예열하기", "재우기", "하기", "기다리기", "지켜보기", "맛보기"]);   // "~해 줍니다"가 아닌 합쇼체
  const plainInvite = new Set(["지켜보기", "맛보기"]);   // "~해 보세요"가 아닌 권유
  assert.ok(eo.length >= 22 + 60, `표가 줄지 않았다 (${eo.length}줄)`);
  eo.forEach(([end, word], i) => {
    assert.ok(end.endsWith("기") && word.endsWith("요"), end);
    assert.deepEqual([past[i][0], formal[i][0], invite[i][0]], [end, end, end], "네 표가 같은 차례다");
    const stem = word.slice(0, -1);   // "달궈요" -> "달궈"
    assert.equal(past[i][1], `${stem.slice(0, -1)}${ssang(stem.slice(-1))}어요`, `${end}: 과거 칸이 해요 칸과 맞는다`);
    if (!plainFormal.has(end)) assert.equal(formal[i][1], `${stem} 줍니다`, `${end}: 합쇼 칸`);
    if (!plainInvite.has(end)) assert.equal(invite[i][1], `${stem} 보세요`, `${end}: 권유 칸`);
  });
});

test("963 흔한 단계 이름은 모든 말투에서 이름 그대로 끝나지 않는다", () => {
  const common = ["팬 달구기", "기름 두르기", "물 붓기", "양파 썰기", "마늘 다지기", "채소 씻기", "고기 재우기", "양파 볶기", "고기 굽기", "만두 찌기", "닭 튀기기",
    "달걀 풀기", "밥 짓기", "뚜껑 덮기", "간 맞추기", "소스 바르기", "불 낮추기", "그릇에 담기", "접시에 옮기기", "김치 넣고 볶기", "볶기·섞기", "재료 손질하기"];
  for (const label of common) for (const reg of REGISTERS) assert.doesNotMatch(phrase(label, reg), /기[.!]$/, `${reg}: ${label}`);
});

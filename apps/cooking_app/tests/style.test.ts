// S15P31E109-747: the eight short designs, the speech style each inherits, and the style an earlier build saved.
// Pure: stylecore.ts has no storage and no React.
import assert from "node:assert/strict";
import { describe, test } from "node:test";
import { cardFormPlan, cardsNote, carouselPlan, CARDS_CACHE_MAX, createCardCache, MAX_CARD_STEPS, MAX_CARDS, readCards, serverCardKey, stepsForCards } from "../src/lib/servercardscore";
import { DEFAULT_STYLE, DEFAULT_TONE, LEGACY_TONE, migrateStyle, PERSONA, personaOf, TONE_INFO, TONES, toneOf, type Tone } from "../src/lib/stylecore";
import type { Rec, Step } from "../src/lib/types";

const KEYS = ["retro", "magazine", "neon", "counter", "sticker", "polaroid", "timeline", "wide"];
const SPEECH = ["speed", "vlog", "diet", "meme", "info", "story"];
const hangul = /[가-힣]/;

test("the eight designs come in the shown order, each with a Korean name and a Korean description", () => {
  assert.deepEqual(TONES.map(([k]) => k), KEYS);
  const names = TONES.map(([, n]) => n);
  assert.deepEqual(names, ["레트로 예능", "매거진 커버", "네온 야식", "큰 숫자 카운터", "스티커 라벨", "폴라로이드", "진행 타임라인", "와이드 스트레치"]);
  assert.equal(new Set(names).size, 8, "no two designs share a name");
  for (const [k, name] of TONES) {
    assert.ok(hangul.test(name), `${k}: the name is Korean`);
    assert.ok(k.length <= 20, `${k}: the server keeps made_with.tone up to 20 characters`);
    assert.ok(/^[a-z]+$/.test(k), `${k}: a plain ascii key`);
    const info = TONE_INFO[k];
    assert.ok(info && hangul.test(info) && info.length >= 25, `${k}: a description`);
    assert.ok(info.includes(":"), `${k}: starts with what it looks like`);
  }
  assert.deepEqual(Object.keys(TONE_INFO).sort(), [...KEYS].sort());
  assert.equal(DEFAULT_TONE, "retro");
  // one style drives every post: the card theme that used to be picked beside it is folded into the style (cardskin.ts)
  assert.deepEqual(DEFAULT_STYLE, { tone: "retro" });
});

test("every design inherits one of the six speech styles (words of the posts, voice, dressing) and the table matches the server's", () => {
  assert.deepEqual(Object.keys(PERSONA).sort(), [...KEYS].sort());
  for (const k of KEYS) assert.ok(SPEECH.includes(PERSONA[k as Tone]), k);
  // the same table as services/app-service ShortRender.Look.PERSONA (a server test reads this file and compares)
  assert.deepEqual(PERSONA, { retro: "speed", magazine: "story", neon: "vlog", counter: "info", sticker: "meme", polaroid: "vlog", timeline: "info", wide: "speed" });
  for (const k of KEYS) assert.equal(personaOf(k), PERSONA[k as Tone], k);
});

test("an older style name becomes the design that feels the same (the server maps them the same way)", () => {
  assert.deepEqual(LEGACY_TONE, {
    speed: "retro", vlog: "polaroid", diet: "counter", meme: "sticker", info: "timeline", story: "magazine",
    warm: "polaroid", clean: "timeline", fun: "sticker",
  });
  for (const [old, now] of Object.entries(LEGACY_TONE)) {
    assert.ok(KEYS.includes(now), `${old} -> ${now}`);
    assert.equal(toneOf(old), now);
  }
  assert.equal(toneOf("retro"), "retro", "a current name stays");
  for (const bad of [undefined, null, "", "nonsense", 5, {}, "toString", "__proto__"]) assert.equal(toneOf(bad), "retro", String(bad));
});

test("a speech style name (saved or passed by an older build) still reads as that speech style", () => {
  for (const old of SPEECH) assert.equal(personaOf(old), old, old);
  assert.equal(personaOf("warm"), "vlog");
  assert.equal(personaOf("clean"), "info");
  assert.equal(personaOf("fun"), "meme");
  for (const bad of [undefined, null, "", "nonsense", 5]) assert.equal(personaOf(bad), "speed", String(bad));
});

test("the saved style: nothing saved is the default, a current one is kept, an older one is moved and written again", () => {
  assert.deepEqual(migrateStyle(null), { style: { tone: "retro" }, changed: false });
  assert.deepEqual(migrateStyle(undefined), { style: { tone: "retro" }, changed: false });
  assert.deepEqual(migrateStyle(""), { style: { tone: "retro" }, changed: false });
  assert.deepEqual(migrateStyle(JSON.stringify({ tone: "neon" })), { style: { tone: "neon" }, changed: false });
  // the card theme an earlier build saved beside the style is not read any more (it is part of the style now) and is dropped when written again
  assert.deepEqual(migrateStyle(JSON.stringify({ tone: "neon", theme: "night" })), { style: { tone: "neon" }, changed: true });
  // what the six older builds could have saved
  for (const [old, now] of Object.entries(LEGACY_TONE)) {
    assert.deepEqual(migrateStyle(JSON.stringify({ tone: old, theme: "cream" })), { style: { tone: now }, changed: true }, old);
    assert.deepEqual(migrateStyle(JSON.stringify({ tone: old })), { style: { tone: now }, changed: true }, old);
  }
  // an unknown or missing tone falls back to the default design
  assert.deepEqual(migrateStyle(JSON.stringify({ tone: "mystery", theme: "night" })), { style: { tone: "retro" }, changed: true });
  assert.deepEqual(migrateStyle("{}"), { style: { tone: "retro" }, changed: true });
});

test("a broken saved value never breaks the screen: it is the default and gets written again", () => {
  for (const raw of ["not json", "[", "null", "42", "\"speed\"", "[1,2]", "true"]) {
    const r = migrateStyle(raw);
    assert.deepEqual(r.style, { tone: "retro" }, raw);
    assert.equal(r.changed, true, raw);
  }
});

test("after a restart the remembered style is the same, and it is not rewritten a second time", () => {
  for (const old of ["speed", "vlog", "diet", "meme", "info", "story", "warm", "clean", "fun"]) {
    const first = migrateStyle(JSON.stringify({ tone: old, theme: "night" }));
    assert.equal(first.changed, true, old);
    const stored = JSON.stringify(first.style);   // what loadStyle writes back
    const second = migrateStyle(stored);          // the next start
    assert.deepEqual(second.style, first.style, old);
    assert.equal(second.changed, false, old);
  }
});

// ---------- S15P31E109-870: the server draws the SNS cards in the style's own design ----------
// servercardscore.ts is the pure part: what the cards depend on (the key the card tab and the Instagram post share), the multipart request, the carousel
// request by media_id, the answer, and the few drawings kept for a while. The sending itself (servercards.ts) needs the phone and is not tested here.
describe("server cards (S15P31E109-870)", () => {
  const WORDS = ["양파", "당근", "감자", "마늘", "대파", "버섯", "소금", "후추", "간장", "설탕", "참기름", "고춧가루", "된장", "두부", "호박", "고기", "새우", "오징어", "조개", "계란", "김치", "치즈", "우유", "버터", "토마토", "바질", "레몬", "식초", "미역", "다시마", "깨소금", "청양고추", "부추", "쪽파", "깻잎", "상추", "무", "배추", "콩나물", "숙주"];
  // n steps that read differently from each other (neighbours with almost the same name would become one step), each with its own photo
  const steps = (n: number): Step[] => Array.from({ length: n }, (_, i) => ({ label: `${WORDS[i % WORDS.length]} 넣기`, start: i * 50, end: i * 50 + 50, thumb: `file:///p/${i}.jpg` }));
  const rec = (over: Partial<Rec> = {}, n = 4): Rec => ({ id: "r1", dish: "불고기", date: "2026-11-13", duration: 245, train: false, mark: true, mime: "video/mp4", steps: steps(n), ...over });
  const here = () => true;
  const field = (plan: ReturnType<typeof cardFormPlan>, name: string) => plan.fields.filter(([k]) => k === name).map(([, v]) => v);

  test("the key is the same for the same cards and different when anything on a card changes", () => {
    const base = serverCardKey(rec(), "retro");
    assert.equal(serverCardKey(rec(), "retro"), base, "a new object with the same content");
    assert.ok(base.startsWith("r1|"), "the record id leads, so one record's drawings can be forgotten together");
    // what the cards do not show does not matter: the share screen asks again after a sync or an upload and must reuse the drawing
    assert.equal(serverCardKey(rec({ stepRev: 3, uploadNote: "보냈어요", upload: { request_id: "x", state: "done", sent: "now" } }), "retro"), base);
    assert.equal(serverCardKey(rec({ steps: rec().steps.map((s) => ({ ...s, wrong: true, edited: true, confirmed: true })) }), "retro"), base);
    const edited = (i: number, change: Partial<Step>) => rec().steps.map((s, k) => (k === i ? { ...s, ...change } : s));
    const changes: Record<string, string> = {
      "a step name": serverCardKey(rec({ steps: edited(1, { label: "양파 썰기" }) }), "retro"),
      "a step start": serverCardKey(rec({ steps: edited(2, { start: 77 }) }), "retro"),
      "a step photo": serverCardKey(rec({ steps: edited(3, { thumb: "file:///p/new.jpg" }) }), "retro"),
      "the style": serverCardKey(rec(), "neon"),
      "the dish": serverCardKey(rec({ dish: "제육볶음" }), "retro"),
      "the brand mark": serverCardKey(rec({ mark: false }), "retro"),
      "the date": serverCardKey(rec({ date: "2026-11-14" }), "retro"),
      "the length in minutes": serverCardKey(rec({ duration: 400 }), "retro"),
      "the cover photo from the album": serverCardKey(rec({ coverPhoto: "file:///album/c.jpg" }), "retro"),
      "the person's one-line intro": serverCardKey(rec({ info: { ingr: "", serv: "", level: "", note: "퇴근 후 십 분이면 돼요", tip: "" } }), "retro"),
      "a confirmed level": serverCardKey(rec({ info: { ingr: "", serv: "", level: "보통", levelConfirmed: true, note: "", tip: "" } }), "retro"),
      "one step fewer": serverCardKey(rec({}, 3), "retro"),
    };
    for (const [what, key] of Object.entries(changes)) assert.notEqual(key, base, what);
    assert.equal(new Set(Object.values(changes)).size, Object.keys(changes).length, "and every change gives its own key");
    // an older style name is the design it became
    assert.equal(serverCardKey(rec(), "speed" as unknown as Tone), base);
    // a long picture address (a web photo is a data: URL of hundreds of KB) does not make the key long
    assert.ok(serverCardKey(rec({ steps: [{ label: "양파 넣기", start: 0, end: 9, thumb: "data:image/jpeg;base64," + "A".repeat(400_000) }] }), "retro").length < 40);
  });

  test("the request carries the dish, minutes, mark, style, the person's intro, the closing line, and each step's name and start", () => {
    const plan = cardFormPlan(rec(), "retro", here);
    assert.deepEqual(plan.fields.slice(0, 6), [
      ["dish", "불고기"], ["minutes", "4"], ["mark", "true"], ["style", "retro"], ["hook", ""], ["cta", "저장해두고 오늘 바로 해보세요"],
    ]);
    assert.deepEqual(field(plan, "label"), ["양파 넣기", "당근 넣기", "감자 넣기", "마늘 넣기"], "one name per step, in order");
    assert.deepEqual(field(plan, "at"), ["0", "50", "100", "150"], "the second each step starts in the video");
    assert.equal(field(plan, "level").length + field(plan, "serv").length, 0, "nothing the person did not choose");
    assert.deepEqual(field(plan, "date"), ["2026-11-13"]);
    // what the person wrote goes along; the unconfirmed defaults (servings 2, level 쉬움) do not
    const info = cardFormPlan(rec({ info: { ingr: "소고기", serv: "3", servConfirmed: true, level: "보통", levelConfirmed: true, note: "퇴근 후 십 분이면 돼요", tip: "" } }), "neon", here);
    assert.deepEqual([field(info, "hook"), field(info, "level"), field(info, "serv"), field(info, "style")], [["퇴근 후 십 분이면 돼요"], ["보통"], ["3"], ["neon"]]);
    const defaults = cardFormPlan(rec({ info: { ingr: "", serv: "2", level: "쉬움", note: "", tip: "" } }), "retro", here);
    assert.equal(field(defaults, "level").length + field(defaults, "serv").length, 0);
    // the brand mark switch, the minutes (at least 1), an older style name
    assert.deepEqual(field(cardFormPlan(rec({ mark: false }), "retro", here), "mark"), ["false"]);
    assert.deepEqual(field(cardFormPlan(rec({ duration: 20 }), "retro", here), "minutes"), ["1"]);
    assert.deepEqual(field(cardFormPlan(rec(), "vlog" as unknown as Tone, here), "style"), ["polaroid"]);
    // every style asks for its own closing line (the server draws it on the ending card)
    assert.notEqual(field(cardFormPlan(rec(), "sticker", here), "cta")[0], field(cardFormPlan(rec(), "retro", here), "cta")[0]);
    // the mark a split step carries is not said
    assert.deepEqual(field(cardFormPlan(rec({ steps: [{ label: "양파 볶기 (뒤)", start: 0, end: 9, thumb: "file:///p/0.jpg" }] }), "retro", here), "label"), ["양파 볶기"]);
    assert.equal(plan.fields.filter(([, v]) => typeof v !== "string").length, 0, "text only");
  });

  test("a step's photo goes up as photo_<its number>; a step whose photo is not on this phone is left out; the cover only when it is not the last step's photo", () => {
    const all = cardFormPlan(rec(), "retro", here);
    assert.deepEqual(all.files.map((f) => f.field), ["photo_0", "photo_1", "photo_2", "photo_3"], "S15P31E109-950: the last step's photo is the cover again, the one the server uses, so it is not sent twice");
    assert.deepEqual(all.files.map((f) => f.uri), steps(4).map((s) => s.thumb));
    assert.deepEqual(all.files.map((f) => f.type), ["image/jpeg", "image/jpeg", "image/jpeg", "image/jpeg"]);
    assert.deepEqual(all.files.map((f) => f.name), ["step1.jpg", "step2.jpg", "step3.jpg", "step4.jpg"]);
    const gone = cardFormPlan(rec(), "retro", (u) => u !== "file:///p/1.jpg");
    assert.deepEqual(gone.files.map((f) => f.field), ["photo_0", "photo_2", "photo_3"], "the numbers stay: step 2 is drawn on a plain background");
    assert.equal(field(gone, "label").length, 4, "the card for that step is still made");
    assert.deepEqual(cardFormPlan(rec(), "retro", () => false).files, [], "no photo at all: names only");
    // a cover from the album, or another step chosen as the cover, is sent as the cover
    const album = cardFormPlan(rec({ coverPhoto: "file:///album/c.jpg" }), "retro", here);
    assert.deepEqual(album.files.at(-1), { field: "cover", uri: "file:///album/c.jpg", name: "cover.jpg", type: "image/jpeg" });
    const second = cardFormPlan(rec({ cover: 1 }), "retro", here);
    assert.deepEqual(second.files.at(-1), { field: "cover", uri: "file:///p/1.jpg", name: "cover.jpg", type: "image/jpeg" });
    assert.equal(cardFormPlan(rec({ coverPhoto: "file:///album/c.jpg" }), "retro", (u) => u !== "file:///album/c.jpg").files.some((f) => f.field === "cover"), false, "a cover that is not here is not sent");
  });

  test("neighbours that read the same are one step, and a long record is kept to 30 steps spread over the whole recipe", () => {
    const same: Step[] = [
      { label: "팬 달구고 기름 두르기", start: 0, end: 12, thumb: "file:///p/a.jpg" }, { label: "기름 달구기", start: 12, end: 40, thumb: "file:///p/b.jpg" },
      { label: "양파 볶기", start: 40, end: 61, thumb: "file:///p/c.jpg" },
    ];
    const merged = cardFormPlan(rec({ steps: same }), "retro", here);
    assert.deepEqual(field(merged, "label"), ["팬 달구고 기름 두르기", "양파 볶기"]);
    assert.deepEqual(merged.files.map((f) => f.field), ["photo_0", "photo_1"]);
    assert.equal(merged.files[0].uri, "file:///p/b.jpg", "the photo of the longer part, as in the short");
    const many = rec({}, 40);
    assert.equal(many.steps.length, 40);
    const plan = cardFormPlan(many, "retro", here);
    assert.equal(field(plan, "label").length, MAX_CARD_STEPS);
    assert.equal(field(plan, "at").length, MAX_CARD_STEPS);
    assert.equal(field(plan, "label")[0], many.steps[0].label, "the first step stays");
    assert.equal(field(plan, "label").at(-1), many.steps[39].label, "and the last");
    assert.deepEqual(plan.files.map((f) => f.field), [...Array.from({ length: MAX_CARD_STEPS }, (_, i) => `photo_${i}`)]);   // -950: the last step is the cover, the one the server uses
    assert.equal(plan.files.at(-1)?.uri, many.steps[39].thumb);
    assert.equal(stepsForCards(steps(30)).length, 30, "30 steps are all kept");
    assert.equal(stepsForCards(steps(31)).length, 30);
    assert.equal(MAX_CARDS, 10, "an Instagram carousel is at most 10 pictures");
  });

  test("the carousel request names every card by its media_id, in order, after the caption and the record", () => {
    const cards = Array.from({ length: 6 }, (_, i) => ({ media_id: `ca4d5e10${String(i).padStart(24, "0")}` }));
    assert.deepEqual(carouselPlan({ id: "r1" }, "맛있어요 #집밥", cards), [
      ["caption", "맛있어요 #집밥"], ["record_id", "r1"], ...cards.map((c) => ["media_id", c.media_id]),
    ]);
    assert.equal(carouselPlan({ id: "r1" }, "가".repeat(3000), cards)[0][1].length, 2200, "the caption is cut to what Instagram takes");
    assert.equal(carouselPlan({ id: "r1" }, "x", Array.from({ length: 14 }, (_, i) => ({ media_id: String(i) }))).filter(([k]) => k === "media_id").length, MAX_CARDS);
  });

  test("the server's answer is read into cards; anything else is an error so that the phone draws its own", () => {
    const card = (kind: string, step: number, i: number) => ({ kind, step, from: step < 0 ? [] : [step], media_id: `ca4d5e10${String(i).padStart(24, "0")}`, url: `https://k15e109.p.ssafy.io/api/app/v1/publish/media/ca4d5e10${String(i).padStart(24, "0")}`, bytes: 400_000 + i });
    const answer = {
      style: "retro", width: 1080, height: 1350, format: "jpeg", steps: 12, shown: 8, merged: true, count: 10,
      cards: [card("cover", -1, 0), ...Array.from({ length: 8 }, (_, i) => card("step", i, i + 1)), card("end", -1, 9)], media_ids: [],
    };
    const got = readCards(answer);
    assert.equal(got.count, 10);
    assert.deepEqual(got.cards.map((c) => c.kind), ["cover", ...Array(8).fill("step"), "end"]);
    assert.deepEqual(got.media_ids, got.cards.map((c) => c.media_id), "in the order of the cards");
    assert.deepEqual([got.steps, got.shown, got.merged, got.width, got.height], [12, 8, true, 1080, 1350]);
    assert.equal(cardsNote(got), "10장 · 옆으로 넘겨 보세요 · 1080×1350 · 단계 12개를 8장으로 묶었어요");
    assert.equal(cardsNote({ count: 6, steps: 4, shown: 4, merged: false }), "6장 · 옆으로 넘겨 보세요 · 1080×1350");
    const bads: unknown[] = [null, undefined, "x", 5, {}, { cards: [] }, { cards: "no" }, { cards: [{ media_id: "a" }] }, { cards: [{ url: "https://x/y.jpg" }] },
      { cards: [{ media_id: "a", url: "javascript:alert(1)" }] }, { cards: Array.from({ length: 11 }, (_, i) => card("step", i, i)) }];
    for (const bad of bads) assert.throws(() => readCards(bad), /서버 카드 응답이 이상해요/, JSON.stringify(bad)?.slice(0, 60));
  });

  test("a drawing is made once, shared while it is under way and kept for a while; a failed one, an old one and a forgotten one are drawn again", async () => {
    let now = 1_000;
    const cache = createCardCache<string>({ keepMs: 100, max: 3, now: () => now });
    let made = 0;
    const make = (v: string) => () => { made++; return Promise.resolve(v); };
    const a = cache.get("r1|a", make("A")), b = cache.get("r1|a", make("other"));
    assert.equal(a, b, "the card tab and the post ask for the same drawing: one request");
    assert.equal(made, 1);
    assert.equal(await a, "A");
    now += 99;
    assert.equal(await cache.get("r1|a", make("B")), "A", "still kept");
    now += 2;
    assert.equal(await cache.get("r1|a", make("B")), "B", "older than keepMs: drawn again");
    assert.equal(made, 2);
    // a drawing that fails is forgotten (the next ask tries again); two asks while it is under way share its failure
    let tries = 0;
    const failing = () => { tries++; return Promise.reject(new Error("offline")); };
    const f1 = cache.get("r1|bad", failing), f2 = cache.get("r1|bad", failing);
    assert.equal(tries, 1);
    await assert.rejects(f1, /offline/);
    await assert.rejects(f2, /offline/);
    assert.equal(cache.size(), 1, "only the good drawing is kept");
    assert.equal(await cache.get("r1|bad", make("fixed")), "fixed", "tried again after the failure");
    // a make that throws at once is a failure too
    await assert.rejects(cache.get("r1|throws", () => { throw new Error("boom"); }), /boom/);
    assert.equal(cache.size(), 2);
    // only a few are kept: the one asked for longest ago goes first
    await cache.get("r2|x", make("X"));
    await cache.get("r3|y", make("Y"));
    assert.equal(cache.size(), 3, "at most `max` drawings are kept");
    assert.ok(CARDS_CACHE_MAX >= 3, "the real cache keeps a few");
    assert.equal(await cache.get("r1|a", make("A2")), "A2", "r1|a was asked for longest ago: it was let go and is drawn again");
    const before = made;
    assert.equal(await cache.get("r3|y", make("Y2")), "Y", "the recently asked for ones are still there");
    assert.equal(made, before);
    // forgetting one record's drawings (the server no longer has them)
    cache.drop((k) => k.startsWith("r3|"));
    assert.equal(await cache.get("r3|y", make("again")), "again");
  });
});

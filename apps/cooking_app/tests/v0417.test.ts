// 0.4.17 (장효준 2026-11-22 최종 미리보기 "이대로 구현"): 공유 화면 (a)(b)(c), 레시피 카드 계층 + 질문 카드, 촬영 준비의 휴대폰 고정.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { answer, answered, anyAnswered, ingrItems, ingrText, ingredientHints, noteHints, QUESTIONS } from "../src/lib/recipeqs";
import { pushSample, steadiness, STEADY_TEXT, STEADY_WINDOW, type Accel } from "../src/lib/steady";
import { CARD_H, CARD_W, previewable, previewBody, previewKey, previewStep, readPreview, scaleBox } from "../src/lib/shortpreviewcore";
import { emptyInfo } from "../src/lib/domain";
import { TONES } from "../src/lib/stylecore";
import type { Info } from "../src/lib/types";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");

// ---------- 레시피 정보 질문 카드: 답은 지금까지와 같은 Info 칸·같은 모양으로 ----------
test("질문 카드: 질문 다섯 개, 고르기 먼저 적기 나중", () => {
  assert.deepEqual(QUESTIONS.map((q) => q.key), ["serv", "level", "ingr", "note", "tip"]);
  assert.deepEqual(QUESTIONS.map((q) => q.max), [2, 20, 300, 60, 120], "글자 수 상한은 옛 입력칸(maxLength)과 같다");
});

test("질문 카드의 답은 옛 입력칸이 쓰던 Info 형식 그대로 들어간다(새 칸 없음)", () => {
  let info: Info = emptyInfo();
  info = answer(info, "serv", "2");
  info = answer(info, "level", "보통");
  info = answer(info, "ingr", ingrText(["감자", "당근", "소고기 300g"]));
  info = answer(info, "note", "  집에서 만든 카레 ");
  info = answer(info, "tip", "x".repeat(200));
  assert.deepEqual(Object.keys(info).sort(), ["ingr", "level", "levelConfirmed", "note", "serv", "servConfirmed", "tip"].sort());
  assert.equal(info.serv, "2"); assert.equal(info.servConfirmed, true);
  assert.equal(info.level, "보통"); assert.equal(info.levelConfirmed, true);
  assert.equal(info.ingr, "감자, 당근, 소고기 300g", "쉼표로 이어 쓴 한 줄: 공유 글(domain.ts)이 쉼표로 나눠 읽는 모양");
  assert.equal(info.note, "집에서 만든 카레");
  assert.equal(info.tip.length, 120);
  assert.deepEqual(ingrItems(info.ingr), ["감자", "당근", "소고기 300g"]);
});

test("옛 자동 기본값(확인 안 된 2인분·쉬움)은 답한 것으로 치지 않는다", () => {
  const old: Info = { ...emptyInfo(), serv: "2", level: "쉬움" };
  assert.equal(answered(old, "serv"), "");
  assert.equal(answered(old, "level"), "");
  assert.equal(anyAnswered(old), false);
  const chosen = answer(answer(old, "serv", "2"), "level", "쉬움");
  assert.equal(answered(chosen, "serv"), "2인분");
  assert.equal(answered(chosen, "level"), "쉬움");
  assert.equal(anyAnswered({ ...emptyInfo(), tip: "센 불에서" }), true);
});

test("재료 후보: 단계 이름에서 나온 순서대로, 대파 안의 '파'는 따로 세지 않는다", () => {
  const steps = ["냄비에 물 붓기", "소스팩 넣고 붓기", "감자 넣고 소스에 넣기", "당근 넣고 스튜에 넣기", "스튜 끓이기", "다진 양파와 대파 넣기", "양파 넣고 스튜에 넣기", "닭고기 넣고 스튜에 넣기"];
  assert.deepEqual(ingredientHints(steps), ["감자", "당근", "양파", "대파", "닭고기"]);
  assert.deepEqual(ingredientHints(["파스타 삶기"]), ["파스타"], "파스타의 '파'도 따로 세지 않는다");
  assert.deepEqual(ingredientHints(["볶기"], "김치볶음밥"), ["김치", "밥"], "요리 이름에서도 찾는다");
  assert.equal(ingredientHints(Array.from({ length: 20 }, (_, i) => ["감자", "당근", "양파", "마늘", "두부", "버섯", "새우", "치즈", "우유", "버터"][i % 10] + " 넣기")).length, 8);
});

test("한 줄 소개 예시는 60자 이하, 기본 이름 '오늘의 요리'는 쓰지 않는다", () => {
  for (const n of noteHints("오늘의 요리", ["감자 넣기", "당근 넣기"])) { assert.ok(n.length <= 60); assert.ok(!n.includes("오늘의 요리"), n); }
  assert.ok(noteHints("카레", ["감자 넣기"]).includes("집에서 만든 카레"));
  assert.deepEqual(noteHints("", []), []);
});

test("레시피 카드: 질문 카드·공개 설정 한 줄·단계 5개·⋯ 메뉴의 지우기·맨 아래 공유 버튼 하나", () => {
  const card = src("app", "card.tsx");
  assert.match(card, /<RecipeQuestions info=\{info\} onChange=\{setInfo\}/, "답은 카드의 info 로(자동 저장은 그대로)");
  assert.ok(!card.includes("<TextInput"), "입력칸 다섯 개가 없다");
  assert.match(card, /const STEPS_SHOWN = 5;/);
  assert.match(card, /rec\.steps\.slice\(0, STEPS_SHOWN\)/);
  assert.match(card, /<SettingRow label="공개 설정"/);
  assert.match(card, /accessibilityRole="menuitem" accessibilityLabel="이 기록 지우기"/, "지우기는 ⋯ 메뉴 안");
  assert.equal((card.match(/title="공유 글 만들기"/g) ?? []).length, 1, "공유 버튼은 하나");
  assert.ok(!card.includes("CHANNELS"), "형식별 타일 줄은 없다(블로그·숏폼은 다음 화면 탭)");
  // 공유 버튼은 더 채우기 아래, 맨 아래
  assert.ok(card.indexOf('<Section title="더 채우기 · 모두 선택">') < card.indexOf("{shareBlock}"), "더 채우기 → 공유 순서");
  // 레시피 정보를 info 밖 다른 곳에 저장하지 않는다(서버로 보내는 info 형식 그대로)
  assert.ok(!src("components", "RecipeQuestions.tsx").includes("AsyncStorage"));
});

// ---------- 촬영 준비의 휴대폰 고정: 센서 값으로만 ----------
test("휴대폰 고정: 2초치(10개)가 모이기 전에는 '멈춰 있어요'라고 하지 않는다", () => {
  const rest: Accel = { x: 0.01, y: -0.02, z: 0.99 };
  let xs: Accel[] = [];
  for (let i = 0; i < STEADY_WINDOW - 1; i++) { xs = pushSample(xs, rest); assert.equal(steadiness(xs), "measuring"); }
  xs = pushSample(xs, { x: 0.012, y: -0.021, z: 0.995 });
  assert.equal(steadiness(xs), "still");
  xs = pushSample(xs, { x: 0.05, y: 0.01, z: 0.97 });   // 손에 든 정도의 흔들림
  assert.equal(steadiness(xs), "moving");
  assert.equal(xs.length, STEADY_WINDOW, "최근 2초치만 남긴다");
  for (let i = 0; i < STEADY_WINDOW; i++) xs = pushSample(xs, rest);
  assert.equal(steadiness(xs), "still", "다시 2초 멈추면 멈춤");
  assert.match(STEADY_TEXT.moving, /거치대/);
  assert.ok(!STEADY_TEXT.measuring.includes("멈춰"));
});

// ---------- 숏폼 카드의 내 영상 장면 ----------
const alive = (u: string | undefined) => !!u && !u.includes("gone");
const steps = (n: number, photo = (i: number) => `file:///s${i}.jpg`) => Array.from({ length: n }, (_, i) => ({ label: `단계 ${i + 1}`, start: i * 30, end: i * 30 + 30, thumb: photo(i) }));

test("내 영상 장면: 사진이 있는 단계를 여덟 스타일에 고루 나눠, 옆 카드끼리 다른 장면을 보인다", () => {
  const ten = steps(10);
  const picked = TONES.map(([t]) => previewStep(ten, t, alive));
  assert.deepEqual(picked, [0, 1, 3, 4, 5, 6, 8, 9]);
  for (let i = 1; i < picked.length; i++) assert.notEqual(picked[i], picked[i - 1]);
  // 사진이 지워진 단계는 고르지 않는다
  const some = steps(4, (i) => (i === 2 ? "file:///s2.jpg" : "file:///gone.jpg"));
  for (const [t] of TONES) assert.equal(previewStep(some, t, alive), 2);
  assert.equal(previewStep(steps(3, () => "file:///gone.jpg"), "retro", alive), -1);
});

test("내 영상 장면: 이름이 있고 1~10단계, 사진이 하나라도 있는 기록만", () => {
  assert.equal(previewable({ dish: "카레", steps: steps(10) }, alive), true);
  assert.equal(previewable({ dish: "카레", steps: steps(11) }, alive), false, "서버는 10단계까지 그린다");
  assert.equal(previewable({ dish: " ", steps: steps(3) }, alive), false);
  assert.equal(previewable({ dish: "카레", steps: steps(3, () => "file:///gone.jpg") }, alive), false);
});

test("내 영상 장면: 보내는 값은 웹 숏폼과 같은 /publish/short/cards 요청이고, 받은 카드에서 그 단계 한 장만 쓴다", () => {
  const rec = { dish: "카레", duration: 677, steps: steps(3).map((x, i) => ({ ...x, label: i === 2 ? "뚜껑 덮기 (뒤)" : x.label })), mark: true, info: { ...emptyInfo(), note: "주말 카레" }, date: "2026-11-22" };
  const body = previewBody(rec, "neon");
  assert.deepEqual(body.labels, ["단계 1", "단계 2", "뚜껑 덮기"]);
  assert.equal(body.style, "neon"); assert.equal(body.minutes, 11); assert.equal(body.hook, "주말 카레"); assert.deepEqual(body.at, [0, 30, 60]);
  assert.match(src("lib", "shortpreview.ts"), /call\("\/publish\/short\/cards"/);
  assert.match(src("lib", "short.web.ts"), /call\("\/publish\/short\/cards"/, "웹 숏폼과 같은 서버 길");
  const ok = { caption_facts_version: 1, cards: ["data:image/png;base64,T", "data:image/png;base64,A", "data:image/png;base64,B", "data:image/png;base64,C", "data:image/png;base64,E"], box: null };
  assert.deepEqual(readPreview(ok, 1, 3), { card: "data:image/png;base64,B", box: null }, "카드는 첫 장면·단계들·마무리 순서");
  assert.equal(readPreview({ ...ok, cards: ok.cards.slice(1) }, 1, 3), null, "장수가 안 맞으면 쓰지 않는다");
  assert.equal(readPreview({ ...ok, caption_facts_version: 2 }, 1, 3), null);
  const pol = readPreview({ ...ok, box: { x: 60, y: 260, w: 600, h: 600 } }, 0, 3);
  assert.deepEqual(pol?.box, { x: 60, y: 260, w: 600, h: 600 });
  assert.deepEqual(scaleBox(pol!.box, CARD_W / 2, CARD_H / 2), { x: 30, y: 130, w: 300, h: 300 });
  assert.deepEqual(scaleBox(null, 200, 356), { x: 0, y: 0, w: 200, h: 356 });
  assert.notEqual(previewKey({ id: "r", ...rec }, "neon"), previewKey({ id: "r", ...rec, dish: "치킨 카레" }, "neon"), "이름이 바뀌면 다시 받는다");
});

test("숏폼 카드: 받은 장면이 있으면 그 위에 서버 카드, 없으면 샘플 그림. '내 영상 장면' 표시는 달지 않는다", () => {
  const sp = src("components", "StylePicker.tsx");
  assert.match(sp, /mine\[k\]\?\.kind === "ready" \? <Scene p=\{\(mine\[k\] as \{ p: ShortPreview \}\)\.p\} w=\{card\} h=\{height\} \/> : <Image source=\{THUMB\[k\]\}/);
  assert.ok(!sp.includes("내 영상 장면</Text>"), "미리보기 설명용 배지는 앱에 없다");
});

// ---------- (a) 이름표와 위치 막대 한 줄 ----------
test("(a) 양옆 이름과 위치 막대가 한 줄(‹ 앞 · 막대 · 다음 ›)이고, 카드 밑 따로 뜬 이름표 띠는 없다", () => {
  const sw = src("components", "SwipeCards.tsx");
  assert.ok(!sw.includes("st.lane") && !sw.includes("LANE"), "따로 뜬 띠가 없다");
  const nav = sw.slice(sw.indexOf("<View style={st.navLine}>"), sw.indexOf("<View style={st.nameRow}>"));
  assert.ok(nav.includes("‹ {items[at - 1].label}") && nav.includes("{items[at + 1].label} ›") && nav.includes("<View style={st.bar}"), "한 줄 안에 앞 이름·막대·다음 이름");
  assert.ok(nav.indexOf("‹ {items[at - 1].label}") < nav.indexOf("<View style={st.bar}") && nav.indexOf("<View style={st.bar}") < nav.indexOf("{items[at + 1].label} ›"));
});

// ---------- 0.4.18 (0.4.17 폰 QA 에서 나온 네 가지) ----------
test("0.4.18 재료 후보: 더 긴 이름에 들어 있는 이름(닭고기의 고기, 대파의 파)은 다른 단계에서 나와도 뺀다", () => {
  const steps = ["감자 넣기", "닭고기 넣고 스튜에 넣기", "소스에 고기 끓이기", "파 썰기", "대파 넣기"];
  assert.deepEqual(ingredientHints(steps), ["감자", "닭고기", "대파"]);
  assert.deepEqual(ingredientHints(["고기 굽기"]), ["고기"], "혼자 나오면 그대로");
});

test("0.4.18 숏폼 카드: 못 쓰는 응답은 이유를 로그에 남기고, 카드는 불러오는 중·못 불러옴·견본을 말한다", async () => {
  const { readPreviewWhy, PREVIEW_TIMEOUT_MS } = await import("../src/lib/shortpreviewcore");
  assert.deepEqual(readPreviewWhy({ caption_facts_version: 1, cards: ["a", "b"] }, 0, 3), { why: "cards=2 expected=5" });
  assert.deepEqual(readPreviewWhy(null, 0, 3), { why: "not json" });
  assert.deepEqual(readPreviewWhy({ caption_facts_version: 2, cards: [] }, 0, 3), { why: "caption_facts_version=2" });
  assert.ok(PREVIEW_TIMEOUT_MS >= 30_000);
  const sp = src("lib", "shortpreview.ts");
  assert.match(sp, /\[short-preview\]/, "logcat 꼬리표");
  assert.match(sp, /status=\$\{res\.status\} ms=\$\{ms\} bytes=\$\{text\.length\}/, "상태 코드·시간·크기");
  assert.ok(!/accessToken|Authorization|thumb\}/.test(sp), "토큰·사진 경로는 로그에 없다");
  assert.match(sp, /fetchPreview\(rec, next\)\.then\(keep, \(\) => keep\("failed"\)\)/,"실패는 실패로 남는다(조용히 견본으로 떨어지지 않음)");
  const picker = src("components", "StylePicker.tsx");
  for (const t of ["내 장면 불러오는 중…", "내 장면을 못 불러왔어요 · 견본 그림", "견본 그림"]) assert.ok(picker.includes(t), t);
});

test("0.4.18 긴 스타일 이름은 줄이지 않는다, 커버 화면 촬영 준비는 카메라가 남는 높이만 쓴다", () => {
  const sw = src("components", "SwipeCards.tsx");
  const nav = sw.slice(sw.indexOf("<View style={st.navLine}>"), sw.indexOf("<View style={st.nameRow}>"));
  assert.ok(!nav.includes("numberOfLines"), "이름이 말줄임으로 잘리지 않는다");
  const cap = src("app", "capture.tsx");
  assert.match(cap, /camFlex: \{ flexGrow: 1, flexShrink: 1, minHeight: 180, maxHeight: 440 \}/);
  assert.match(cap, /contentContainerStyle=\{\{ flexGrow: 1, gap: 12/);
});

// 0.4.18 (b) 원인: React Compiler 는 모듈 Map 의 변화를 모른다. 받은 결과는 상태(got)에서 읽어야 화면이 바뀐다(0.4.17 폰: 요청은 200, 화면은 '불러오는 중' 그대로)
test("0.4.18 숏폼 카드: 화면에 그리는 값은 React 상태(got)에서 읽고, 모듈 Map 은 다시 받지 않는 데만 쓴다", () => {
  const sp = src("lib", "shortpreview.ts");
  const draw = sp.slice(sp.indexOf("const out: Partial<Record<Tone, PreviewState>> = {};"));
  assert.match(draw, /const v = got\[previewKey\(rec, t\)\];/, "그리는 값은 상태에서");
  assert.ok(!draw.includes("cache.get("), "그리는 부분이 모듈 Map 을 직접 읽지 않는다");
  assert.match(sp, /setGot\(\(g\) => \(\{ \.\.\.g, \[key\]: v \}\)\)/, "받은 결과를 상태에 넣는다");
  // the app really compiles with the React Compiler on (the cause of the bug)
  assert.match(readFileSync(join(__dirname, "..", "app.json"), "utf8"), /"reactCompiler": true/);
});

// S15P31E109-892: 둘러보기의 분류 칩. 요리 이름으로 영상을 국·찌개 / 볶음 / 밥·면 / 반찬 / 기타 중 한 곳에 넣는다(lib/dishkind.ts).
// 표는 위에서부터 읽어 처음 맞는 것이 이기므로, 순서가 규칙이다: 아래 "함정" 시험이 그 순서가 깨지면 알려 준다.
import assert from "node:assert/strict";
import { test } from "node:test";
import { DISH_KINDS, dishKind, KIND_ALL, KIND_CHIPS, matchKind, type DishKind } from "../src/lib/dishkind";

test("칩은 전체, 국·찌개, 볶음, 밥·면, 반찬, 기타 순이다", () => {
  assert.deepEqual([...KIND_CHIPS], ["전체", "국·찌개", "볶음", "밥·면", "반찬", "기타"]);
  assert.deepEqual([...DISH_KINDS], ["국·찌개", "볶음", "밥·면", "반찬", "기타"]);
  assert.equal(KIND_ALL, "전체");
});

const CASES: [DishKind, string[]][] = [
  ["국·찌개", ["김치찌개", "된장찌개", "부대 찌개", "미역국", "소고기 미역국", "떡국", "삼계탕", "갈비탕", "닭볶음탕", "순대국밥", "해물 전골", "육개장", "양송이 수프", "콘스프", "미역국(2인분)"]],
  ["볶음", ["청경채 볶음", "닭고기 볶음", "계란 채소 치즈볶음", "김치볶음", "제육볶음", "오징어 볶음", "떡볶이", "라볶이"]],
  ["밥·면", ["볶음밥", "김치볶음밥", "계란볶음밥", "비빔밥", "덮밥", "김밥", "주먹밥", "카레라이스", "오므라이스", "리조또", "필라프", "파스타", "스파게티", "김치 우동", "볶음우동",
    "칼국수", "잔치국수", "냉면", "라면", "짜장면", "짬뽕", "라멘", "전복죽", "호박죽"]],
  ["반찬", ["시금치 무침", "오이무침", "감자 조림", "장조림", "콩나물 나물", "고사리나물", "김치전", "해물파전", "부추전", "계란말이", "계란찜", "달걀 장조림", "장아찌", "겉절이", "부침개"]],
  ["기타", ["불고기", "탕수육", "샌드위치", "오늘의 요리", "bulgogi switch"]],
];

test("요리 이름이 들어가는 분류: 키워드 표", () => {
  for (const [kind, names] of CASES) for (const name of names) assert.equal(dishKind(name), kind, name);
});

test("함정: 먼저 맞는 것이 이긴다 — 볶음밥은 밥·면, 칼국수는 면, 국밥은 국, 계란이 들어가도 볶음은 볶음", () => {
  // 볶음밥·볶음우동은 볶음이 아니라 밥·면이다(밥·면이 볶음보다 앞)
  assert.equal(dishKind("볶음밥"), "밥·면");
  assert.equal(dishKind("볶음우동"), "밥·면");
  // 국수·칼국수에도 "국"이 들어 있지만 국물 요리가 아니다: 국·탕은 낱말 끝에서만 센다
  assert.equal(dishKind("칼국수"), "밥·면");
  assert.equal(dishKind("중국식 볶음밥"), "밥·면");
  assert.equal(dishKind("한국식 계란찜"), "반찬");
  assert.equal(dishKind("탕수육"), "기타");
  assert.equal(dishKind("탕후루"), "기타");
  assert.equal(dishKind("스프링롤"), "기타");
  // 국밥은 밥이 들어 있어도 국이다. 닭볶음탕은 볶음이 들어 있어도 탕이다
  assert.equal(dishKind("국밥"), "국·찌개");
  assert.equal(dishKind("닭볶음탕"), "국·찌개");
  // 계란이 들어가도 볶음은 볶음, 밥은 밥이다(반찬이 가장 뒤)
  assert.equal(dishKind("계란 채소 치즈볶음"), "볶음");
  assert.equal(dishKind("계란볶음밥"), "밥·면");
  assert.equal(dishKind("계란국"), "국·찌개");
  // 전은 낱말 끝에서만: 김치전은 반찬, 전복·전주는 아니다
  assert.equal(dishKind("김치전"), "반찬");
  assert.equal(dishKind("전복 버터구이"), "기타");
  assert.equal(dishKind("전주 비빔밥"), "밥·면");
  // 죽도 낱말 끝에서만: 죽순 볶음은 죽이 아니라 볶음
  assert.equal(dishKind("죽순 볶음"), "볶음");
  assert.equal(dishKind("호박죽"), "밥·면");
  assert.equal(dishKind("국물 떡볶이"), "볶음");
});

test("이름이 비었거나 낯선 글자면 기타이고, 풀어 쓴 자모(NFD)와 앞뒤 공백도 같은 이름으로 본다", () => {
  for (const none of ["", "   ", null, undefined]) assert.equal(dishKind(none), "기타", String(none));
  assert.equal(dishKind("Fried Rice"), "기타");
  assert.equal(dishKind("김치찌개".normalize("NFD")), "국·찌개");
  assert.equal(dishKind("볶음밥".normalize("NFD")), "밥·면");
  assert.equal(dishKind("  미역국  "), "국·찌개");
});

test("모든 이름은 정확히 한 분류에 들어가고, 칩을 고르면 그 분류만 남는다(전체는 모두)", () => {
  const all = CASES.flatMap(([, names]) => names);
  for (const name of all) {
    const hits = DISH_KINDS.filter((k) => matchKind(k, name));
    assert.deepEqual(hits, [dishKind(name)], name);
    assert.equal(matchKind(KIND_ALL, name), true, name);
  }
  // 전체는 이름이 비어도 남는다
  assert.equal(matchKind(KIND_ALL, ""), true);
  assert.equal(matchKind(KIND_ALL, null), true);
  // 볶음밥은 볶음 칩에 없고 밥·면 칩에 있다
  assert.equal(matchKind("볶음", "볶음밥"), false);
  assert.equal(matchKind("밥·면", "볶음밥"), true);
  // 옛 칩(밥·면·고기·채소·달걀)이나 모르는 칩은 아무것도 남기지 않는다
  assert.equal(matchKind("고기", "불고기"), false);
  assert.equal(matchKind("", "불고기"), false);
});

// 팀 영상의 요리 이름. S15P31E109-912에서 팀 영상 9편은 앱(lib/feed.ts, lib/feed.web.ts)에서 빠져 서버 둘러보기 피드로 옮겨 갔으므로,
// 그때 앱에 있던 이름을 여기에 적어 둔다(서버가 같은 이름으로 내보낸다)
const TEAM_DISHES = ["청경채 볶음", "불고기", "파스타", "볶음밥", "닭고기 볶음", "리조또", "필라프", "김치 우동", "계란 채소 치즈볶음"];

test("팀 영상 이름은 모두 한 분류에 들어가고, 아는 이름은 기대한 칩에 있다", () => {
  const names = [...new Set(TEAM_DISHES)];
  assert.ok(names.length >= 4, `the feed names were not read: ${names.length}`);
  const expected: Record<string, DishKind> = {
    "청경채 볶음": "볶음", "닭고기 볶음": "볶음", "계란 채소 치즈볶음": "볶음",
    "볶음밥": "밥·면", "김치 우동": "밥·면", "파스타": "밥·면", "리조또": "밥·면", "필라프": "밥·면",
    "불고기": "기타",
  };
  for (const name of names) {
    assert.ok((DISH_KINDS as readonly string[]).includes(dishKind(name)), name);
    if (expected[name]) assert.equal(dishKind(name), expected[name], name);
  }
  // 실제로 읽은 이름 가운데 표에 있는 것이 있어야 이 시험이 뜻이 있다
  assert.ok(names.some((n) => expected[n]), "none of the expected names is in the feed");
});

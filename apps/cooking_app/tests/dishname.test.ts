// S15P31E109-895 (11/16 phone test): the dish name check that runs when 단계 나누기 is pressed. A name such as "누ㅠㄹ류자율 수4—유루애퍼우듀먀초우ㅠ얕"
// went onto the record and the card as typed. The check only asks (이름 고치기 / 이대로 쓰기); it never blocks, and it runs on the phone.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { DISH_NAME_MAX, dishNameIssue, dishNameWhy, SYMBOLS_ALLOWED, type DishNameIssue } from "../src/lib/dishname";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");
const line = (text: string, needle: string) => {
  const hit = text.split("\n").find((l) => l.includes(needle));
  assert.ok(hit, `not found: ${needle}`);
  return hit;
};

test("an empty name is fine: the record is called 오늘의 요리 then", () => {
  for (const name of ["", "   ", "\n", null, undefined]) assert.equal(dishNameIssue(name), null, JSON.stringify(name));
});

test("names of dishes pass: with spaces, in Latin letters, with a little punctuation", () => {
  const names = ["김치찌개", "엄마표 된장찌개", "계란말이", "Kimchi fried rice", "KIMCHI STEW", "pasta", "김치 찌개", "닭갈비·막국수", "소고기-무국",
    "제육볶음(매운맛)", "제육볶음 & 쌈", "George's 파스타", "오늘의 요리", "잡채", "수제비", "햄버거"];
  for (const name of names) assert.equal(dishNameIssue(name), null, name);
});

test("the name from the phone test is lone jamo, whatever else is in it", () => {
  assert.equal(dishNameIssue("누ㅠㄹ류자율 수4—유루애퍼우듀먀초우ㅠ얕"), "jamo");
  assert.equal(dishNameIssue("ㅋㅋㅋ"), "jamo");
  assert.equal(dishNameIssue("ㅋㅋ김치찌개"), "jamo");   // a food word does not save it
  assert.equal(dishNameIssue("김치찌개ㅠ"), "jamo");
  assert.equal(dishNameIssue("ㅠ".repeat(DISH_NAME_MAX + 1)), "jamo");   // jamo is looked for first
  assert.equal(dishNameIssue("ᄒ"), "jamo");   // a conjoining jamo that cannot be put together with another
  // 글자 written in pieces by another system are put together first, so they are whole 글자
  assert.equal(dishNameIssue("김치찌개".normalize("NFD")), null);
});

test("digits and symbols: a little is fine (2인분, 10분), more than that is not", () => {
  assert.equal(SYMBOLS_ALLOWED, 2);
  for (const name of ["2인분 김치찌개", "김치찌개 2인분", "10분 라면", "김치찌개!", "김치찌개🍲", "김치찌개 2!"]) assert.equal(dishNameIssue(name), null, name);
  for (const name of ["1234", "!!!!", "....", "12", "!", "김치찌개!!!", "김치찌개 2!!", "김치찌개 100g 1+1", "asdf1234"]) assert.equal(dishNameIssue(name), "symbols", name);
  // the phone-test name without its jamo has two of them (4 and —): tolerated as symbols, still asked about for having no food word
  assert.equal(dishNameIssue("누류자율 수4—유루애퍼우듀먀초우얕"), "no_food_word");
});

test("too long: more than 30 letters, counted as letters and checked before the food word", () => {
  const thirty = "김치찌개".repeat(7) + "김치";
  assert.equal([...thirty].length, DISH_NAME_MAX);
  assert.equal(dishNameIssue(thirty), null);
  assert.equal(dishNameIssue(thirty + "김"), "too_long");
  assert.equal(dishNameIssue("가".repeat(DISH_NAME_MAX + 1)), "too_long");   // not no_food_word
  assert.equal(dishNameIssue("가".repeat(DISH_NAME_MAX)), "no_food_word");
});

test("no food word: letters that are not a dish", () => {
  for (const name of ["엄마표 그거", "asdf", "테스트", "그거"]) assert.equal(dishNameIssue(name), "no_food_word", name);
});

test("every reason has its own plain sentence", () => {
  const issues: DishNameIssue[] = ["jamo", "symbols", "too_long", "no_food_word"];
  const texts = issues.map(dishNameWhy);
  assert.equal(new Set(texts).size, issues.length);
  for (const t of texts) assert.ok(t.length > 6 && !t.includes("undefined"), t);
  assert.match(dishNameWhy("too_long"), new RegExp(String(DISH_NAME_MAX)));
});

test("analyze.tsx asks once before it splits and never blocks: 이대로 쓰기 goes on, 이름 고치기 puts the cursor back in the box", () => {
  const analyze = src("app", "analyze.tsx");
  assert.match(analyze, /import \{ dishNameIssue, dishNameWhy \} from "\.\.\/lib\/dishname";/);
  assert.match(analyze, /askName\(\{ title: "요리 이름으로 보이지 않아요", body: `\$\{dishNameWhy\(issue\)\}\\n이대로 쓸까요\?`, confirm: "이대로 쓰기", cancel: "이름 고치기"/);
  // closing the sheet counts as 이름 고치기: only 이대로 쓰기 goes on
  assert.match(analyze, /if \(!keep\) \{ setTimeout\(\(\) => nameBox\.current\?\.focus\(\), \d+\); return; \}/);
  assert.match(analyze, /\n    void run\(manual\);\n  \}\n/);
  // a sample has its own name and is not asked about
  assert.match(analyze, /const issue = sampleCard \? null : dishNameIssue\(dish\);/);
  assert.match(analyze, /\{nameSheet\}/);
  assert.match(analyze, /<TextInput ref=\{nameBox\} value=\{dish\}/);
  // every button of the name form goes through it
  for (const needle of ['title="단계 나누기"', '"샘플 단계 보기"']) assert.match(line(analyze, needle), /onPress=\{\(\) => begin\(/, needle);
  // and the failure screens, which come after the name was accepted, do not ask again
  for (const needle of ['"처음부터 다시 올리기" : "다시 시도"']) assert.match(line(analyze, needle), /onPress=\{\(\) => run\(/, needle);
  // S15P31E109-869 (사용자 결정 11-17): no split from scratch by hand anywhere on this screen (the person corrects an AI split instead)
  for (const gone of ["로그인 없이 직접 나누기", "내가 직접 단계 나누기", "직접 나눌게요", "run(true)", "begin(true)"]) assert.ok(!analyze.includes(gone), gone);
});

test("S15P31E109-938: no example chips under the name, and the name never goes to the reading", () => {
  const analyze = src("app", "analyze.tsx"), send = src("app", "send.tsx"), serve = src("lib", "readserve.ts");
  for (const text of [analyze, send]) {
    assert.ok(!/QUICK/.test(text), "no quick-pick list");
    assert.ok(!text.includes("<Chip"), "no chips on the name screen");
  }
  assert.ok(!/form\.append\("dish"/.test(serve), "the reading request carries no dish");
  assert.match(serve, /export async function readSteps\(uri: string, duration: number, recordId: string,/);
  assert.match(analyze, /await readSteps\(uri, duration, id, /);
});

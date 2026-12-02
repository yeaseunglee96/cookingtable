// Dish name check (S15P31E109-895, 11/16 phone test): a name like "누ㅠㄹ류자율 수4—유루애퍼우듀먀초우ㅠ얕" went onto the record and the card as typed.
// When 단계 나누기 is pressed the app looks at the name on the phone only (no server, no model) and, if it does not look like a dish, asks once:
// 이름 고치기 / 이대로 쓰기. The answer never blocks anything: 이대로 쓰기 goes on with the name as it is. No React Native here, so it is unit tested
// (tests/dishname.test.ts).

export type DishNameIssue = "jamo" | "symbols" | "too_long" | "no_food_word";

/** the same limit as the name box (analyze.tsx maxLength) */
export const DISH_NAME_MAX = 30;
/** digits and symbols that may be mixed into a name without a word ("2인분 김치찌개", "10분 라면"); more than this is `symbols` */
export const SYMBOLS_ALLOWED = 2;

// S15P31E109-938 (vc5 QA, 11-17): the quick-pick chips under the name box (김치찌개·볶음밥 …) are gone. The name is the person's own
// label for the record and is never sent to the reading (readserve.ts), so nothing nudges them toward a name from a list.

// A name that contains any of these counts as a dish name. Spaces are ignored and Latin letters are lower-cased before looking.
// A short list on purpose: a real dish that is not here (it happens) only gets the one question, and 이대로 쓰기 goes on.
const FOOD_WORDS = [
  // the team's list
  "찌개", "국", "탕", "전골", "볶음", "구이", "조림", "무침", "나물", "전", "밥", "덮밥", "죽", "면", "국수", "우동", "라면", "파스타", "리조또",
  "샐러드", "스테이크", "카레", "김치", "계란", "달걀", "떡", "만두", "튀김", "찜", "수프", "샌드위치", "토스트", "볶음밥", "비빔", "불고기",
  "제육", "닭", "고기", "생선", "두부", "오믈렛", "스크램블", "피자", "치킨", "케이크", "쿠키", "빵", "커피", "차", "주스",
  // generic words for a meal, and common dishes the list above does not reach
  "요리", "반찬", "도시락", "간식", "안주", "브런치", "잡채", "족발", "짬뽕", "짜장", "수제비", "순대", "곱창", "갈비", "삼겹", "보쌈", "수육",
  "오므라이스", "햄버거", "샤브", "초밥", "스시", "와플", "어묵", "오뎅", "장아찌", "겉절이", "쌈", "새우", "오징어", "감자", "고구마", "호박",
  "버섯", "파이", "푸딩", "도넛", "라떼", "스무디", "그라탕", "리조토", "스튜", "타코", "부리또",
  // names typed in Latin letters
  "pasta", "ramen", "curry", "steak", "salad", "pizza", "toast", "cake", "coffee", "soup", "rice", "noodle", "burger", "sandwich", "kimchi", "egg",
  "chicken", "fish", "beef", "pork", "tofu", "cookie", "bread", "tea", "juice", "omelet", "stew", "fried", "cheese",
] as const;

// Letters that are not a whole 글자: the compatibility jamo (ㅠ, ㄹ, U+3131–U+318E), and the conjoining jamo blocks that are left over when a
// name from another system arrives as separate pieces and cannot be put together again.
const JAMO = /[ᄀ-ᇿㄱ-ㆎꥠ-꥿ힰ-퟿]/;
const LETTER = /[가-힣A-Za-z]/;
// what a name may be made of without counting as a symbol: 한글 글자, Latin letters, spaces and · - ( ) & '
const PLAIN = /[가-힣A-Za-z\s·\-()&']/;

const whole = (s: string) => { try { return s.normalize("NFC"); } catch { return s; } };

/**
 * Why a name does not look like a dish name, or null when it does. The first reason found is the answer, in this order: lone jamo, digits and
 * symbols mixed in, too long, no food word. An empty name is fine (the record is called "오늘의 요리" then).
 */
export function dishNameIssue(raw: string | null | undefined): DishNameIssue | null {
  const name = whole(raw ?? "").trim();
  if (!name) return null;
  if (JAMO.test(name)) return "jamo";
  const chars = [...name];
  const odd = chars.filter((c) => !PLAIN.test(c)).length;
  // a little is fine; more than that, or nothing but digits and symbols, is not a name
  if (odd > SYMBOLS_ALLOWED || (odd > 0 && !chars.some((c) => LETTER.test(c)))) return "symbols";
  if (chars.length > DISH_NAME_MAX) return "too_long";
  const plain = name.toLowerCase().replace(/\s+/g, "");
  return FOOD_WORDS.some((w) => plain.includes(w)) ? null : "no_food_word";
}

/** the reason in plain words, for the question that is asked before the split starts */
export function dishNameWhy(issue: DishNameIssue): string {
  switch (issue) {
    case "jamo": return "ㅠ, ㄹ 같은 낱자가 섞여 있어요.";
    case "symbols": return "숫자나 기호가 많이 섞여 있어요.";
    case "too_long": return `이름이 ${DISH_NAME_MAX}자보다 길어요.`;
    case "no_food_word": return "음식 이름처럼 보이지 않아요. 예: 김치찌개, 볶음밥";
  }
}

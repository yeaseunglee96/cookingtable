// 둘러보기 분류 칩 (S15P31E109-892): 요리 이름으로 영상을 국·찌개 / 볶음 / 밥·면 / 반찬 / 기타 중 한 곳에 넣는다.
// 순수 함수라 React 없이 단위 시험을 한다(tests/dishkind.test.ts). 화면은 app/(tabs)/explore.tsx.
//
// 표는 위에서부터 읽고 처음 맞는 것이 이긴다. 그래서 순서가 곧 규칙이다.
//  - 국밥은 밥이 들어 있어도 국이다. 국·탕은 낱말 끝에서만 센다(국 뒤에 한글이 이어지지 않을 때): 칼국수·중국식·탕수육은 국물 요리가 아니다.
//  - 볶음밥은 볶음이 아니라 밥이고 볶음우동은 면이다 → 밥·면이 볶음보다 앞이다.
//  - 계란 채소 치즈볶음은 볶음이다 → 반찬(계란)이 볶음보다 뒤다. 전도 낱말 끝에서만 센다: 김치전은 반찬이지만 전복죽·전주 비빔밥은 아니다.
// 어디에도 맞지 않으면 기타다(예: 불고기, 탕수육, 오늘의 요리).

export const KIND_ALL = "전체";
export const DISH_KINDS = ["국·찌개", "볶음", "밥·면", "반찬", "기타"] as const;
export type DishKind = (typeof DISH_KINDS)[number];

/** 칩이 보이는 순서: 전체, 그리고 다섯 분류 */
export const KIND_CHIPS = [KIND_ALL, ...DISH_KINDS] as const;
export type KindChip = (typeof KIND_CHIPS)[number];

// 뒤에 한글이 이어지지 않는 곳(낱말 끝, 공백·괄호·숫자 앞)
const END = "(?![가-힣])";
const RULES: readonly (readonly [DishKind, RegExp])[] = [
  ["국·찌개", new RegExp(`찌개|전골|국밥|개장|(?:수프|스프|국|탕)${END}`)],
  ["밥·면", new RegExp(`밥|면|국수|우동|파스타|스파게티|라멘|리조또|필라프|라이스|짜장|짬뽕|죽${END}`)],
  ["볶음", /볶음|볶이/],
  ["반찬", new RegExp(`무침|조림|나물|장아찌|겉절이|부침|계란|달걀|전${END}`)],
];

/** 요리 이름이 들어가는 분류. 이름이 비었거나 어디에도 맞지 않으면 기타 */
export function dishKind(dish: string | null | undefined): DishKind {
  const name = (dish ?? "").normalize("NFC");
  for (const [kind, rule] of RULES) if (rule.test(name)) return kind;
  return "기타";
}

/** 고른 칩에 이 요리가 들어가는가. 전체는 모두, 나머지는 분류가 같은 것만 */
export const matchKind = (chip: string, dish: string | null | undefined): boolean => chip === KIND_ALL || dishKind(dish) === chip;

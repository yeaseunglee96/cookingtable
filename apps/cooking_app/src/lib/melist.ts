// 내 요리의 "모든 기록" (S15P31E109-904): 둘러보기(lib/explorelist.ts)와 같이 20개씩 그리고, 끝에 가까워지면 다음 20개를 더 그린다.
// 기록은 휴대폰 안에 다 있으므로 "더 불러오기"는 이미 가진 목록의 다음 20개를 더 그리는 것이다(20개·다음 개수 규칙은 explorelist.ts 그대로).
// 휴대폰 너비에서는 화면 전체가 FlatList라 onEndReached가 끝을 알려 준다. 600 이상 넓은 화면은 두 칸(왼쪽 점수·달력, 오른쪽 기록·배지)이
// 한 FlatList에 들어가지 않아 ScrollView를 그대로 두고, 스크롤 위치로 끝에 가까운지를 아래 함수로 판단한다. 시험은 tests/explorelist.test.ts.
export { hasMore, nextShown, PAGE_SIZE, rowsShown } from "./explorelist";

/** 넓은 화면에서 FlatList의 onEndReachedThreshold와 같은 뜻: 남은 아래 길이가 화면 높이의 이만큼 이하이면 다음 20개를 그린다 */
export const END_SCREENS = 1;

/** 끝에 가까운가: 화면 높이를 아직 모르면(0) 아니다. 내용이 화면보다 짧으면 남은 길이가 0 이하라 가깝다 */
export const nearEnd = (offset: number, content: number, viewport: number, screens: number = END_SCREENS): boolean =>
  viewport > 0 && content - offset - viewport <= viewport * screens;

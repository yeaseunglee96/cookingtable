# 장식 아이콘 읽기와 모집 기준 안내

공용 Ionicons를 장식 요소로 접근성 트리에서 숨기고, 카드의 사진 변경·기록 삭제 버튼에는 명시적 이름을 달았다. 아이콘 숨김으로 의미가 사라지지 않도록 홈 목표 진행 숫자는 달성/진행 중을, 분석 단계는 완료/진행 중/대기 중과 기존 안내를 접근성 이름에 포함한다. 기존 선택 상태·버튼 동작·시각 레이아웃은 유지한다.

모집 정책 서버의 `G1_recruitment_basis`를 참여자에게 `모집 참여 조건을 확인해 주세요`, 관리자에게 `모집 참여 기준`으로 표시한다. 기존 `G1_consent`의 이전 학습 동의 의미는 별도로 유지한다. 동의 생성, 지급 판정과 알고리즘 변경은 없다.

2026-11-12 KST Windows, 로컬 Node 합성 시험: `apps/cooking_app`에서 `npm test` 283/283 통과. 새 `tests/iconAccessibility.test.ts`는 공용 Icon의 접근성 속성과 공용 버튼 이름을 모사한 React/JSX 환경에서 확인하고, AST로 앱의 아이콘만 포함된 직접 Pressable에 명시 이름이 있는지 및 사진 변경의 이름을 확인한다. `cashpoints.test.ts`는 모집/기존 판정의 참여자·관리자 문구를 확인한다. 접근성 이름의 실제 TalkBack·VoiceOver·브라우저 렌더링 및 Fold 기기는 미검증이다. 기존 QA APK 99f0에는 이 변경이 없다.

전 호출지점 AST 읽기에서는 공용 Icon 83회 중 부모가 Pressable 50, View 29, 표현식 루트 3, SafeAreaView 1이었다. 아이콘만 있는 직접 Pressable의 명시 이름 누락은 0이었다. 탭은 tabBarAccessibilityLabel, 표지 사진은 radio selected, 배지는 이름·획득 여부, 타이머는 시작/멈춤 이름을 사용한다. 검사기는 정적 코드상 명시 속성과 구조를 확인할 뿐 실행 중 동적 이름의 품질이나 스크린리더 발화를 보장하지 않는다. 분석/홈의 상태 이름은 코드 검토이며 화면 동작 시험은 아니다.

초기 검색은 PowerShell 따옴표와 rg 기본 정규식의 lookahead 미지원으로 실패했고 PCRE2 및 JSX AST 읽기로 다시 확인했다. 이전 APK는 수정하지 않았다. 타입 검사 결과와 파일 해시는 아래에 기록한다.

| 파일 | SHA-256 |
| --- | --- |
| `apps/cooking_app/package.json` | `5cd02d4db43788265c9fe43831e3855840ed1d8eda194b8f7bfdfa7cbc679489` |
| `apps/cooking_app/src/components/ui.tsx` | `e178eaff97e5bfa0c93f1c2b9cdb623965d96550a544e28900f1028d78c83725` |
| `apps/cooking_app/src/app/card.tsx` | `f16b6556b7fa4cb86694313635e90298058547a8e6c26209fb03cd7a4b35a3cb` |
| `apps/cooking_app/src/app/analyze.tsx` | `d3d5896773d64c3817819100c9cea29b9014443ae41a0db67d4f5869da24cca4` |
| `apps/cooking_app/src/app/(tabs)/index.tsx` | `7cf8e069be53f6f1bab95980b0d8296d3716e043b16f58815be05bf7d24877c1` |
| `apps/cooking_app/src/lib/cashpoints.ts` | `72c5aa508738f55fb832958b7bb106cb35ed2c88de49f6def8795eb8a6a8fe28` |
| `apps/cooking_app/src/lib/rewardadmin.ts` | `8e64e7c2fad7441673610c01e56d85e83eccd5663517abdbd651d6c63a23b078` |
| `apps/cooking_app/tests/cashpoints.test.ts` | `ef1f424d7d2638b9158d856e12fc3110c99ad69d4716172aeb547dc291123b18` |
| `apps/cooking_app/tests/iconAccessibility.test.ts` | `0f57cc22b8dac089da37f83b34267d2065087857d576ac8d0833d63dc5a70072` |

최종 타입 검사 `npx --no-install tsc --noEmit` 종료 코드 0, 진단 없음.

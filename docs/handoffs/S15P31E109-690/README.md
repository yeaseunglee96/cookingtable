# 계정 전환 수정 인수와 로컬 QA

2026-11-12. 대상은 통합 후보 `0cf70934ca6d28d4441be4d90277a41f64c97040` 위의 이 변경이다. `origin/master`의 원본 `704f9631ef`(서버)와 `61a1a59d58`(앱)을 파일과 문맥별로 비교하여 필요한 코드만 옮겼다. 브랜치 병합·체리픽은 하지 않았다.

같은 휴대폰에서 다른 로그인으로 바꿀 때 남은 닉네임이 충돌하면 새 임시 닉네임으로 최대 세 번 재시도한다. 서버는 POST /users 충돌을 `nickname_taken`과 `already_registered`로 구분한다. 구버전 서버의 코드 없는 409 뒤 /me가 401이면 새 닉네임으로 재가입한다. 오류 집계는 코드가 있는 거절과 판독 한도를 각각 원래 상태로 센다. 기존 종이 테스트 정책은 변경하지 않았다.

## 실행과 결과

- Windows, Node/tsx, 로컬 앱 디렉터리에서 `npm test`: 298개 통과, 실패 0. 새 계정 전환 9개 중 8개는 모의 가입 함수 시험, 1개는 실제 앱 어댑터 `connect`에 모의 응답을 주어 코드 없는 409 → 401 → 재가입 → 서버 닉네임 저장 순서를 확인했다. `paperTestPolicy.test.ts`도 전체 시험에 포함됐다.
- `npm run typecheck`: 통과.
- 로컬 Expo 웹 서버 `npm run web -- --host localhost --port 19076`, IAB 390×844에서 온보딩 건너뛰기 후 로그인 선택 화면의 카카오·Google·비로그인 버튼 표시를 확인했다. 인증 클릭이나 실제 계정 전환은 하지 않았다.
- 서버 Java 21, 임시 PostgreSQL 16 HTTP 통합 시험: 최초 작업트리 `target/classes`의 오래된 `V26__review_sessions.sql`과 현재 V26이 충돌해 초기화 실패. 기존 target은 보존했다. target을 제외한 별도 임시 소스 복사본에서 `mvnw.cmd -Dtest=AppApiIntegrationTest,ErrorReportsIntegrationTest test` 재실행 결과 46개 통과, 실패·오류 0. 두 409의 HTTP 응답과 각 사용자별 /me를 포함한다.

## 범위와 남은 확인

모의 인증과 로컬 화면은 실제 OAuth, 운영 제출, 실기기, 100명 수용, 실메일 발송이나 APK 검증이 아니다. 운영 배포·유료 호출·한도 변경은 하지 않았다. 코드 없는 409의 복구는 모의 서버로 확인했으며 실제 OAuth와 서버 조합 확인이 남는다. 원본 target에 남은 과거 파일은 삭제하지 않았으므로 해당 폴더에서 재실행 시 같은 충돌이 날 수 있다.

## 시험 근거 보강

- Node `v24.14.0`, npm `11.9.0`, Java Temurin `21.0.10+7`; Windows x64. 앱 `npm test` 출력에서 298 tests/pass 298/fail 0, 이후 `npm run typecheck` 종료 0을 관찰했다. 전체 원시 npm 로그는 파일로 저장하지 않았으므로 해시나 사후 재현 로그로 표현하지 않는다. 재현: `cd apps/cooking_app; npm test; npm run typecheck`.
- 서버의 실제 Surefire XML에서 시험명·건수·시간을 추출한 [요약](surefire-summary.json)에는 원본 XML의 SHA-256도 기록했다. 원본 XML은 시스템 환경 정보를 포함할 수 있어 게시하지 않았다. 39+7=46건, 실패·오류·건너뜀 모두 0이다.
- 시험 사본은 `C:\Users\rlead\AppData\Local\Temp\robotable-690-test-2da9a3bd695c474cb1361ad4ff73dca9`이며 기존 작업트리 `services/app-service`를 `target` 제외 복사한 것이다. 네 핵심 소스의 SHA-256은 아래와 같고 커밋 `a1ce703d1a`의 해당 작업트리 파일과 각각 일치함을 확인했다. 전체 트리의 일치를 별도로 해시한 것은 아니다.
  - `AppApi.java`: `b00fdf86e84381b35c681348c0af246f407d6e4358b5e4045b7f32493ebd100c`
  - `ErrorReports.java`: `6ea00169be6c35e77e5de72e6d4b0d2349d1e4aceaeba4f2d31cdc7e220ea6b0`
  - `AppApiIntegrationTest.java`: `2bbc3c7ad38d3f2c224af42659645cb66b66d68dcd520b6606d026e88fa3a9c0`
  - `ErrorReportsIntegrationTest.java`: `a2ebe225c477cebf9841e01af1234f602986ae713a9e8f986936ecc03ac6eccc`
- 재현은 새로운 빈 폴더에 소스를 `target` 없이 복사하고 Java 17 이상을 지정한 후 `./mvnw.cmd '-Dtest=AppApiIntegrationTest,ErrorReportsIntegrationTest' test`를 실행한다. 테스트 자체가 임시 PostgreSQL을 시작한다.

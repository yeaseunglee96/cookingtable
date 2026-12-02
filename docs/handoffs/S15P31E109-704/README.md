# 일반 동의 화면의 요청 본문 계약 수정

S15P31E109-704 · 2026-11-12 20:12~20:17 KST · Windows x64, Chrome 360×780, Node 24.14.0, Java Temurin 21.0.10, 임시 PostgreSQL 16.13/V40. 모든 계정·영상·선택·이벤트는 **합성 시험 fixture**다. 실제 참여자의 동의나 철회를 생성하지 않았다. 운영·실제 인증·모델·메일은 호출하지 않았다.

## 문제와 수정

일반 모드의 `/usage-consent`에서 후기·영상 소개 선택을 저장할 때 목적은 URL에 이미 들어가지만 앱이 요청 본문에도 `purpose`를 넣었다. 서버 `UsageConsentApi.Input`은 `client_event_id`, `state`, `policy_version`만 받으며 미지 필드 거절이 켜져 있다. 수정 전 합성 후기 선택의 POST가 HTTP 400이었고 서버 로그는 `Unrecognized property "purpose"`를 기록했다. 화면은 저장 불확실 안내를 보였다. 서버가 목적을 무시하도록 완화하지 않고 앱이 세 허용 필드만 보내도록 고쳤다. 동일 선택의 재시도 ID는 유지한다. 종이 모드와 서버 동의 이력 로직은 바꾸지 않았다.

## 시험 결과

- 일반 웹 모드 `EXPO_PUBLIC_PAPER_TEST_MODE=0`, 서버의 종이 테스트 flag 기본 false(해당 환경 변수 미설정), 보상 기본 off. 실제 Expo 웹의 직접 `/usage-consent` 화면과 실제 Spring HTTP를 루프백 프록시로 연결했다. Spring은 dev-header의 새 합성 계정, 임시 DB는 새로 초기화했다. [일반 선택 화면](choices.png)은 후기·영상 두 목적을 독립적으로 표시했다. 접근 경로의 제품 내 연결까지 증명하지 않는다.
- 합성 후기 `granted`와 영상 `withdrawn`을 선택했다. 프록시는 첫 후기 POST의 서버 201을 받은 뒤 클라이언트에 503을 전달해 응답 유실을 모사했다. 화면에서 `저장 다시 확인하기`를 누르자 동일 ID·본문으로 후기 200 중복 응답, 영상 201이 나왔다. 서버 GET은 후기 `granted` seq1, 영상 `withdrawn` seq1이고 종이 `effective` 필드는 없었다. [합성 프록시 로그](synthetic-proxy-log.json)는 가짜 이벤트 ID만 포함한다.
- 이후 같은 합성 후기의 철회를 **화면이 아닌 직접 로컬 HTTP**로 보냈다: 201, 동일 ID 재전송 200·duplicate=true. 최종 후기 withdrawn seq2, 영상 withdrawn seq1. [합성 철회 요약](synthetic-withdrawal-summary.json). 선택과 철회는 실제 사람의 의사가 아니다. 같은 화면에서 철회 진입은 별도 확인이 필요하다.
- 수정 후 `apps/cooking_app` 전체 `npm test` 300/300과 `npm run typecheck` 종료 0. 추가 시험은 전송 본문의 허용 필드와 ID 보존을 확인한다. 첫 전체 실행은 종이 정책 테스트의 컴포넌트 모의에 새 helper export가 빠져 실패했으며 모의 의존성을 갱신한 뒤 통과했다. 이 시험기 실패는 제품 실패와 구분한다.

## 실패와 범위

첫 프록시는 서버가 허용한 18974가 아닌 19080 origin을 사용해 POST 403을 받았다([화면](fixture-origin-failure.png)); 서버 허용 출처로 옮긴 뒤에 관측한 400과 별도다. `127.0.0.1:18974`는 앞선 합성 검수의 브라우저 저장 상태가 남아 해당 초안으로 이동하고 존재하지 않는 합성 검수 조회가 404였다. 이전 데이터를 지우지 않고 서버 허용 목록의 별도 `localhost:18974` origin을 사용했으며 이후 초기 동의 상태는 두 목적 `unanswered`로 확인했다. 실패 화면이나 404를 동의 저장 성공으로 세지 않는다.

별도 paper 행을 생성·승격·변경하지 않았고 기존 종이 모집 자료나 운영 DB에 접근하지 않았다. 이 시험은 테스트 모드 종료 후 기존 보관 자료의 보존·삭제 정책, 실제 참여자 동의, 실제 OAuth·물리 기기, 운영 공개 복구를 증명하지 않는다. 최신 모집의 앱 추가 동의 제거와 종이 테스트 모드 경계는 유지했다. 일반 화면에 `설정에서 언제든 바꿀 수 있어요`라고 적혀 있지만 현재 `UsageConsent` 컴포넌트의 제품 내 진입 경로가 확인되지 않아 일반 모드 변경 UI 검증과 별도 설계 판단이 남는다.

## 재현

1. `services/app-service`를 빈 임시 폴더에 `target`을 제외해 복사하고 `./mvnw.cmd -o test-compile exec:java '-Dexec.mainClass=com.robotable.app.LocalReviewRun' '-Dexec.classpathScope=test'`를 JDK 17 이상에서 실행한다. 기존 서버 포트 소유자를 먼저 확인한다. `REVIEW_FIXTURE_READY`의 새 임시 DB와 `review-fixture`만 사용한다. 이번 사본은 `C:\Users\rlead\AppData\Local\Temp\robotable-normal-consent-0baf4ec7876a42029e30c73f4e3145c6`이다.
2. 앱에서 `EXPO_PUBLIC_PAPER_TEST_MODE=0`으로 `npm run web -- --host localhost --port 19076`, 저장소 루트에서 `node docs/handoffs/S15P31E109-704/proxy.cjs` 실행. 브라우저에서 외부 요청을 막고 `http://localhost:18974/fixture`를 연다. 프록시는 합성 인증을 제공하며 합성 후기 첫 성공 응답을 503으로 바꾼다. 결과는 `/fixture-log`에서 볼 수 있다. 최초 한 회 응답 유실을 다시 시험할 때는 새 임시 DB·새 프록시가 필요하다.
3. 프록시·Expo·Spring을 이번에 실행한 세션만 종료했고 18974·18975·19076·19080 및 임시 DB 포트 50307의 LISTEN이 없음을 확인했다. 시험 origin의 합성 브라우저 상태는 남을 수 있다.

소스 SHA-256: `usage-consent.tsx` `6dc4c992ffa91b48864eb053eda97c825e174f0b9440ecc004dbbbca8b547a54`; `participationConsent.ts` `9c585571fa7e64f492cf6a4dc1040598f401aafc3cf520a3a7b97736f5400d23`; `participationConsent.test.ts` `540f02fdf3b47ac73f3f0ffd7467a73069dc114c4ad442660abb7d74a34a7f7d`; `paperTestPolicy.test.ts` `7d7663aa69e1e27aab58fba4184b931a817b977d93e4dc9cc92c5a92d3fa2a27`; `UsageConsentApi.java` `683327bf381f867f3d5767c74d547cf0ba86efb6ce29a4242b1b2cf86f6e6e53`; `proxy.cjs` `e02ee853d1ece5533fbf5c24cd838f84b72bec7c1e0e92e965945d9f245df100`.

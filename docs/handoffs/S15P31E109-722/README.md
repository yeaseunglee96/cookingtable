# S15P31E109-722: 신규 참여자의 앱 계정 연결 — 부분 인계

상태: **재개 후 제한 범위 검증**. 2026-11-13 사용자 정정으로 작업을 재개했으며, 722 수정 후 721의 지연 재시도와 계정 전환을 합성 Chrome 환경에서 확인했다. 실제 OAuth, 운영 및 기기는 미검증이다. 00:50 중단과 당시 미완료 상태는 아래 이력으로 보존한다. 이 기록은 배포 승인이 아니다.

## 배경과 수정

기존 조사 커밋 `0d9ab82faa`에서 신규 합성 owner의 참여 상태 조회가 401이며 웹에서 앱 프로필로 이어지는 경로가 없음을 확인했다. `apps/participant-guide-preview/a-participation.js`는 사용자가 닉네임을 직접 입력하고 명시 버튼을 누른 뒤 기존 `/api/app/v1/users`를 호출한다. 401은 미가입으로 확정하지 않는다. `/me`의 user_id와 참여 상태의 account_id를 비교해 일치해야 서약 항목을 보인다. JWT의 iss/sub 디코딩은 화면 전환 감지용이며 서버 인증을 대신하지 않는다. 생성 결과 확인에 실패하거나 전송 후 계정이 바뀌면 생성 가능성을 불확실하게 안내한다. OAuth 로그인 후 복귀 경로는 `/app/`이므로 사용자가 안내 화면으로 직접 돌아와야 한다.

## 관찰과 조건

2026-11-13 00:45–00:50 KST, Chrome에서 탭 생성 후 실제 `innerWidth=360`, `innerHeight=780`을 측정했다. Spring 원본은 `6983d33aac4dda20b2cda159b6ed3e99d8096295` 고정, 로컬 127.0.0.1:19312와 일회용 내장 PostgreSQL, 프록시 127.0.0.1:19311을 사용했다. 합성 JWT와 개발용 owner 헤더는 실제 인증이 아니다. 모든 닉네임과 계정은 합성 입력이며 서약 POST는 하지 않았다. 스크린샷은 보존하지 못했고 다음 관찰은 UI 접근성 상태와 프록시 로그에 근거한다.

- 빈 닉네임은 입력 오류로 차단됐다. 기존 합성 닉네임에 대해 격리 Spring이 `409 nickname_taken`을 반환했고 중복 안내를 보였다.
- 새 합성 닉네임 생성은 Spring 201을 프록시가 503으로 대체했다. 화면은 생성 여부 불확실을 안내했고 재시도에서 `/me` 200과 `/participation/me` 200의 같은 ID를 확인한 뒤 미선택 서약 항목을 보였다.
- 전송 전 B에서 C로 전환하면 계정 변경을 안내했고 B/C 프로필 POST가 없었다. C의 프로필 201 응답을 10초 지연하는 사이 D로 전환하면 처음 계정에 생성됐을 수 있다고 안내했다. C로 돌아오면 미선택 서약 항목을 보였다.
- 이미 생성된 A에 대해 첫 참여 상태 401과 `/me` 401을 프록시에서 합성 주입했다. 그 뒤 **실제 격리 Spring**의 사용자 생성은 `409 already_registered`, 후속 `/me` 및 참여 상태는 200과 일치 ID를 반환했고 미선택 항목이 표시됐다. 주입된 401을 실제 서버 인증 결과로 해석하지 않는다.
- 신규 D에 대해 `/users` 401을 프록시에서 합성 주입했고 재로그인 안내가 표시됐다. POST는 실제 Spring에 전달되지 않았다. 첫 UI 입력 시 존재하지 않는 `fill` 메서드를 사용한 시도는 오류로 끝나 입력이나 요청을 발생시키지 않았고, 이후 정상 입력으로 진행했다.

`profile-log.json`, `race-log.json`은 프록시 관측 결과이며 `upstream: null`은 프록시가 응답을 주입한 경우다. 프록시 스크립트는 실행 당시 그대로 보존하므로 기존 PC 절대 경로를 포함한다. 다른 PC에서 재개할 때 경로를 검토하고 별도 일회용 서비스와 DB를 먼저 구성해야 한다. 별도 DB 행수 조회는 하지 않았다.

## 남은 작업

1. 변경 후 JS 문법과 diff를 다시 확인하고, 기존 721의 지연 요청 중 잠금·동일 이벤트 ID 재시도 및 계정 전환 경계를 합성 fixture로 회귀 검증한다. 기존 721 완료 증거는 이번 수정의 회귀 증거가 아니다.
2. 계정 생성 401, 409, 응답 유실, 전송 전후 계정 전환 결과와 계정별 프로필 조회를 다시 살펴보고, 실제 OAuth 및 복귀는 별도의 적법한 환경과 승인 아래 확인한다.
3. 요청 소스·fixture·로그 및 인증 경계를 검토한 뒤 완료 여부를 결정한다. 실개인 동의, 운영 데이터, 배포, 유료 호출은 이 회차에서 수행하지 않았다.

00:50 KST 작업 종료 시 이 회차의 프록시와 Spring 프로세스는 Ctrl-C로 종료했다. 19311·19312·59494의 LISTEN 및 기록한 Spring/DB PID 조회 결과는 없었다. 타 프로세스·기존 DB는 건드리지 않았다.

## 2026-11-13 재개: 721 합성 회귀

사용자가 기존 PC 중단 기록을 과거로 정정하고 작업 재개를 지시했다. 05:55 KST의 소스 기준 커밋은 `7f03c67894`, `a-participation.js` SHA-256 `42813b91a893562201f1a7f45d955928dc897e52617cc5e7b35f9d6b06b1e687`; `node --check`와 `git diff --check`는 통과했다. 721의 이전 증거와 달리 **722 수정 후 소스**로 다음 경계를 재확인했다. Windows Chrome에서 각 탭을 만든 뒤 viewport를 설정하여 두 회차 모두 `innerWidth=360`, `innerHeight=780` 실측. API는 loopback 19314 메모리 fixture이며 모두 합성 계정·항목이다. 실제 OAuth, 운영, 실제 사람의 동의나 DB 저장을 확인한 것이 아니다.

1. [10초 후 503 fixture](resume-721-loss-fixture.cjs)에서 선택 후 신청하는 동안 체크와 버튼이 비활성이고, 503 이후 선택 해제 시 버튼이 비활성임을 확인했다. 재선택 후 두 POST 모두 동일 이벤트 ID·`checked:[true]`; [로그](resume-721-loss-log.json). 이 fixture는 두 요청 모두 503이며 서버 저장·멱등 결과는 구현하지 않는다. UI 텍스트 대기 API의 첫 시도는 실제 10초가 경과하기 전에 deadline 오류가 났고 이후 화면에서 503 안내를 확인했다.
2. 기존 [721 인증 fixture](../S15P31E109-721/auth-fixture.cjs)에서 A 선택 후 B로 전환하고 전송하면 계정 변경 안내와 POST0. B에서 다시 준비해 전송한 POST1 응답을 8초 지연하고 토큰 갱신 503을 합성 주입하면 '신청 당시 계정에 접수됐을 수 있어요'를 보였다. [로그](resume-721-auth-log.json)는 B POST1만 기록한다. 실제 저장은 구현하지 않는다.

두 탭과 viewport를 정리하고 해당 fixture 프로세스를 종료했다. 스크린샷은 저장하지 않았다. 722의 앞선 격리 Spring 프로필 생성 시험은 위 00:45 회차이며, 실제 OAuth·운영·기기 및 모든 경합을 검증했다는 뜻은 아니다. OAuth 복귀가 `/app/`인 현재 제약은 그대로다.

## 2026-11-13 06:00: 로그인 뒤 수동 복귀 안내

프로필 입력 화면의 로그인 링크는 OAuth 기존 계약에서 `/app/`으로 보내므로 이 안내 화면으로 직접 돌아와야 한다. 해당 닉네임 설명 옆에 이를 명시했다. OAuth 설정과 복귀 경로는 바꾸지 않았다. 수정 소스 SHA-256 `987cdb038f9dad98b1a749263b8cac0cc5706c6b1f4eb80bd376eb16ebfb4096`; `node --check` 및 `git diff --check` 통과.

Windows Chrome, 탭 생성 후 `innerWidth=360`, `innerHeight=780` 실측. [루프백 메모리 fixture](return-fixture.cjs)의 합성 JWT와 참여 상태 GET401로 프로필 입력 화면을 열어 새 복귀 안내와 `return_to=/app/` 링크를 확인했다. [요청 로그](return-log.json)는 GET401 한 건이고 프로필·서약 POST는 없다. 실제 로그인이나 자동 복귀, OAuth, 운영, 기기 검증은 하지 않았으며 스크린샷은 저장하지 않았다. 테스트 탭을 닫고 viewport를 되돌렸고 fixture는 종료했다.

## 2026-11-13 06:04: 서명된 합성 JWT와 실제 서버 소유권

기존 722의 개발용 헤더 시험과 별도로, 고정 `6983d33aac4dda20b2cda159b6ed3e99d8096295` 서비스의 임시 사본에서 [독립 JUnit](ProfileParticipationJwtBoundaryTest.java)을 실행했다. Java Temurin 21.0.11, 오프라인 Maven, 일회용 PostgreSQL 16.13·Spring과 127.0.0.1 전용 임시 JWKS, 즉석 RSA 서명 키 및 두 합성 UUID 계정을 사용했다. `prod-jwt` 검증을 실제 로컬 서버 HTTP에서 거치며 운영 키·서버와 OAuth는 사용하지 않는다. 한 시험 통과, 실패·오류·건너뜀 0, 시험 24.34초·전체 Maven 53.436초. [JUnit 결과](jwt-junit-result.txt).

- A 신규 참여 조회401 → A 프로필 생성201 → `/me.user_id`와 참여 `account_id`가 같고 서약 배열0. 잘못된 RSA 서명은 `/me` 401.
- B 토큰에 A의 개발용 소유자 헤더를 붙인 요청은 미등록401. B 프로필 생성201 후 A와 다른 ID 및 B 자신의 참여 조회200·서약 배열0. A의 재생성은 `409 already_registered`. 일회용 DB에서 app_user 2행, participation_pledge 0행을 직접 조회했다. 서약 POST는 보내지 않았다.
- 시험이 직접 만든 PostgreSQL 50303과 JVM PID 13080·DB PID 9164는 종료 후 LISTEN/프로세스 조회에서 없었다. JWKS와 Spring은 테스트 종료 시 닫혔다. 다른 프로세스와 DB는 건드리지 않았다.

재현은 고정 커밋의 `services/app-service`를 새 임시 폴더에 `git archive`로 추출하고 위 시험을 `src/test/java/com/robotable/app/`에 복사한 뒤 Java 21에서 `./mvnw.cmd -o '-Dtest=ProfileParticipationJwtBoundaryTest' test`를 실행한다. 이 회차는 Chrome 시험이 아니며 실제 OAuth 로그인·브라우저와 서명 토큰의 결합, 운영 설정, 실기기는 미검증이다. 합성 값의 DB 행은 테스트 종료에 따라 일회용 DB에만 존재했다.

## 2026-11-13 06:07: Chrome과 서명 JWT 서버 연결

위 HTTP 단독 JUnit과 별개의 회차다. Windows Chrome에서 탭 생성 후 `innerWidth=360`, `innerHeight=780` 실측. 고정 서비스 `6983d33aac4dda20b2cda159b6ed3e99d8096295`의 새 임시 사본, 일회용 PostgreSQL 16.13·Spring `prod-jwt`·즉석 RSA 키와 로컬 JWKS를 사용했다. [실행기](LocalSignedProfileRun.java)는 합성 A/B UUID와 서명 토큰을 만들고 [프록시](signed-browser-proxy.cjs)는 127.0.0.1에서만 원본 사이트와 서비스·가짜 토큰 갱신을 연결한다. 실제 OAuth·운영키는 사용하지 않는다. 소스 `a-participation.js`는 `80d0651d07`의 SHA-256 `987cdb038f9dad98b1a749263b8cac0cc5706c6b1f4eb80bd376eb16ebfb4096`.

신규 A에서 참여 상태401 → 사용자가 합성 닉네임을 직접 입력하고 명시 버튼 클릭 → 서버 `/users`201 → `/me`200과 참여 상태200의 ID 일치 → 합성 항목 3개 미선택 및 신청 버튼 비활성 화면을 관찰했다. [프록시 로그](signed-browser-log.json)에 서약 POST는 없다. 이 회차에서 DB 행수는 직접 조회하지 않았다. 실제 로그인·OAuth, 운영·실기기 및 사용자 동의는 검증하지 않았고 스크린샷은 없다.

탭을 닫고 viewport를 원복했다. 06:08 KST 종료 후 프록시19311, Spring19312, 합성 JWKS/토큰19316, 일회용 PostgreSQL56796의 LISTEN 및 JVM PID30968이 없음을 확인했다. 재현하려면 위 고정 커밋의 서비스 임시 사본에 실행기를 테스트 소스로 넣고 Java21에서 `./mvnw.cmd -o test-compile exec:java '-Dexec.mainClass=com.robotable.app.LocalSignedProfileRun' '-Dexec.classpathScope=test'`를 실행한 뒤, 저장소 루트에서 `node docs/handoffs/S15P31E109-722/signed-browser-proxy.cjs`를 실행해 로컬 페이지를 연다. 별도 일회용 DB와 합성 자료 외에 사용하지 않는다.

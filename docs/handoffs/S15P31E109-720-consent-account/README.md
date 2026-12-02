# 일반 설정 동의의 인증 갱신 계정 경계

S15P31E109-720 · QA Epic687 / 결함 Story689 / sprint59372 · 관련 591·700·706. 2026-11-13 00:09 KST, 앱 소스 `4665376730` 기반 일반 웹 출력, Windows Chrome의 탭 생성 후 실측 `innerWidth=360`, `innerHeight=780`. [루프백 fixture](before-fixture.cjs)의 가짜 JWT A/B·합성 정책과 메모리 응답만 사용했다. 실제 OAuth·운영 서비스·사람의 동의는 아니다.

합성 A로 설정의 후기 선택을 누르자 A POST에 fixture가401을 주고 갱신에 B 토큰을 주었다. 앱은 같은 선택을 B POST로 재전송했고 fixture가 합성201을 반환하자 화면에 동의함이 표시됐다. [요청 로그](before-log.json)는 A POST401→B 토큰 갱신→B POST201과 B 상태 GET을 보여준다. 메모리 fixture는 실제 동의 DB가 아니며 실제 OAuth 전환의 발생 빈도나 운영 이력은 확인하지 않았다. 코드상 `UsageConsent.send`가 공통 `call`의 토큰 갱신 재시도에 원래 계정 제한을 전달하지 않는 경계가 원인 후보다. 탭·19318 fixture 종료 및 viewport 원복을 확인했다. 스크린샷 파일은 없다.

재현은 `4665376730`의 앱을 일반 모드에서 웹 출력해 `%TEMP%/robotable-qa636-fixed-20261112`에 두고 `node docs/handoffs/S15P31E109-720-consent-account/before-fixture.cjs`를 실행한다. Chrome에서 `http://127.0.0.1:19318/app/settings`를 열고 합성 후기 선택을 누른 뒤 `/fixture-log`를 읽는다. 이 fixture는 A 요청401 이후 B 토큰을 의도적으로 반환하며 모든 상태는 프로세스 메모리에만 있다. 종료 후 해당 서버만 멈춘다.

## 수정과 00:12~00:15 합성 재검증

일반 설정 `UsageConsent`가 정책을 읽은 토큰을 선택 이벤트와 함께 메모리에 묶고, 기존 `call`의 `expectedToken`으로 읽기·선택·철회·재시도 및 후속 상태 조회를 제한한다. 토큰은 요청 본문에 넣지 않는다. 계정이 다르면 기존 공통 검사에서 재전송을 중단한다. 응답이 유실되거나 계정이 바뀌어 결과를 확인할 수 없을 때는 저장 여부를 단정하지 않고 같은 계정 확인과 재시도를 안내한다. 같은 `iss`/`sub`의 새 토큰은 기존 공통 계약대로 허용한다.

Windows Chrome에서 탭을 먼저 열고 `innerWidth=360`, `innerHeight=780`을 실측했다. 합성 메모리 fixture와 가짜 JWT만 사용한 세 회차다.

- [A→B](after-switch-log.json): A POST401 후 B 토큰이 갱신돼도 B POST0. 화면의 ‘저장 다시 확인하기’를 다시 눌러도 B POST0, 저장 여부 미확인·같은 계정 확인 안내.
- [동일 주체 갱신](same-account-log.json): `iss`/`sub`는 같고 토큰 문자열은 다른 A1→A2, POST401→201이며 두 이벤트 ID 일치. 화면은 합성 동의함 표시.
- [응답 유실 모사](lost-response-log.json): 메모리 fixture가 첫 선택을 저장했다고 가정하고503을 반환한 후, 다시 확인 시 같은 이벤트 ID로200. 화면은 합성 동의함·다른 목적 미선택을 표시했다. 실제 DB 멱등성 검증은 아니다.

앱 전체 `npm test` 301/301, `npm run typecheck`, `git diff --check` 통과. 수정된 `UsageConsent.tsx` SHA-256 `35029ecc04ebf09e42a9a4388472e7a30bc4f0c46e842a0c6447142f15f2a494`. Chrome 탭과 19318·19319의 해당 Node 서버는 종료하고 viewport를 원복했다. 스크린샷 파일은 없으며 실제 OAuth, 서버·DB, 모든 동시 전환 및 운영·물리 기기는 미검증이다. 개인의 동의를 생성하지 않았다.

재현은 수정 소스의 일반 웹 출력을 `%TEMP%/robotable-720-fixed-20261113`에 생성한다. [A→B fixture](after-switch-fixture.cjs)는 `node`로 실행해 19318 설정에서 합성 후기 선택·다시 확인을 수행한다. [같은 주체/유실 fixture](same-loss-fixture.cjs)는 `QA_MODE=same` 또는 `QA_MODE=loss`로 별도 실행해 19319 설정에서 선택과 필요한 재확인을 수행한다. 각 `/fixture-log`는 메모리 합성 데이터만 반환한다. 실제 OAuth·서비스와 연결하지 않는다.

## 00:19~00:21 격리 Spring·일회용 DB 연계

앱 `74d1b81064`와 서비스 고정 `6983d33aac4dda20b2cda159b6ed3e99d8096295`의 추적 파일을 별도 임시 사본으로 연결했다. Windows Chrome은 탭 생성 후 `innerWidth=360`, `innerHeight=780` 실측. Java21.0.11·오프라인 Maven·PostgreSQL16.13, 합성 A/B 계정·가짜 토큰·dev-header 프록시와 실제 격리 Spring `UsageConsentApi`를 사용했다. 실제 OAuth·개인·운영 DB가 아니다.

첫 회차에서 A 선택의 401은 프록시가 서버에 보내지 않고 합성했고, 이어 B 토큰을 반환했다. 화면의 재확인 클릭까지 포함해 프록시 로그상 B 선택 POST는0이었다. [계정 전환 로그](real-switch-log.json). 이 회차는 서버가 A에 401을 반환하는 실제 인증·OAuth 동작을 증명하지 않는다.

같은 첫 회차의 별도 유실 시도는 격리 서버가403을 반환해 실패했다. 기존 fixture가 허용한 origin과 프록시의 19320 origin이 달랐고, [실패 로그](real-cors-failure.json)에 같은 ID의403 두 건이 있다. 임시 사본의 CORS 허용 origin을 정확히 `http://127.0.0.1:19320`으로 맞추고 **새 일회용 DB**로 재실행했다. 그 결과 A의 합성 선택 POST는 서버201을 받았으나 프록시가503으로 전달했고, 같은 ID 재확인은 서버200, 후속 GET200과 화면의 합성 후기 동의함·영상 미선택으로 이어졌다. [유실 재시험 로그](real-loss-log.json). 직접 DB 행수는 조회하지 않아 중복 행 개수는 주장하지 않는다.

[임시 실행기](LocalReviewRun.java)는 고정 소스의 기존 실행기에서 Spring 주소를 `127.0.0.1`로 제한하고 허용 origin만 위 값으로 바꾼 사본이다(SHA-256 `f11477601bb2a22ccb530eebfc6bbd1f2f2cee9be54d3b22f3730c8a987e3d01`). 제품이나 운영 CORS는 수정하지 않았다. [프록시](real-proxy.cjs)는 401 주입·계정 전환 또는 최초201 응답 유실을 합성한다. 최종 프록시19320·Spring18975·PostgreSQL53309는 모두 127.0.0.1에만 수신했고 해당 포트·프로세스가 종료된 것을 확인했다. 첫 회차도 19320·18975·55339 종료 확인. 탭 종료·viewport 원복, 스크린샷 파일 없음. 실제 OAuth·실기기·실서비스 및 모든 계정 전환 경합은 미검증이다.

재현은 고정 서비스 사본의 테스트 디렉터리에 실행기를 놓고 `./mvnw.cmd -o -q test-compile exec:java '-Dexec.mainClass=com.robotable.app.LocalReviewRun' '-Dexec.classpathScope=test'`로 새 임시 DB를 시작한다. 720 고정 앱 웹 출력과 프록시를 실행해 19320 설정에서 합성 선택을 수행한다. 기본 switch 모드는 첫 A POST에 합성401을 주고 B 토큰을 반환한다. 유실 회차는 반드시 새 DB와 프록시를 시작한 후 `/_mode/loss`를 호출한다. `/fixture-log`에 기록되며 모든 주소는 루프백이다. 실제 사람의 선택을 넣지 않는다.

## 00:24 합성 빠른 두 번 조작

`74d1b81064` 앱의 일반 웹 출력, Chrome 실측 `innerWidth=360`, `innerHeight=780`과 [합성 10초 지연 fixture](double-fixture.cjs)를 사용했다. 합성 후기 선택 버튼에 한 번의 빠른 더블클릭을 수행했을 때 두 목적의 선택 버튼이 비활성으로 표시됐고, [요청 로그](double-log.json)의 후기 POST는1건이었다. 10초 지연 응답 뒤 합성 후기 동의함과 영상 미선택을 표시했다. 메모리 fixture는 실제 개인·DB·OAuth가 아니며 이 관찰은 한 번의 더블클릭에 한정된다. 모든 동시 조작·물리 기기·운영 결과를 증명하지 않는다. 해당 탭·서버 종료, viewport 원복을 확인했고 스크린샷 파일은 없다.

재현은 위 수정 소스 웹 출력과 `QA_MODE=delay node docs/handoffs/S15P31E109-720-consent-account/double-fixture.cjs`를 사용해 19319 설정의 합성 후기 버튼을 빠르게 두 번 누르고 `/fixture-log`를 확인한다. PowerShell에서는 `$env:QA_MODE='delay'`를 먼저 설정한다.

## 00:36 다른 요청의 갱신이 선택 응답보다 앞선 합성 경합

앱 `74d1b81064`, Chrome 실측 `innerWidth=360`, `innerHeight=780`, [메모리 fixture](late-switch-fixture.cjs). 합성 A 정책을 읽고 후기 선택 POST를 보낸 뒤 20초 지연한 상태에서, 별도 게시 상태 GET이 지연401을 반환하고 토큰 갱신이 B를 반환하도록 했다. [요청·응답 시각 로그](late-switch-log.json)는 A 선택 POST 수신 → 별도 A GET401 → B 갱신 → A POST 합성201 응답 순서를 보여 준다. 이후 화면은 저장 여부 미확인과 같은 계정 확인 안내를 표시했고, B에서 다시 확인하기를 눌러도 B 선택 POST는0이었다. A에 실제 저장됐는지는 메모리 fixture로 알 수 없다. 실제 OAuth·운영 DB·모든 경합·실기기 시험이 아니며 합성 사용자·선택만 사용했다. Chrome 탭·19321 서버 종료와 viewport 원복을 확인했다. 스크린샷 파일은 없다.

재현은 위 720 고정 앱 웹 출력과 이 fixture를 19321에서 실행한 뒤 설정의 합성 후기 버튼을 신속히 누르고 약20초 뒤 `/fixture-log`를 확인한다. 초기 10초 지연 GET401보다 POST가 먼저 수신됐는지 로그로 확인해야 하며, 순서가 달라지면 이 회차와 같은 시험이 아니다.

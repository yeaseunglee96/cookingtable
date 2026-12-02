# A안 참여 신청의 로컬 연결 준비

S15P31E109-709 · 2026-11-12 · 기존 앱 계정의 서버 사용자 ID에 모집 등록과 버전별 온라인 확인을 연결하는 로컬 구현이다. 모든 실행은 일회용 PostgreSQL과 합성 계정·합성 문서만 사용했다. 실제 참여자의 서약·개인정보를 생성하지 않았다.

## 범위와 남은 일

기존 A 안내의 모의 서약 대화상자를 A에서만 신청 영역으로 교체했다. 모집 문서가 없거나 기능이 꺼져 있으면 준비 중으로 표시한다. 문서가 준비된 경우 현재 버전과 항목을 보여 주고 모두 직접 선택한 뒤에만 서버로 보낸다. 로그인은 기존 인증 서비스의 `/app/` 복귀 경로로 연결하도록 준비했지만 로그인 후 안내 페이지를 자동으로 다시 열지 않는다. 실제 OAuth, 앱 자동 로그인, 배포 경로와 외부 접근은 검증하지 않았다.

서버 기본값은 `app.participation.enabled=false`, 모집 ID는 빈 값이다. 활성 문서가 없으면 503이며 마이그레이션은 실제 모집·문서를 자동 생성하지 않는다. 최종 서약 문구·이용 범위·연락처·설문·지급·운영 배포는 구현하거나 확정하지 않았다. 기존 종이 모집의 개인 확인 unknown을 온라인 동의로 바꾸지 않으며 학습·삭제 정책도 변경하지 않는다. 사용자 요청의 자료 기본 영구 보관은 운영에서 보관·삭제 정책을 확인할 과제로 남고, 이 코드가 영구 보관이나 법적 권리의 처리를 증명하지 않는다.

모집과 앱 사용자 한 쌍당 등록 하나, 그 등록의 문서 버전별 확인 하나를 보관한다. 제출 시 문서 항목과 각 선택, 해시, 서버 접수 시각과 요청 ID를 함께 보관한다. 같은 버전의 문구가 뒤늦게 바뀌면 이전 확인을 새 문구의 확인으로 표시하지 않으며, 기존 항목을 조회한다. 버전과 해시는 문서 항목 배열을 UTF-8 JSON으로 직렬화해 SHA-256한 값이다. 제출 직전 인증을 새로 확인하고 서버가 반환한 앱 사용자 ID가 화면을 연 계정과 다르면 선택·요청 ID를 지운다. 이 경계는 모든 동시 계정 전환을 보장하거나 실제 인증 흐름의 검증을 대체하지 않는다.

## API 계약

| 경로 | 동작 |
|---|---|
| `GET /api/app/v1/participation/document` | 활성 모집 문서의 `campaign_id`, `version`, `items`, `sha256`. 비활성·설정 누락 시 503 |
| `GET /api/app/v1/participation/me` | 인증된 등록 사용자 본인의 `account_id`, 현재 버전, 과거 서약 항목·선택·해시·시각, 같은 모집의 본인 제출 목록. `no-store` |
| `POST /api/app/v1/participation/me` | `client_event_id`, `campaign_id`, `document_version`, `document_sha256`, `checked` 배열. 모든 항목이 true이고 현재 문서와 일치해야 201. 같은 요청 재시도 200, 같은 버전의 다른 요청이나 변경 문서 409. 응답 `no-store` |

앱 서버는 기존 인증의 owner를 `app_user`에 연결하며 닉네임이나 연락처로 계정을 합치지 않는다. 기존 `reward.submission`의 같은 사용자·모집 목록을 읽는 준비만 했고 새 영상 업로드나 지급 기능을 만들지 않았다. 미등록 앱 사용자는 401이다.

## 검증과 재현

- Windows, Node 24.14.0, Java Temurin 21.0.11, PostgreSQL 16.13. 최신 서버 소스를 임시 사본 `C:\Users\rlead\AppData\Local\Temp\robotable-709-d8e7447f77e54bddac75e96af3e436aa`에 복사하고 `./mvnw.cmd -o '-Dtest=ParticipationApiTest' test`로 일회용 DB와 실제 루프백 HTTP를 시험했다. 최종 1개 통합 시험 통과, 실패 0. 기본 off·문서 미설정 503, 미체크·해시 불일치 400, 미등록 401, 합성 접수 201·재시도 200, 다른 계정의 비노출, 다른 ID 409, 항목과 선택 보존, 기존 개인 동의 행 0, 같은 버전 문구 변경 후 과거 항목 보존, 개인정보 응답 `no-store`를 확인했다. 중간 초기 구현 시험은 Spring 프록시에 설정을 적용해 404가 계속 나와 실패했고 실제 대상에 적용한 뒤 통과했다.
- Chrome 390×844에서 첫 시도는 A에 `<main>`이 없어 신청 패널이 나타나지 않았다. footer 앞 삽입으로 고친 뒤 합성 3항목 기본 미선택과 버튼 비활성, 세 항목 선택 후 합성 POST 201, 새로고침 후 저장된 항목과 제출 0건을 확인했다. [저장 화면](a-received-before-account-guard.jpg)은 계정 guard를 추가하기 **전** 서버다. 별도 정적 사이트의 [준비 중 화면](a-not-connected.jpg)은 서버가 없는 조건이다. 실제 사람의 서약이 아니다.
- 최종 서버에서 합성 A로 체크한 후 별도 탭의 fixture 전환으로 B를 선택하고 원래 화면에서 신청했다. [계정 변경 안내](a-account-changed.jpg)와 체크 항목 제거를 확인했으며 그 시점까지 개인 신청 POST는 0이었다. 다시 시작해 합성 B에서 세 항목을 체크하고 제출하자 [신청 완료](a-received-final.jpg)와 POST 201을 확인했다. [프록시 기록](fixture-http.json)은 전체 1회 POST만 기록한다. 두 가짜 토큰을 서버의 합성 owner에 매핑한 시험이며 실제 OAuth나 모든 경쟁 조건의 검증은 아니다.
- [루프백 실행기](LocalParticipationRun.java)와 [프록시](fixture-proxy.cjs)는 합성 계정·합성 문서만 제공하는 로컬 시험 도구이며 운영 서비스가 아니다. 원본 서비스 사본에 실행기를 `src/test/java/com/robotable/app/`로 복사해 `./mvnw.cmd -o test-compile exec:java '-Dexec.mainClass=com.robotable.app.LocalParticipationRun' '-Dexec.classpathScope=test'`를 실행하고, 저장소에서 `node docs/handoffs/S15P31E109-709/fixture-proxy.cjs`를 실행한다. `http://127.0.0.1:19311/a.html`을 사용한다. 최종 실행은 19311·19312·일회용 DB 51137 모두 LISTEN 주소가 127.0.0.1이었다. 앞선 첫 UI fixture는 Spring 바인드 주소를 지정하지 않아 외부 인터페이스에서도 수신 가능했으며 외부 접속 여부는 확인하지 못했다. 합성 데이터만 있었고 최종 실행기와 테스트에는 127.0.0.1 바인드를 명시했다. 이 프록시의 합성 인증은 실제 OAuth가 아니다.

## 읽기 순서

1. [A 전용 연결](../../../apps/participant-guide-preview/a-participation.js)과 기존 `a.html`, `site.js`: 신청 버튼, 문서·로그인·상태·실패 안내.
2. [참여 API](../../../services/app-service/src/main/java/com/robotable/app/ParticipationApi.java): 기존 `Caller`와 `AppApi.userId`, 문서 검증, 등록·재시도·계정별 목록.
3. 기존 V39·V40 종이 모집/목소리 이력을 먼저 읽고 [V41](../../../services/app-service/src/main/resources/db/migration/V41__participation_registration.sql)의 별도 온라인 등록·문서·서약 구조를 읽는다. 기존 paper 행은 복사하거나 승격하지 않는다.
4. [격리 HTTP 시험](../../../services/app-service/src/test/java/com/robotable/app/ParticipationApiTest.java)과 위 합성 fixture를 확인한다.

파일별 SHA-256은 [소스 고정 목록](source-sha256.txt)에 남겼다.

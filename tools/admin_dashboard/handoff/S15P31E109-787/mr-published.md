기존 `/admin/` Basic 인증만으로 모집 조회·우수 선정·취소를 사용하도록 제한된 서버 측 프록시를 준비했습니다. 브라우저는 Google 갱신 토큰이나 JWT를 요구하지 않습니다. Jira: S15P31E109-787 · `[대시보드][프로토타입]` · 변경 유형: Spring 내부 인증·Nginx 프록시·관리 UI.

## 문제와 바뀐 동작

정적 모집 화면은 열리지만 app-service ADMIN JWT가 없어 조회가 거부됐습니다. 이제 브라우저는 기존 Basic 보호 아래의 `/admin/api/participation`만 호출합니다. Nginx가 사용자 인증을 확인한 뒤 브라우저 헤더를 버리고 서버 전용 키와 실제 Basic 사용자만 loopback 내부 경로로 전달합니다. 기존 `/api/app/`의 ADMIN JWT 검사는 바꾸지 않았습니다.

조회와 선정·취소만 전달하며 임의 관리자 프록시가 아닙니다. POST·DELETE는 정확한 사이트 Origin과 JSON을 추가 확인합니다. 키 미설정·위조·외부 peer·위조 actor·외부 Origin은 거부합니다. 기존 개인정보 폐기·복호화·선정 상한·중복·거래·감사 로직은 ParticipationAdmin bean을 호출해 재사용합니다. 감사 주체는 `dashboard-basic:<Basic 사용자>`로 기록해 Google 사용자를 가장하지 않습니다.

## 실제 검증

| 범위 | 조건 | 결과 |
|----|----|----|
| 신규 Java 경계 | 합성 키, MockMvc·설정 주입·기존 bean 위임 | 11개 통과 |
| 기존 JWT | 기존 ProdJwtTest, 합성 서명 키 | 7개 통과 |
| 실제 Nginx | 격리 Nginx+합성 loopback upstream | 4개 통과. Basic 거부, 헤더 위조 제거, Authorization/Cookie 제거, Set-Cookie 차단, no-store, POST·DELETE JSON/Origin/UUID 전달, 임의 경로 차단 |
| 프론트 | 기존 모집 시나리오와 단일 요청 검사 | 추가 토큰 갱신·Bearer 없이 조회, 상한·오류 비표시·no-store 확인 |
| 운영 후보 JAR | 운영 source a2f8e2a677에 새 클래스만 더함 | 위 Java 18개를 다시 검사한 뒤 package 성공, 80,951,770 bytes |

후보 JAR SHA-256은 `6b98ceff73af4ef410d41ca0bd6fadd759d59e703f52582d22787ebf94a0756a`입니다. 후보 소스·overlay 해시와 산출물 경로는 [검증 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/feat/S15P31E109-787-dashboard-basic-proxy/tools/admin_dashboard/handoff/S15P31E109-787/validation.json)에 있습니다.

독립 읽기 전용 보안 검토에서 차단할 인증 우회를 찾지 못했습니다. 이것은 사람 승인·운영 점검을 대신하지 않습니다. 기존 mvnw 배포 체크섬 검사가 실패해 wrapper를 수정하거나 검사를 끄지 않고 공식 Maven 3.9.11 컨테이너를 사용했습니다.

검증은 합성 요청만 사용했습니다. 실제 신청자 조회·우수 선정·취소·운영 DB·유료 모델 호출은 실행하지 않았습니다. 새 경계와 위임을 검증했으며 기존 선정 SQL의 DB 동시성 시험을 이번에 다시 수행한 것은 아닙니다.

## 코드 읽기 순서

[이 PC에서 고정 코드를 따라 읽기](http://127.0.0.1:8779/read/S15P31E109-787) — 로컬 전용 주소입니다.

1. recruitment.js `refresh`에서 단일 Basic 보호 경로를 확인합니다.
2. Nginx snippet의 정확한 GET·UUID 변경 경로에서 Basic 검사와 헤더 제거·재구성을 읽습니다.
3. DashboardParticipation 생성자의 키 파일 설정과 `verify`의 loopback·키·Origin 검사를 읽습니다.
4. 같은 클래스의 `overview/select/cancel`에서 기존 bean 위임과 실제 감사 주체를 확인합니다.
5. 새 Java·실제 Nginx 검증과 키 준비 도구를 읽습니다.

```mermaid
flowchart LR
  A[기존 Basic 인증 브라우저] --> B[Nginx의 제한된 모집 경로]
  B --> C[브라우저 헤더 제거]
  C --> D[서버 키와 Basic 사용자 전달]
  D --> E[loopback·키·Origin 확인]
  E --> F[기존 모집 조회·선정 거래]
  F --> G[no-store JSON 응답]
```

입력은 인증된 운영자의 조회 또는 기존 선정 JSON이고 출력은 기존 모집 응답입니다. 처리 성능·모델 품질 개선은 측정하거나 주장하지 않습니다. DB schema/migration 변경은 없습니다.

## 운영 준비와 남은 일

[서버 준비·복귀 절차](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/feat/S15P31E109-787-dashboard-basic-proxy/tools/admin_dashboard/handoff/S15P31E109-787/README.md)를 조율 세션에 인수했습니다. 운영 담당자가 서버에서 키 파일을 생성하고 두 환경 설정, 후보 JAR, Nginx snippet include를 준비한 뒤 `nginx -t`와 실제 수락을 확인해야 합니다. 키는 정적 자산·브라우저·로그·Git에 포함하지 않습니다. 기존 `prod-jwt`, loopback 바인딩과 네트워크 범위는 유지합니다.

정적 파일은 recruitment.js 하나만 현재 운영 snapshot에 교체합니다. 이미 배포된 새 작업지도를 옛 master로 덮지 않습니다. MR 기준은 origin/master이고 후보 JAR는 기존 운영 a2f8e2a677 소스에 새 클래스만 추가한 것으로 두 기준을 구분합니다. 전체 worktree를 만들지 않았고 기존 변경·다른 세션의 783 소스도 보존했습니다.

이 MR은 Draft이며 운영 배포·사람 리뷰·병합·Jira 완료는 이 세션에서 수행하지 않았습니다. 실제 운영의 Basic 조회·외부 우회 거부·기존 783 분석 흐름은 조율 세션이 반영 후 확인합니다. 실패 시 기존 JAR·정적 파일·Nginx 설정 백업으로 복귀하며 DB 복원은 필요하지 않습니다.

리뷰에서는 내부 키가 공개 JWT 대신 사용되지 않는지, Basic 사용자가 감사 기록에 정확히 남는지, 기존 운영 소스에 새 클래스만 더한 후보가 맞는지를 확인해 주세요.

## 조율 세션의 운영 반영 보고

2026-11-14 조율 세션이 기존 JAR·환경·Nginx·recruitment.js를 /root/robotable-787-backup-20261114-1115에 보존한 뒤 후보 JAR(SHA-256 6b98ceff73af4ef410d41ca0bd6fadd759d59e703f52582d22787ebf94a0756a)과 두 환경 설정·private 키·Nginx snippet·recruitment.js를 반영했다고 보고했습니다. 서비스 active, nginx -t/reload 성공, 비인증 모집 API 401·공개 내부 경로 404를 확인했습니다. 기존 Basic 인증 Chrome에서 모집 페이지를 새로 읽어 6행의 예약·연락처·영상/피드백·우수선정 표시와 권한 오류 없음도 확인했습니다.

이 내용은 조율 세션의 실제 운영 관측 보고이며 이 구현 세션이 재실행한 검증은 아닙니다. 실제 신청자 선정·취소는 수행하지 않았고 연락처 원문은 인수 자료에 남기지 않습니다. 사람 리뷰·병합은 미완료 상태로 유지합니다.

## 용어 설명

- 내부 프록시: 인증된 Nginx가 허용된 요청만 loopback 서버로 전달하는 경로입니다.
- Origin: 변경 요청을 시작한 사이트 주소로, 지정한 대시보드 주소와 정확히 같아야 합니다.
- overlay: 검증된 운영 소스에 이번 새 클래스만 추가한 후보 구성을 뜻합니다.
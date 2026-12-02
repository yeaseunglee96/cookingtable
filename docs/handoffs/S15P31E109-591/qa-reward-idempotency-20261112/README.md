# 리워드 제출 UUID 재시도 계약

`GET /api/app/v1/rewards/me`가 `submission_idempotency: "v1"`을 명시한 서버에서만 클라이언트가 고정 UUID를 보낼 수 있다. `POST /rewards/submissions`에 선택 필드 `submission_id`를 지정하면 `campaign_id`도 필수다. 구버전이 알 수 없는 JSON 필드를 무시할 수 있으므로 기능표시가 없거나 확인되지 않으면 이 계약의 재시도 안전성을 추정하지 않는다.

같은 UUID·소유자·기록·캠페인의 이미 저장된 제출은 `screened_out`을 포함해 기존 제출을 반환한다. 이는 최초 응답 바이트가 아니라 조회 시점의 현재 상태이며, 이미 저장된 `request_id`, `step_revision`, 판정 근거는 다시 계산하지 않는다. 기록이나 평가가 바뀐 뒤 새 판정을 원하면 새 UUID를 사용한다. 같은 UUID의 소유자·기록·캠페인이 다르거나 새 UUID로 이미 유효 제출이 있는 기록을 내면 상세 내용 없이 409다. ID 없는 기존 요청은 이전 동작을 유지한다.

보상 기능 비활성 우선순위와 삭제 기록의 410을 유지한다. 저장된 제출의 replay는 열린 캠페인 조회와 영상 서비스 조회보다 앞서므로 캠페인이 끝나거나 영상 서비스가 일시적으로 불통이어도 가능하다. DB에 행이 생성되기 전 오류는 이 계약이 결과를 기억하지 않는다. 새 시도 UUID를 휴대폰에 보존하고 불명확 결과를 처리하는 앱 연동은 별도 작업이다.

잠금은 UUID별 PostgreSQL transaction advisory lock → 기록 행 → 기존 함수의 사용자 행 순서다. 외부 영상 조회 중 기록 행 잠금은 잡지 않는다. 키 재조회와 기록 삭제 여부는 잠금 뒤 다시 확인한다. 기존 `reward.submit`은 ID만 보고 기존 state를 반환하므로 호출 전과 호출 후 소유자·기록·캠페인을 대조한다. 다른 경로의 PK 경쟁으로 23505가 나면 같은 트랜잭션에서 다시 SELECT하지 않고 409로 롤백한다. 일반 프로덕션 소스에서 직접 호출하는 지점은 `RewardApi` 하나이며, 테스트의 직접 SQL은 경합 검증에 사용한다. advisory lock을 따르지 않는 다른 외부 DB writer의 존재까지 보장하지 않는다.

2026-11-12 15:18~15:20 KST, Windows JDK 17.0.19와 로컬 임베디드 PostgreSQL, 로컬 HTTP 가짜 영상 서비스로 아래 명령을 실행했다. 전용 시험 2개, 기존 모집 보상 1개, 기존 동시성 16개가 모두 통과했다. 개별 시험 시간과 결과는 로그·환경 변수를 제외한 [결과 XML](results.xml)에 남겼다.

```powershell
$env:JAVA_HOME='C:/Users/SSAFY/tools/jdk-17.0.19+10'
$env:Path="$env:JAVA_HOME/bin;$env:Path"
Set-Location services/app-service
./mvnw.cmd -q '-Dtest=RewardIdempotencyIntegrationTest,RecruitmentRewardIntegrationTest,RewardConcurrencyTest' test
```

전용 HTTP 시험은 기능 표시, 캠페인 누락, 탈락 재시도, 다른 소유자·기록·캠페인 충돌, 동일 키 및 다른 기록 경합, 직접 SQL 선점, 트랜잭션 롤백 후 재시도, 캠페인 종료 후 재조회, 삭제 후 410, 키 없는 기존 동작, 승인 금액과 원장 행 수를 확인한다. 모집 전용 캠페인에서는 학습 동의가 꺼진 평가 기록과 영상 SHA를 일치시켜 제출하고, 새 판독 ID와 단계 버전을 기록에 반영한 뒤 같은 키로 재조회해 최초 제출의 `request_id`와 `step_revision`이 유지되는지 확인했다. 외부 요청은 로컬 가짜 서비스만 사용했다.

이전 작성 중 캠페인 필수 검사를 잘못된 메서드에 배치하여 컴파일이 실패했고 위치를 바로잡았다. 이후 시험 사용자 닉네임이 DB 길이 제약에 맞지 않아 시험 fixture가 실패해 수정했다. 위 결과는 두 수정과 기능 표시 및 모집 fixture를 모두 포함한 최종 재실행이다. 운영 서버 및 실제 클라이언트 연동은 검증하지 않았다. 운영 DB·배포·유료 호출과 지급 금액·조건·원장 산식 변경은 없다.

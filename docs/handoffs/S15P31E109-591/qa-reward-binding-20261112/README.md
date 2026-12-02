# 제출 원본 고정 계약 검증

`submission_idempotency: "v2"`를 명시한 서버에서 `submission_contract: "v2"`와 제출 UUID·캠페인·`expected_request_id`·양의 정수 `expected_step_revision`을 함께 보낸다. 기존 제출 키는 소유자·기록·캠페인과 저장된 최초 판독·버전까지 같을 때 현재 결과를 돌려준다. 처음 보는 키는 판독 또는 버전이 달라졌으면 409 `input_changed`이고 행을 만들지 않는다. 다른 소유자·기록·캠페인의 키는 상세 정보 없는 409 `submission_conflict`다. 누락·타입 오류·미지원 계약은 400이다. 기존 무키와 명시 계약 없는 v1 요청은 이전 동작이다.

서버는 UUID 잠금 뒤 기존 결과를 먼저 확인하고, 새 제출은 영상 조회 뒤 기록 행을 잠근다. 같은 잠금 안에서 삭제와 UUID·기존 제출을 재확인하고 최신 `step_revision`과 기대값을 비교한 뒤 그대로 `reward.submit`을 호출한다. `AppApi.postSteps`는 기록 행 잠금 후 revision을 생성하며, 기록의 request_id 갱신도 같은 기록 행의 UPDATE 잠금을 사용한다. 그러므로 앱의 정상 쓰기와 제출은 같은 기록 잠금으로 직렬화된다. DB의 비협조적인 직접 쓰기까지 일반화한 보장은 아니다. 지급 조건·계산·마이그레이션은 수정하지 않았다.

2026-11-12 15:57~16:01 KST Windows JDK 17.0.19, 임베디드 PostgreSQL과 로컬 가짜 영상 서비스에서 새 전용 1개, 기존 멱등 2개, 모집 1개, 동시성 16개 총 20개가 통과했다. [결과 XML](results.xml)은 시험 이름과 시간만 보존한다. 동일 서버 소스에서 기존 3개 클래스를 먼저 실행하고 삭제 후 410을 추가한 전용 시험을 별도 실행했다.

```powershell
$env:JAVA_HOME='C:/Users/SSAFY/tools/jdk-17.0.19+10'
$env:Path="$env:JAVA_HOME/bin;$env:Path"
Set-Location services/app-service
./mvnw.cmd -q '-Dtest=RewardIdempotencyIntegrationTest,RecruitmentRewardIntegrationTest,RewardConcurrencyTest' test
./mvnw.cmd -q '-Dtest=RewardSubmissionBindingIntegrationTest' test
```

전용 시험은 계약 표시, 필수 필드·잘못된 계약·문자열과 소수 타입 거절, 판독 또는 단계 변경, 영상 조회 중 각각의 변경 경합, 동일 키 동시 제출, 기존 원본 재조회·기대값 불일치·타인 키·종료 뒤 재조회·삭제 후 410을 확인한다. 기존 시험은 v1·무키, 롤백, 지급 상태와 동시성을 확인한다.

중간 회차에서 Jackson 2 `JsonNode`를 Jackson 3 서버에 잘못 사용해 숫자 필드 입력이 400 대신 500이 된 실패가 있었다. Jackson 3 타입으로 바로잡고 위 최종 시험을 모두 다시 실행했다. 실제 앱·서버 연결, 운영 배포 및 실기기는 이 회차 범위가 아니다.

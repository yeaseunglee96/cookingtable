# 평가 영상 서버 계약 검증

2026-11-12 KST, 임시 PostgreSQL 16.13과 로컬 가짜 request-service를 사용했다. 운영 데이터·배포·모델 또는 유료 호출은 없다. 상세 실행 건수는 [환경정보를 제외한 JUnit XML 요약](server-results.xml)에 남겼다.

`EvaluationMediaIntegrationTest` 최신 1/1 통과: 목적별 영상 분리, 소유권, 평가 매핑·학습 export 제외, 기존 배치·사본·동의 보존, 동일 잠금 경쟁, 정리 재시도 및 기록/계정 삭제. HTTP 평가 단계 저장은 미등록·타인·삭제 기록 거절, 기존 revision 충돌 409, GET의 confirm_mode/read_id 반환을 확인했다. 리워드 HTTP는 평가 매핑 없음·SHA 불일치·타 계정·삭제·캠페인 변경 거절 및 일치 시 in_review를 확인하고 base_points 100과 신청 직후 ledger 0을 비교했다.

기존 `RecruitmentRewardIntegrationTest` 1/1, `RecruitmentRewardUpgradeTest` 1/1, `RewardConcurrencyTest` 16/16은 V37 적용 상태에서 통과했다. 이는 최신 삭제 사전 확인 수정 전의 회귀 실행이며 SQL 정책·기존 행과 원장 보존을 확인한다. `VideoDeliveryIntegrationTest`는 10건 중 9통과·1건 건너뜀(기존 회귀 실행).

실행: `cd services/app-service` 후 Java 17.0.19에서 `./mvnw.cmd -q "-Dtest=EvaluationMediaIntegrationTest,RecruitmentRewardIntegrationTest,RecruitmentRewardUpgradeTest,RewardConcurrencyTest" test`, 이후 HTTP fixture 및 삭제 사전 확인 보강 후 `./mvnw.cmd -q "-Dtest=EvaluationMediaIntegrationTest" test`. 첫 HTTP fixture는 가짜 JSON의 잘못된 중괄호로 실패했고 수정 후 삭제된 보존 기록이 upload_required로 응답하는 결함을 발견해 삭제 확인을 앞당겼다. 이후 재시험 결과만 위의 최신 통과로 기록했다.

평가 단계 POST는 멱등 응답 API가 아니다. 같은 base_revision 재전송은 409이며, 클라이언트가 GET에서 revision·steps·confirm_mode·read_id를 대조해 응답 유실을 복구한다. 과거 선택 배치와 사본은 보존되며 복사가 등록과 경쟁할 수 있다. 앱 화면·계정 전환의 완결성은 별도 작업이다. Jira S15P31E109-591 댓글 326434에 발견 사항을 보존했다.

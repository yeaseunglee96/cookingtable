# 모집 평가 기록의 학습 전송 경계 검증

2026-11-12 KST, Windows Java 17.0.19, 임시 PostgreSQL 16.13과 가짜 로컬 request-service만 사용했다. 실제 운영·모델·유료 호출은 없다. [JUnit 결과 요약](training-guard-results.xml)은 실행 환경 속성과 로그를 제외했다.

`EvaluationMediaIntegrationTest` 1/1 통과: 평가 매핑의 GET records 캠페인 노출, 같은 기록 잠금에서 신규 학습 영상 등록 거절, 기존에 등록된 학습 영상 재확인과 사본 보존, 학습 등록이 기록 잠금에서 기다리는 동안 평가 매핑이 커밋되면 등록 거절을 확인했다. 기존 train=true는 바뀌지 않고 true 재기록은 거절되며 false 철회와 legacy true 기록은 허용됐다. 평가 및 기존 학습 영상의 정리 경계와 HTTP 소유권·리워드 관문도 기존 합성 사례로 확인했다.

같은 서버 소스의 `VideoDeliveryIntegrationTest`는 10건 중 9건 통과·1건 건너뜀, `RecruitmentRewardIntegrationTest`와 `RecruitmentRewardUpgradeTest`는 각각 1/1 통과했다. 사용 명령은 `./mvnw.cmd -q "-Dtest=EvaluationMediaIntegrationTest" test`, 이어서 `./mvnw.cmd -q "-Dtest=VideoDeliveryIntegrationTest,RecruitmentRewardIntegrationTest,RecruitmentRewardUpgradeTest" test`다.

기존 학습 영상의 이력·파일을 평가 등록만으로 삭제하지 않는다. 동의를 명시적으로 철회하면 기존 보호 규칙에 따라 정리될 수 있다. 현재 요청은 기록 잠금을 기준으로 직렬화하며, 이미 평가 등록 전에 선택된 과거 export 산출물은 보존한다. 앱의 복원·화면 통합 검증과 실제 운영 배포는 별도다.

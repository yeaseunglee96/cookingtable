# 기존 동의와 원장의 V36 이행 시험

2026-11-12 11:49~11:50 KST, Windows x64·JDK 17.0.19·임시 PostgreSQL 16.13에서 `services/app-service` 기준 `./mvnw.cmd -q '-Dtest=RecruitmentRewardUpgradeTest' test`가 통과했다. JAVA_HOME은 `C:/Users/SSAFY/tools/jdk-17.0.19+10`이다. 실제 운영 DB는 사용하지 않았다.

Flyway를 V35까지만 적용한 뒤 합성 사용자·기록·기존 train=true와 후기/영상 사용 철회 이력·캠페인·승인된 제출·포인트 원장을 생성했다. V36을 적용한 뒤 기존 캠페인의 basis가 `legacy_train`이며 캠페인 기존 필드, 학습 동의 행, 사용 선택 이력 행, 제출 행, 원장 행이 적용 전과 동일한지 비교했다. 완료된 지급, 모든 과거 버전이나 실제 운영 데이터의 이행을 검증한 것은 아니다. 운영 배포는 하지 않았다.

# QA-ROLE-001 · 검수 전용 비소유 DB 역할

[Jira S15P31E109-630](https://ssafy.atlassian.net/browse/S15P31E109-630) · 제한 범위 통과. 기존 기록 이관이며 새 시험을 실행하지 않았다.

## 사전 조건과 입력

별도 PostgreSQL 16.13에 V1~V30을 적용하고 비소유 로그인 역할 review_runtime으로 Flyway를 끈 Spring을 기동한다. 실행 날짜·시각·개별 코드 커밋·주체는 원본에서 미확인.

## 절차와 기대 결과

문서에 기록된 검수 테이블 권한만 주고 실제 HTTP 검수 시작·수락 및 CREATE TABLE을 시도한다. 기대는 시작·수락 201과 DDL 거절이다.

## 원래 실행과 실제 결과

기존 기록에서 위 결과와 ReviewLeastPrivilegeIntegrationTest 1개 통과를 보고한다. UPDATE 권한은 FOR UPDATE 잠금에 필요하지만 불변 trigger는 실제 UPDATE를 거절한다.

[고정 원본](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/ad515868fe7dad76449ff101a0e6683f33a2913c/docs/handoffs/S15P31E109-573/backend/least-privilege.md)

## 미검증과 재시험

검수 시작·수락만의 실험 권한이며 전체 앱 운영 GRANT 목록이 아니다. 운영 권한 변경·계정 생성·배포는 하지 않았다. 관련 SQL·권한 변경 시 별도 격리 역할로 재시험한다.

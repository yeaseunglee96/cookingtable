# QA-PROD-AUTH-001 · 운영 인증 DB 읽기 전용 버전·권한 관측

[Jira S15P31E109-618](https://ssafy.atlassian.net/browse/S15P31E109-618) · 기존 기록 이관. 이 세션에서 새 시험이나 운영 접속은 하지 않았다.

## 사전 조건과 입력

2026-11-11 23:59~11-12 00:01 KST 확인된 프로젝트 auth DB의 승인된 읽기 전용 메타데이터 및 공개 health. 실행 주체는 원본에서 미확인. 이 이관에서는 운영에 새 접속하지 않았다.

## 절차와 기대 결과

읽기 전용 트랜잭션으로 Flyway 이력·role 권한·연결 수를 조회하고 health를 별도로 확인한다. 개인 행·비밀은 조회하지 않으며 조회 후 rollback한다.

## 원래 실행과 실제 결과

V1~V3 성공·checksum 일치, V4/V5 이력 없음. auth role 연결 제한 10과 관측 10으로 추가 점검 접속이 거절됐다. 별도의 health는 200이었으며 연결 상태는 제한된 가시성으로 active/idle 구분 불가였다.

[고정 원본](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/bf3d7a7f5f4d51426a52e28719a0796089e80b2b/docs/handoffs/S15P31E109-573/backend/production-auth-observation.md)

## 미검증과 재시험

관측한 auth role은 해당 DB의 CREATE 권한을 갖고 auth_service 스키마와 조회한 5개 테이블의 소유자여서 runtime 최소 권한 상태로 볼 수 없었다. 관측 시점·대상에 한정하며 추가 연결 거절을 서비스 전체 장애로 단정하지 않는다. 실제 OAuth·메일 전달, 전체 데이터 무결성이나 운영 권한 변경은 검증하지 않았다. 변경 후 조회는 별도 승인 범위와 읽기 전용 절차를 따른다.

## 별도 운영 반영 후 공개 확인

2026-11-12 운영 auth는 V3에서 V5로 반영됐다. 08:04경 공개 health는 200과 database·signing_key OK였고 메일 기능은 enabled=false였다. 무인증 사용자·동의·검수 조회는 401이었다. [고정 운영 인수 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/a72d5ff952/docs/handoffs/S15P31E109-573/backend/production-deployment-20261112.md). 이 별도 HTTP 확인은 위 과거 권한·연결 수 관측을 갱신하지 않으며 실제 OAuth·로그인·메일 전달·인증된 검수나 권한 최소화를 입증하지 않는다.

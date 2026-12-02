# QA-ADMIN-PROXY-001 · 로컬 관리자 프록시 허용 범위

[Jira S15P31E109-624](https://ssafy.atlassian.net/browse/S15P31E109-624) · 제한 범위 통과. 기존 기록 이관이며 새 시험을 실행하지 않았다.

## 사전 조건과 입력

격리 로컬 프록시와 개발 API. 개별 실행 코드 버전·실행 주체 미확인.

## 절차와 기대 결과

허용 조회, 잘못된 Host, 외부 Origin 쓰기, 일괄 지급 및 범위 밖 API를 각각 요청한다. 기대는 허용 조회 200, 잘못된 Host·외부 Origin 쓰기 403, 일괄 지급·범위 밖 API 404다.

## 원래 실행과 실제 결과

2026-11-11 12:26 KST 최종 통합 기록에서 위 HTTP 상태를 확인했다.

[고정 원본](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/a6e43fb711fd901521c36af0e554be4dc7db0dfc/tools/admin_dashboard/operations/README.md)

## 미검증과 재시험

로컬 프록시의 제한된 요청 시험이며 운영 네트워크·실제 관리자 권한·실제 지급을 검증하지 않는다. 허용 경로나 Host·Origin 검증 변경 시 격리 재시험한다.

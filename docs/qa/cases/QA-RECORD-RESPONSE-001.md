# QA-RECORD-RESPONSE-001 · 기록 수정 응답 유실과 재시도

[Jira S15P31E109-634](https://ssafy.atlassian.net/browse/S15P31E109-634) · 제한 범위 통과. 기존 기록 이관이며 새 시험을 실행하지 않았다. 검수 이벤트 [589](https://ssafy.atlassian.net/browse/S15P31E109-589)와 다른 기록 PUT 경로다.

## 사전 조건과 입력

자체 인증 checkout `38fdefdeacc5d98c4679e33478fac38331e6d78f`, 격리 인증·앱 PostgreSQL 16, 시험 계정과 Edge·Playwright. 정확 시각·실행 주체는 미확인이다.

## 절차와 기대 결과

기록 수정 PUT이 서버에서 성공한 직후 브라우저 응답만 차단한다. 서버를 재조회하고 같은 쓰기를 재시도한 뒤 기록 수와 점수를 대조한다. 기대는 서버 변경을 확인할 수 있고 재시도가 중복 기록·점수를 만들지 않는 것이다.

## 원래 실행과 실제 결과

2026-11-11 기록에서 서버 PUT 200 뒤 브라우저는 network-error를 표시했고 서버 재조회는 변경 내용을 반환했다. 동일 쓰기 재시도 후 기록 3개·540점이 유지됐다. [고정 원본](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/fcf21b8925254535ce2a5bc50c0faf8e72dd82df/apps/cooking_app/docs/qa/20261111-fold/direct-auth-results.md)과 `evidence/direct-auth/response-loss-results.json`.

## 미검증과 재시험

운영 서버·실기기 및 모든 네트워크 장애의 결과가 아니다. 기록 저장·재시도·점수 반영 변경 시 새 격리 DB와 시험 계정으로 재시험한다.

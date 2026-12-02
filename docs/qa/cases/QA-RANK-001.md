# QA-RANK-001 · 기록장과 주간 순위의 기준 일치

[Jira S15P31E109-627](https://ssafy.atlassian.net/browse/S15P31E109-627) · 기존 관찰과 수정 후 제한 범위 재검증 이관. 새 시험은 실행하지 않았다.

## 사전 조건과 입력

격리 자체 인증 서버·앱 DB, 시험 계정 A와 Edge 화면. 초기 인증 checkout 38fdefdeacc5d98c4679e33478fac38331e6d78f; 수정 후에는 관련 수정 파일을 적용한 임시 소스. 정확 시각·실행 주체 미확인.

## 절차와 기대 결과

같은 계정의 기록장과 주간 랭킹을 비교한다. 기대는 동일한 주간 순위 기준이며 서버 조회 실패 때 임의 예시 순위를 보여주지 않는 것이다.

## 원래 실행과 실제 결과

2026-11-11 초기 시험은 기록장 4위와 서버 랭킹 1위를 관찰했다. 수정 후 기존 A 계정 기록장과 서버 랭킹은 1위로 일치했다. 총 점수 540과 주간 490의 차이 자체를 오류로 보지 않는다.

[초기 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/fcf21b8925254535ce2a5bc50c0faf8e72dd82df/apps/cooking_app/docs/qa/20261111-fold/README.md) · [수정 후 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/fcf21b8925254535ce2a5bc50c0faf8e72dd82df/apps/cooking_app/docs/qa/20261111-fold/fix-results.md)

## 미검증과 재시험

실기기·운영 순위는 미검증이다. 주간 분모·서버 조회·오프라인 안내 변경 시 격리 계정으로 재시험한다.

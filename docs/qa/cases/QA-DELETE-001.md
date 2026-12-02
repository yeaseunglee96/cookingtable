# QA-DELETE-001 · 기기 기록 삭제 취소와 확정

[Jira S15P31E109-613](https://ssafy.atlassian.net/browse/S15P31E109-613) · 제한 범위 통과. 기존 기록 이관이며 새 시험은 실행하지 않았다.

## 사전 조건과 입력

격리 Edge, API 차단, 이 시험이 만든 합성 기기 기록. 개별 코드 버전·정확 시각·실행 주체 미확인.

## 절차와 기대 결과

삭제 확인창을 닫고 기록 보존을 확인한다. 다시 열어 삭제하고 기록장 수를 확인한다. 취소하면 유지되고 확정하면 0개가 되어야 한다.

## 원래 실행과 실제 결과

2026-11-11 기록에 취소 후 유지 및 확정 후 0개가 기록됐다. 삭제 후 기기 점수 220점이 남은 것도 관찰했다.

[고정 원본](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/2d4d32f14b75afbfb0bb4d0a0690831e381a2a7e/docs/handoffs/S15P31E109-574/evidence/delete-local.json) · [진행 점검표](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/2d4d32f14b75afbfb0bb4d0a0690831e381a2a7e/docs/handoffs/S15P31E109-574/qa-matrix.md)

## 미검증과 재시험

서버 기록 삭제나 리워드 지급 정책 적합성의 결론이 아니다. 기기 삭제·확인창 동작 변경 시 격리 기록으로 재시험한다.

# QA-API-ERROR-001 · 잘못된 구간과 이벤트 참조 거절

[Jira S15P31E109-632](https://ssafy.atlassian.net/browse/S15P31E109-632) · 제한 범위 통과. 기존 기록 이관이며 새 시험을 실행하지 않았다.

## 사전 조건과 입력

2026-11-11 격리 PostgreSQL과 loopback HTTP, 합성 owner·서로 다른 두 read·검수. 정확 시각·개별 실행 커밋·주체는 미확인.

## 절차와 기대 결과

0길이·역순·범위 초과 시간/프레임 구간과 요청 전 임의 재라벨, 다른 세션 수정본으로 완료를 시도한다. 기대는 422 및 새 이벤트 없음이다. 동일 ID 수락 재시도와 계정 삭제 후 재요청도 확인한다.

## 원래 실행과 실제 결과

기존 기록에서 잘못된 입력은 422·이벤트 미생성, 동일 ID 수락은 201→200·이벤트 1건이었다. 계정 삭제 후 같은 요청은 401, 같은 owner 새 계정으로 옛 세션은 404였다. ReviewHumanErrorIntegrationTest 1개가 통과했다.

[고정 원본](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/ad515868fe7dad76449ff101a0e6683f33a2913c/docs/handoffs/S15P31E109-573/backend/human-error-qa.md)

## 미검증과 재시험

실제 사용자·운영 환경과 모든 순서 오류를 포괄하지 않는다. 과거 revision이라는 이유만으로 거부하는 계약은 아니다. 구간·이벤트·삭제 경계 변경 시 격리 재시험한다.

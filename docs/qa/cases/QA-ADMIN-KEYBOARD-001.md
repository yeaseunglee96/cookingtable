# QA-ADMIN-KEYBOARD-001 · 관리자 대화상자 키보드 이동

[Jira S15P31E109-623](https://ssafy.atlassian.net/browse/S15P31E109-623) · 제한 범위 통과. 기존 기록 이관이며 새 시험을 실행하지 않았다.

## 사전 조건과 입력

격리 브라우저와 관리자 화면의 합성 데이터. 개별 실행 코드 버전·실행 주체 미확인.

## 절차와 기대 결과

대화상자를 열어 Tab과 Shift+Tab으로 이동하고 Escape를 누른다. 포커스는 대화상자 안에서 순환하고 닫으면 열기 버튼으로 돌아가야 한다.

## 원래 실행과 실제 결과

2026-11-11 12:26 KST 최종 통합 기록에서 포커스 순환과 Escape 후 원래 버튼 복귀를 확인했다.

[고정 원본](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/a6e43fb711fd901521c36af0e554be4dc7db0dfc/tools/admin_dashboard/operations/README.md)

## 미검증과 재시험

실물 기기와 스크린리더 동작은 미검증이다. 대화상자·포커스 처리 변경 시 키보드로 재시험한다.

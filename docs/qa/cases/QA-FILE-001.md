# QA-FILE-001 · 잘못된 영상 파일 선택 안내

[Jira S15P31E109-611](https://ssafy.atlassian.net/browse/S15P31E109-611) · 제한 범위 통과. 기존 기록 이관이며 새 시험은 실행하지 않았다.

## 사전 조건과 입력

격리 Edge 360 CSS px, JSON 파일과 텍스트를 MP4 확장자로 위장한 파일. 개별 코드 버전·정확 시각·실행 주체 미확인.

## 절차와 기대 결과

두 파일을 각각 선택하고 0.2·1·3초에 화면을 관찰한다. JSON은 형식 오류, 위장 MP4는 열 수 없는 영상 안내를 표시하고 홈에 머물러야 한다.

## 원래 실행과 실제 결과

2026-11-11 기록에서 각 안내와 홈 유지를 확인했다. 최초 5초 뒤 관측은 일시 안내를 놓쳤고 짧은 간격으로 재실행했다.

[고정 원본](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/2d4d32f14b75afbfb0bb4d0a0690831e381a2a7e/docs/handoffs/S15P31E109-574/evidence/file-validation.json) · [진행 점검표](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/2d4d32f14b75afbfb0bb4d0a0690831e381a2a7e/docs/handoffs/S15P31E109-574/qa-matrix.md)

## 미검증과 재시험

Playwright 선택이며 OS 선택기 취소·실기기 카메라·다른 코덱 검증이 아니다. 파일 검증과 안내 시간 변경 시 재시험한다.

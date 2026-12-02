# QA-MANUAL-002 · 오프라인 수동 분할과 기기 저장

[Jira S15P31E109-612](https://ssafy.atlassian.net/browse/S15P31E109-612) · 제한 범위 통과. 기존 기록 이관이며 새 시험은 실행하지 않았다.

## 사전 조건과 입력

격리 Edge, API 차단, SHA-256 `242064c821d55c83eb5adabec31e4ed03dc2c95c9f5c2afe31d86238bd0a244e`의 31초 합성 패턴 영상. 개별 코드 버전·정확 시각·실행 주체 미확인.

## 절차와 기대 결과

영상을 선택하고 판독 불가 안내 후 수동 분할과 이름 편집을 한다. 학습 동의 없이 기기에 저장하고 블로그 미리보기를 연다. 입력된 2단계와 촬영 길이 표시가 보여야 한다.

## 원래 실행과 실제 결과

2026-11-11 기록에서 2단계와 촬영 영상 0:31, 실제 조리 시간과 다를 수 있다는 안내를 관찰했다.

[고정 원본](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/2d4d32f14b75afbfb0bb4d0a0690831e381a2a7e/docs/handoffs/S15P31E109-574/evidence/manual-flow.json) · [진행 점검표](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/2d4d32f14b75afbfb0bb4d0a0690831e381a2a7e/docs/handoffs/S15P31E109-574/qa-matrix.md)

## 미검증과 재시험

합성 영상은 실제 요리가 아니다. AI 판독·서버 저장·외부 게시 성공을 뜻하지 않는다. 수동 분할·기기 저장·공유 문구 변경 시 새 격리 fixture로 재시험한다.

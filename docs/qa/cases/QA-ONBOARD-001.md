# QA-ONBOARD-001 · 첫 시작 버튼의 화면 전환

[Jira S15P31E109-628](https://ssafy.atlassian.net/browse/S15P31E109-628) · 기존 관찰과 수정 후 제한 범위 재검증 이관. 새 시험은 실행하지 않았다.

## 사전 조건과 입력

격리 Edge, 416×657·816×616·616×816 CSS px. 수정 시험은 인증 기준 38fdefdeac에 관련 수정 파일을 적용한 임시 소스. 정확 시각·실행 주체 미확인.

## 절차와 기대 결과

설명 화면의 다음·시작하기를 각 한 번 누른다. 기대는 다음 설명과 로그인 화면으로 진행하는 것이다.

## 원래 실행과 실제 결과

2026-11-11 초기 펼침 가로 시험에서 자동 클릭 한 번으로 전환되지 않았고 재클릭 후 진행했다. 자동화 타이밍과 실제 터치 문제는 구별되지 않았다. 수정 후 세 크기에서 각 버튼 한 번으로 전환을 관측했다.

[초기 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/fcf21b8925254535ce2a5bc50c0faf8e72dd82df/apps/cooking_app/docs/qa/20261111-fold/README.md) · [수정 후 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/fcf21b8925254535ce2a5bc50c0faf8e72dd82df/apps/cooking_app/docs/qa/20261111-fold/fix-results.md)

## 미검증과 재시험

물리 기기의 터치·접힘은 미검증이다. 전환·중복 클릭 제한 변경 시 같은 화면 조건으로 재시험한다.

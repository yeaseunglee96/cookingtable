# QA-SEARCH-001 · 긴 검색과 필터 빈 상태

[Jira S15P31E109-629](https://ssafy.atlassian.net/browse/S15P31E109-629) · 기존 관찰과 수정 후 제한 범위 재검증 이관. 새 시험은 실행하지 않았다.

## 사전 조건과 입력

격리 Edge, 416×657·816×616·616×816 CSS px, 500자 반복 검색어와 고기 영상 fixture. 수정 시험은 인증 기준 38fdefdeac에 관련 수정 파일을 적용한 임시 소스. 정확 시각·실행 주체 미확인.

## 절차와 기대 결과

긴 검색어를 넣고 고기 필터를 선택한다. 기대는 긴 안내가 잘리지 않고 실제 영상이 있는 필터에 빈 상태 문구가 나타나지 않는 것이다.

## 원래 실행과 실제 결과

2026-11-11 초기 기록은 긴 검색 안내 좌우 잘림과 고기 영상이 있는데 없다고 표시한 문제를 발견했다. 수정 후 세 화면 크기에서 긴 검색과 필터를 재검증했다.

[초기 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/fcf21b8925254535ce2a5bc50c0faf8e72dd82df/apps/cooking_app/docs/qa/20261111-fold/README.md) · [수정 후 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/fcf21b8925254535ce2a5bc50c0faf8e72dd82df/apps/cooking_app/docs/qa/20261111-fold/fix-results.md)

## 미검증과 재시험

화면 크기 모사이며 실기기·스크린리더 결과가 아니다. 검색·빈 상태 판단 변경 시 같은 긴 입력과 있는·없는 결과를 따로 재시험한다.

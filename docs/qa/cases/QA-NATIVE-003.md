# QA-NATIVE-003 · Android 큰 글씨의 단계 이름

[Jira S15P31E109-602](https://ssafy.atlassian.net/browse/S15P31E109-602) · 상태: **기존 실패 수정 후 제한 범위 재검증**. 기존 증거와 계획의 이관이며 이 세션에서 새 시험을 실행하지 않았다.

## 사전 조건과 절차

API36 x86_64 에뮬레이터 1080×2340, density 480, 네트워크 차단과 31초 합성 영상의 수정된 비샘플 수동 초안을 준비한다. Android 시스템 글꼴 배율을 2.0으로 바꾸고 단계 이름까지 스크롤한다. 이름 전체를 읽을 수 있고 선택 표시·수정 조작이 겹치지 않으며 기존 수정과 미확인 상태가 보존되는 것이 기대 결과다. 실행 주체는 원본에서 미확인이다.

## 기존 실패와 후속 계획

2026-11-11 23:56 KST에 코드 `a37b77131e00131c8f8c9bceb8938d49a359ee0e`에서 단계 이름이 한 줄 말줄임되어 행에서 전체 문자열을 읽지 못했다. 스크롤 접근은 가능했으며 편집 진입 불가능으로 판정하지 않았다. 같은 회차에서 1.3배는 activity 재생성 후 수정 초안과 0/1 미확인 상태를 유지했다. [기존 관측](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/3bdee899a999741e7c3d5e9b9e45007597c10622/docs/handoffs/S15P31E109-573/coordination/native-qa/font-and-landscape-before-final.json).

수정 코드 `f2b308a4b657ca58013112162b7af7d8342fc0bb`, APK SHA-256 `fdb391c4d6ba7766b337cbaec0eac8845ef4fae7464b553f1e42bdc8c19aed28`에 대한 [재시험 계획](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/3bdee899a999741e7c3d5e9b9e45007597c10622/docs/handoffs/S15P31E109-573/coordination/native-qa/f2b-final-plan.json)은 2026-11-12 00:13 KST 작성 시 결과를 미실행으로 기록한다. 설치 성공만으로 재시험 통과를 뜻하지 않는다.

## 수정 후 별도 재시험

2026-11-12 00:17 KST, 코드 `f2b308a4b657ca58013112162b7af7d8342fc0bb`와 APK SHA-256 `fdb391c4d6ba7766b337cbaec0eac8845ef4fae7464b553f1e42bdc8c19aed28`을 Android API36 x86_64 에뮬레이터 1080×2340 density 480에서 사용했다. 기존 오프라인 초안을 유지 설치한 뒤 시스템 글꼴 2.0에서 `단계 1_RESTORE` 전체가 두 줄로 나타났고 0/1 미확인과 미선택 표시가 유지됐다. 수정 단어도 줄바꿈됐지만 겹침은 관찰되지 않았다. 실행 주체는 원본에서 미확인이다. [별도 재시험 결과](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/2d4d32f14b75afbfb0bb4d0a0690831e381a2a7e/docs/handoffs/S15P31E109-573/coordination/native-qa/f2b-final-results.json).

같은 회차의 수동 준비 화면은 관련 문구가 통과했지만 앞의 촬영 완료 화면에서 근거 없는 약 5초와 정확도 문구가 남은 별도 결함을 발견했다. 그 후속 수정의 native 재검증은 이 결과에 포함되지 않는다.

## 통합 후보의 별도 추가 관찰

2026-11-12 08:37 KST, 소스 `764eec324c`의 시험용 x86_64 APK를 API36 AVD 1080×2340 density 480, font_scale 2.0의 합성 초안에서 확인했다. 실제 입력된 긴 이름의 마지막 `G_UNTIL`, 시간·수정 상태와 맞아요 영역에 스크롤로 도달했고 미확인 0/1이 유지됐다. 요청한 전체 문자열이 입력됐다고 가정하지 않으며 나머지 누락 원인은 미확정이다. 부팅 중 System UI 응답 없음은 기다리기 후 복구했고 UI 덤프 idle 실패는 스크린샷으로 기록했다. 글꼴 1.0 복원 및 시험 에뮬레이터 종료를 보고했다. [고정 결과와 화면 근거](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/d1578f803b389d64b74b83830b4c616e4fe114a7/docs/handoffs/S15P31E109-573/coordination/native-qa/602-final.md) · [Jira 결과](https://ssafy.atlassian.net/browse/S15P31E109-602?focusedCommentId=325402).

## 미검증과 재시험

물리 Fold8·One UI·힌지 이벤트, 한글 장문 입력과 모든 편집 버튼·키보드 조합 및 전체 앱 화면은 미검증이다. 글꼴·배치 변경이나 새 APK에서 같은 절차를 별도 회차로 재시험한다.

# QA-UNDO-001 · 단계 이름 되돌리기와 미확인 상태

[Jira S15P31E109-610](https://ssafy.atlassian.net/browse/S15P31E109-610) · 상태: **제한 범위 통과**. 기존 기록 이관이며 이 세션에서 새 시험을 실행하지 않았다.

## 사전 조건과 절차

Android API36 x86_64 에뮬레이터 1080×2340 density 480, 합성 비샘플 오프라인 초안, 글꼴 배율 1.0. 코드 `f2b308a4b657ca58013112162b7af7d8342fc0bb`, APK SHA-256 `fdb391c4d6ba7766b337cbaec0eac8845ef4fae7464b553f1e42bdc8c19aed28`. 이름 편집 패널을 열어 `단계 1_RESTORE`에 `_UNDO`를 추가하고 이름만 되돌리기를 누른다. 패널을 열 때의 이름으로 복원되고 0/1 미확인 상태가 유지되어야 한다.

## 원래 결과

2026-11-12 00:17 KST 기록에서 이름이 `단계 1_RESTORE`로 돌아가고 미확인이 유지됐다. [고정 원본과 캡처 목록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/2d4d32f14b75afbfb0bb4d0a0690831e381a2a7e/docs/handoffs/S15P31E109-573/coordination/native-qa/f2b-final-results.json). 실행 주체는 원본에서 미확인이다.

## 미검증과 재시험

되돌리기는 이름만 대상이며 구간·다른 단계·서버 이력을 되돌린다는 뜻이 아니다. 물리 기기와 서버 이력 무변경은 이 native 실행에서 검증하지 않았다. 편집·상태 보존 동작 또는 새 APK에서 같은 사전 조건으로 재시험한다.

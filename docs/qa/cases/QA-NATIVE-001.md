# QA-NATIVE-001 · Android 단계 편집 키보드

[Jira S15P31E109-576](https://ssafy.atlassian.net/browse/S15P31E109-576) · 관련 구현 [574](https://ssafy.atlassian.net/browse/S15P31E109-574) · 상태: **실패 수정 후 제한 범위 재검증**. 이 문서는 2026-11-11의 기존 증거 이관이며 새 시험이 아니다.

## 사전 조건과 절차

Windows WHPX에서 Android API 36 `google_apis` x86_64 에뮬레이터 37.2.13, RAM 2048 MiB, density 480을 사용한다. 시험 서명 APK를 설치하고 공개 청경채 볶음 216초 샘플과 미리 준비된 7단계를 연다. 새 모델 호출이나 운영 계정 저장은 없다. 샘플 단계 편집에서 첫 입력란에 `_QA`를 붙이고 키보드를 닫는다. 기본 1080×2340 및 1248×1972, 1848×2448 크기에서 입력란을 관찰한다.

기대 결과는 키보드가 입력란을 가리지 않고 닫힌 뒤 영상과 하단 고정 버튼이 돌아오는 것이다. 원본은 화면 크기별 입력란 노출을 기록하고 기본 크기에서 닫은 뒤 복원을 기록한다. 모든 크기에서 복원을 확인했다고 확장하지 않는다.

## 원래 실행과 결과

- **실패**: 2026-11-11 22:58:55 KST, 코드 `1f88b7f3a07fb82c74674bb2cf98e715be3da5e8`, APK SHA-256 `77829013896f8f2e96a72a5ded589054201752cc42c87dd76e6dd7daaa50d702`. 입력란이 키보드에 완전히 가려졌다. [원본 결과](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/7f2d1735ef1cca0d951de86d63b2baae215abb4b/docs/handoffs/S15P31E109-573/coordination/native-qa/results-before-keyboard-fix.json), [화면](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/7f2d1735ef1cca0d951de86d63b2baae215abb4b/docs/handoffs/S15P31E109-573/coordination/native-qa/14-edit-keyboard.png).
- **수정 후 관찰**: 2026-11-11 23:18 KST, 코드 `a37b77131e00131c8f8c9bceb8938d49a359ee0e`, APK SHA-256 `2e7d30422c8d0923071ebd2832d90c0dec5bb88dfd6f56d120f374b90d5d2bae`. 세 크기에서 입력란이 키보드 위에 보였고 기본 크기에서 `_QA` 제거 및 키보드 닫기 후 영상과 버튼이 복원됐다. [원본 결과와 화면 목록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/7f2d1735ef1cca0d951de86d63b2baae215abb4b/docs/handoffs/S15P31E109-573/coordination/native-qa/results-after-keyboard-fix.json).

두 회차의 실행 주체는 원본 JSON에서 확인되지 않아 미확인으로 둔다. System UI 대기 대화상자와 자동 조작 중 오입력 및 일부 XML 실패는 원본에 남아 있으며 앱 결함으로 단정하지 않는다. 전환 중 캡처가 아닌 안정화된 32·35번 화면을 판정에 사용했다.

## 범위와 재시험

화면 크기 변경은 물리 Galaxy Fold8의 힌지·One UI·접힘 이벤트가 아니며 iPhone, 스크린리더, 실사용자 영상·운영 로그인은 미검증이다. 전체 디스플레이의 dp 근사치와 시스템 바를 제외한 앱 영역은 다르다. 새 APK나 키보드·레이아웃 변경 시 동일 조건에서 재시험하고 물리 기기 관찰은 별도 회차로 남긴다. 원본 기록에서 정확한 실행 주체와 샘플 파일 식별을 확인하면 보충한다.

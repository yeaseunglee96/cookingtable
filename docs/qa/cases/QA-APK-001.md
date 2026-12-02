# QA-APK-001 · ARM64 APK 16KB 정적 호환성

[Jira S15P31E109-617](https://ssafy.atlassian.net/browse/S15P31E109-617) · 기존 기록 이관. 이 세션에서 새 시험이나 운영 접속은 하지 않았다.

## 사전 조건과 입력

시험 APK `4d2d20528c` SHA-256 `570b2db12a062f1e0df0937c5f916e1deae78a9b9de5258c7aaae75a56992c47`와 후속 675 APK SHA-256 `7d432b9841313936b11dcd2fdc86a2211f8542f53f76eb711408f641b4864ff1`. 정적 도구 실행의 정확 시각·주체는 미확인.

## 절차와 기대 결과

서명과 ABI를 확인하고 `zipalign -c -P 16 -v 4`, ELF LOAD 정렬을 검사한다. 같은 APK 해시에서 ZIP 정렬과 각 라이브러리 LOAD 정렬이 유효해야 한다.

## 원래 실행과 실제 결과

2026-11-11 기록의 4d2 APK는 arm64-v8a·debug v2 서명, 29개 라이브러리·87개 LOAD의 16KB 정렬을 확인했다. 후속 675의 [별도 정적 JSON](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/bf3d7a7f5f4d51426a52e28719a0796089e80b2b/docs/handoffs/S15P31E109-573/coordination/apk-675-static.json)은 29개·87개와 정렬 오류 0을 기록한다. 해시가 다른 두 산출물을 구분한다.

[고정 원본](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/bf3d7a7f5f4d51426a52e28719a0796089e80b2b/docs/handoffs/S15P31E109-573/backend/apk-arm64-compatibility.md)

## 4b9 ARM64 설치 후보의 별도 정적 검사

2026-11-12 01:18:03 KST 기록의 코드 `4b9e4838c3a5a76fd2976e466761ce1e7f52eb29`, ARM64 APK SHA-256 `8e6c3437e72d26809e6b814d9231ad70a6a0b9c4b6e8106825773d5fe3712dc3`, 112,447,748바이트는 바탕화면 복사본 해시와 일치했다. Gradle 로그는 성공이며 wrapper 감시 exit_code는 null이다. debug 시험 서명 검증, ZIP 16KB 정렬 종료 0, 29개 라이브러리·87개 LOAD의 정적 정렬 오류 0이 기록됐다. 실행 주체는 원본에서 미확인이다. [정적 검사](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/b97738a209a6a8f637cb96d7717b6ce683d66811/docs/handoffs/S15P31E109-573/coordination/apk-4b9-static.json) · [빌드·복사 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/b97738a209a6a8f637cb96d7717b6ce683d66811/docs/handoffs/S15P31E109-573/coordination/apk-desktop-20261112.json). x86 실행 관찰을 ARM64 실행으로 확대하지 않는다.

## 미검증과 재시험

정적 호환성은 실제 ARM64·16KB 기기 설치나 실행의 증거가 아니다. 새 APK는 각자의 해시·서명·정렬과 실제 기기 실행을 따로 확인한다.

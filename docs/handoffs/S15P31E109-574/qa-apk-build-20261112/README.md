# 로컬 APK 빌드 준비 및 검증

## 현재 인수 상태 (2026-11-12 11:57 KST 이후)

`6bcaee92` 소스 참고 APK와 `764eec32` 이전 소스 재현 참고 APK의 로컬 빌드가 완료됐다. 두 파일 모두 Debug 서명 확인과 16KB zipalign 검사를 통과했으며, 원본 764 APK가 없어 바이트 동일성은 확인하지 못했다. 두 참고본은 최신 V37 모집 흐름을 포함한 최종 후보가 아니며, 실제 기기 설치·동작은 검증하지 않았다. 전용 Docker 컨테이너는 중지했으며 APK와 빌드 캐시는 보존했다.

## 준비 당시 기록 (11:19 KST)

2026-11-12 11:19 KST, Windows x64·Docker Desktop 29.6.2 Linux x86_64. `apps/cooking_app/tools/build-apk.sh`를 사용한다. 기준 이미지는 `eclipse-temurin:17-jdk`의 SHA-256 `09dc814ed22437baa141650fbc1420585609436d701e9bae21ce19a42086e9a9`. `robotable-apk-20261112` 컨테이너는 이 작업 전용이다. 기존 DB 컨테이너는 건드리지 않았다. 빌드 입력은 사용자 지정 커밋의 추적 파일로 별도 복사하며 비공개 환경 파일·키·기존 node_modules를 넣지 않는다. 11:19 KST 준비 당시에는 지정 커밋과 APK가 아직 없었다.

앱의 `src/lib/feed.ts`가 정적 require하는 내장 영상 9개만 LFS 복원했다. 포인터 크기 합계 57,645,563 bytes이며 각 파일의 SHA-256과 크기가 포인터와 일치한다. 상세는 `lfs-mp4.json`. 17개 이미지의 복원 증거는 `docs/handoffs/S15P31E109-597/qa-pretendard-20261112/lfs-images.json`이다. 영상 원본 전체를 받지 않았다.

11:19 KST 당시 스크립트의 초기 SDK 설치를 전용 컨테이너에서 진행했다. Windows 체크아웃의 CRLF를 그대로 bash에 주입한 첫 준비 시도는 `set: -\r: invalid option`이 발생했다. 전용 컨테이너를 중지·재시작하고 명령 스트림의 CR만 제거해 다시 실행했다. 원본 스크립트는 수정하지 않았다. 그 시점에는 APK 생성·해시·실기기 설치가 아직 검증되지 않았다. 사용자 원본 764 APK는 미발견이며 새 빌드는 현재 소스 기반의 별도 후보이다.

11:27 KST 이후 사용자 변경으로 commit `6bcaee92a9c7b6763de3f2384777cfef52a98870`은 앱 안 동의 흐름이 포함된 **참고 빌드**다. 최종 제공·배포 후보가 아니다. 새 최종 빌드는 조율 담당자의 후속 커밋 지정 뒤 별도 격리 입력으로 진행한다. 11:27 KST 당시 참고 빌드는 실행 중이었으며, 이후 결과는 아래에 기록했다.

## 참고 빌드 6bcaee92 결과 (최종 제공 금지)

2026-11-12 11:24~11:43 KST, 격리 스냅샷 197개 추적 파일과 LFS 26개를 SHA-256 대조했다(`snapshot-check.json`, `snapshot-assets.json`). 준비된 도구에서 기존 스크립트의 빌드 부분을 실행했다. 초기 실행의 PowerShell PATH 확장 오류는 컴파일 시작 전에 종료했으며 리터럴 셸 입력으로 고쳤다. `npm ci` 578개, Expo prebuild 및 arm64 release가 종료 0이었다. Expo prebuild는 `expo-system-ui` 미설치 알림을 출력했고, Kotlin plugin 2.2.10과 catalog 2.2.0 차이를 알렸다. 앱 JS 1,632개 모듈·73개 자산을 번들했다.

산출물 `apps/cooking_app/dist-native/apk-20261112/output/reference-6bcaee92.apk`, 104,952,478 bytes, SHA-256 `b28ca42c332ed546b85a8ae44aa138f6f3c9fd032620e347a317454536b2da78`. 이 파일은 이전 앱 내 동의 흐름을 포함하므로 참고용이며 사용자 제공·배포 금지. `apksigner` v2 서명 확인, 디버그 인증서 SHA-256 `fac61745dc0903786fb9ede62a962b399f7348f0bb6f899b8332667591033b9c`(`reference-6bca-signature.txt`). `aapt`는 `com.robotable.cooking`, versionCode 1, versionName 0.4.0, minSdk 24, targetSdk 36, compileSdk 37을 보고했다(`reference-6bca-badging.txt`). `zipalign -c -P 16 4` 종료 0. JDK Temurin 17.0.21, Node 24.11.1, Gradle 9.4.1, NDK 27.1.12297006, build-tools 37.0.0. `adb devices -l`에 기기가 없어 설치·실행은 검증하지 않았다. 원본 764 APK와 해시 일치 여부는 원본 부재로 확인할 수 없다.

## 이전 소스 764eec32 참고 빌드

11:45 KST부터 commit `764eec324cc29211de5f905252b022330b559362`의 격리 스냅샷으로 순차 실행했다. 185개 추적 파일과 LFS 26개가 커밋 아카이브/OID와 일치한다(`snapshot-764-check.json`, `snapshot-764-assets.json`). 기존 `/w`는 보존하고 새 `/w`에서 빌드하며 스크립트 입력의 `/src` 경로만 `/src/.candidate764`로 지정했다. 원본 APK와 동일 바이트라고 주장할 근거는 없다.

764eec32 이전 소스 재현 참고본은 11:57 KST에 성공했다. APK `apps/cooking_app/dist-native/apk-20261112/output/reference-764eec32.apk`, 102,559,970 bytes, SHA-256 `29b31fddf456290bda6add96bb0a9dd9e667b0e9371bc1bc8df10b12a4b6e034`. 기존 도구·캐시를 사용한 새 빌드이며 원본 764 APK가 없어 동일성을 비교할 수 없다. `apksigner` v2와 `zipalign -c -P 16 4` 통과, Debug 인증서 SHA-256 `fac61745dc0903786fb9ede62a962b399f7348f0bb6f899b8332667591033b9c`; `aapt` package·versionCode·versionName·SDK는 위 참고 빌드와 같다. 출력은 `reference-764-signature.txt`, `reference-764-badging.txt`. 실제 기기 설치·동작은 미검증이다. 새 사용자 모집 흐름의 최종 후보가 아니다.

두 참고 빌드 완료 후 이 작업 전용 컨테이너 `robotable-apk-20261112`만 중지했다. 컨테이너와 내부 빌드 캐시·두 APK는 보존되며 새 빌드는 시작하지 않았다. 최종 모집 후보는 별도 소스 확정과 별도 격리 입력이 필요하다.

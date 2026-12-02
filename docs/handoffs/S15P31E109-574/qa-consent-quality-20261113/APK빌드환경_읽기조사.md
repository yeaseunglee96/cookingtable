# Android APK 빌드 환경 읽기 조사

2026-11-13. 실제 빌드·Docker 시작·SDK 설치·서명 환경 변경·ADB 연결을 하지 않았다.

- 기존 Docker 빌드 진입점은 `apps/cooking_app/tools/build-apk.sh`다. `apps/cooking_app`에서 Git Bash 기준 `MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/src:ro" -v "$PWD/dist-native:/out" -v "$PWD/tools/build-apk.sh:/b.sh:ro" eclipse-temurin:17-jdk bash /b.sh` 형태다. SDK·NDK·Node·npm 의존성을 네트워크로 설치하고 ARM64 release APK를 `/out/cooking-release.apk`로 복사한다. 주석상 첫 실행 약 15분이며 현재 실측 시간이 아니다.
- 스크립트는 **debug-signed 시험용**이라고 명시한다. Play Store 운영 서명본이 아니며 별도 정식 서명키를 확인한 것은 아니다. Expo prebuild의 Android debug 서명 경로를 그대로 사용한다는 전제이므로 실제 APK 생성 뒤 인증서 SHA·패키지·ABI·16KB 정렬을 다시 확인해야 한다.
- 이 PC에 Docker CLI는 있으나 `docker info`는 `dockerDesktopLinuxEngine` named pipe를 찾지 못해 실패했다. Docker Desktop Linux daemon이 현재 준비된 상태라고 볼 수 없다. 시작하지 않았다. WSL 배포판 이름에는 Ubuntu-22.04와 docker-desktop이 있다.
- Java는 Temurin 17.0.19이며 JAVA_HOME은 `C:/Users/SSAFY/tools/jdk-17.0.19+10`다. ANDROID_HOME/ANDROID_SDK_ROOT는 설정되지 않았고 adb는 PATH에서 발견하지 못했다. 표준 사용자 SDK 및 앞선 인수문서의 TEMP SDK/짧은 빌드 경로도 이번 확인 경로에는 없었다. PC 전체에 SDK가 없다는 전수조사 결론은 아니다.
- Windows 대안 진입점은 `docs/handoffs/S15P31E109-573/coordination/build-apk-local.ps1`다. 미리 준비된 짧은 BuildRoot/android와 SDK·Gradle cache·JDK를 인자로 받는다. 기본값에는 이전 PC의 `C:/Users/rlead/.jdks/...` 등이 있으므로 그대로 실행하면 안 된다. 사용 가능한 현재 경로로 준비한 뒤 별도 승인된 빌드 단계에서 사용한다.
- 기존 `apps/cooking_app/dist-native/apk-20261112`에는 source/output 폴더가 있지만 이번 읽기에서 즉시 배포할 완성 APK를 확인하지 못했다. 과거 인수문서와 운영 서버 APK 해시가 서로 다른 점은 상위 운영 조사 메모에 적었다.
- adb 기기 목록을 조회할 실행 경로가 확인되지 않았으므로 물리 기기 유무는 **미확인**이다. 웹 UI 결합 시험은 신규 Android 설치본의 설치·로그인·네이티브 실행 시험을 대신하지 않는다.

다음 실행 담당자는 Docker daemon 또는 현재 Windows SDK 빌드 경로를 먼저 확보하고, 최신 source snapshot·시험용/정식 서명 여부·기존 설치본과 인증서 호환을 정한 뒤 APK를 만든다. 이 조사로 빌드 가능·실기기 검증 완료를 보고하지 않는다.

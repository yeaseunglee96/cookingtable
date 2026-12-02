# 99f0 ARM64 QA APK

소스는 `99f0d1463582a9a45a7cc135b2b8d3a48e97e196`의 Git archive에서 분리한 추적 앱 파일 205개다. [입력 목록](source-manifest.json)의 LFS 앱 자산 26개를 포인터 SHA-256과 크기로 확인했고 비공개 환경·키·기존 node_modules를 입력에 넣지 않았다. 2026-11-12 KST 전용 컨테이너 `robotable-apk-20261112`는 네트워크 `{}`이며 Docker CPU 2, Gradle `--max-workers=2 --no-parallel`로 제한했다. `npm ci --offline`, 오프라인 Expo prebuild, Gradle offline ARM64 release를 실행했다. 기존 APK·스냅샷·캐시를 보존했다.

첫 스냅샷은 Windows `git archive` 스트림의 종료 패딩이 파이프에 남아 대기했다. 이 작업이 시작한 Python과 git archive 프로세스만 중단하고, 패딩을 끝까지 읽도록 수정해 별도 `-v2` 경로에서 205개·LFS 26개 대조를 완료했다. 첫 부분 스냅샷은 보존한다. 진단 중 기본 PATH의 `node` 조회가 실패했으나 빌드 스크립트는 `/opt/node-v24.11.1-linux-x64/bin`을 지정했고 해당 바이너리는 v24.11.1이다. Expo prebuild는 `expo-system-ui` 안내를 출력했다.

이 APK는 사용자가 요청한 Galaxy Fold 계열에서 시험할 QA 후보이며, 실제 Fold8 설치·화면·성능은 검증하지 않았다. 운영 V33은 앱의 v2 리워드 신청 계약을 지원한다고 확인되지 않았으며 계정전환 690은 포함되지 않는다. 정식 배포나 운영 반영은 하지 않는다. 서명·패키지·16KB 정렬과 복사 결과는 빌드 종료 후 기록한다.

빌드 관찰: Gradle workers 2는 Ninja 하위 작업 수를 제한하지 않아 clang++ 프로세스 22개와 컨테이너 메모리 약 9.1GiB가 관찰됐다. Docker CPU 제한 2개는 유지됐다. 다음 빌드에서는 CMAKE_BUILD_PARALLEL_LEVEL 또는 Android externalNativeBuild의 Ninja jobs 2 제한이 실제 명령에 적용되는지 별도로 확인해야 한다. 현재 실행에는 이 추가 제한을 적용하지 않았다.

## 결과와 미검증

16:43 KST 오프라인 빌드 스크립트 종료 코드 0, APK SHA-256 `2bb3775844667064b6583aa1aadfcede4bb795d541e97a63f97c8f14c2a4f6da`, 105,042,186 bytes. 바탕화면 `로보터블_APK_20261112/로보터블_QA_99f0_arm64.apk` 사본은 원본과 같은 해시·크기다. 서명 검증은 Android Debug 인증서, APK v2 서명 성공이며 정식 배포 서명이 아니다. `zipalign -c -P 16 4` 종료 0, 네이티브 라이브러리 29개 전부 arm64-v8a다. minSdk 24, targetSdk 36, versionCode 1, versionName 0.4.0. [서명](signature.txt), [패키지 정보](badging.txt), [번들 대조](bundle-check.json), [커밋 입력 독립 대조](source-check.json)를 보존한다.

`adb devices`에서 연결 기기가 없었다. 실제 Galaxy Fold8 설치·실행·접기 화면·TalkBack 검증은 수행하지 않았다. 99f0 고정 이후의 C-02 접근성, G1 표시와 계정전환 690 변경은 이 파일에 없다. 이 파일은 운영 배포본이 아니며, 서버가 v2 신청을 지원한다는 표시가 없을 때 신청이 차단될 수 있다. 기본 QA 패키지 서명이므로 기존 앱과 서명이 다르면 설치 또는 갱신이 거부될 수 있으며 기존 앱 데이터를 지우지 않았다.

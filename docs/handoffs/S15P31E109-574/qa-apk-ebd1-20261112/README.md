# ebd1 모집 앱 ARM64 QA APK

고정 커밋 `ebd1f6ce03b94c42ca148fd8cf8f8216591fc2ba`의 추적 앱 파일을 별도 입력으로 복사했다. [입력 목록](source-manifest.json)의 200개 파일과 앱 LFS 자산 26개는 고정 커밋의 포인터 OID·크기와 복사 후 SHA-256을 대조했다. 빌드 비필수 QA 문서의 LFS 이미지는 포인터 그대로 두었다. 비공개 환경 파일과 키는 입력에서 제외했다.

2026-11-12 KST, Windows x64 전용 컨테이너 `robotable-apk-20261112`의 네트워크가 `{}`인 상태에서 기존 캐시만 사용했다. [빌드 명령](build-offline.sh)은 `npm ci --offline`, `EXPO_OFFLINE=1` Expo prebuild, `gradlew assembleRelease --offline --no-daemon -PreactNativeArchitectures=arm64-v8a` 순서다. 이전 APK는 그대로 보존한다.

첫 입력 복사는 빌드에 필요 없는 QA 문서 LFS 원본이 없어서 중단됐고, 별도 `-v2` 입력에서 그 문서 포인터를 보존하고 앱 자산만 OID 대조해 계속했다. 초기 의존성 설치나 외부 다운로드는 하지 않았다. Expo는 `expo-system-ui` 미설치 안내, Kotlin plugin 2.2.10과 catalog 2.2.0 차이 및 일부 deprecated/unchecked 경고를 출력했다.

[번들 소스 대조](bundle-check.json)는 Android sourcemap의 모집모드·설정·카드·분석·동의·전송·리워드 8개 파일이 고정 커밋 입력과 일치하는지 확인한다. 모집모드가 켜진 코드도 확인했다. 이는 실행 동작이나 실제 서버 호환성을 검증한 것은 아니다.

APK 생성은 완료됐다. `candidate-ebd1.apk`는 104,988,166 bytes, SHA-256 `05b5890e6fbe0d88050d638d5f612778b354ea94eb2dce12c2a4356ab81a730f`이며 컨테이너 원본과 출력 사본 해시가 같다. `arm64-v8a` 네이티브 라이브러리 29개만 포함한다. Android Debug 인증서로 v2 서명을 검증했고 인증서 SHA-256은 `fac61745dc0903786fb9ede62a962b399f7348f0bb6f899b8332667591033b9c`다. `zipalign -c -P 16 4`도 통과했다. [검증 요약](verification.json), [서명](signature.txt), [패키지 정보](badging.txt)에 결과를 남겼다. 패키지는 `com.robotable.cooking`, versionCode 1, versionName 0.4.0, minSdk 24, targetSdk 36이다. Debug 서명은 정식 배포 서명이 아니다.

Gradle 종료 후 APK는 정상 생성·복사됐지만, PowerShell이 전달한 마지막 `sha256sum` 인자의 CR 때문에 전체 셸 실행은 종료 코드 1이었다. CR을 제거한 별도 명령으로 컨테이너 원본과 출력 사본의 해시를 다시 비교했고 서명·정렬을 통과했다. 재현할 때는 `docker cp`로 LF 파일 `build-offline.sh`를 컨테이너에 복사해 실행한다. 스크립트는 기존 출력과 `/w-ebd1`이 있으면 덮어쓰지 않고 중단하므로 새 격리 컨테이너·출력에서 실행해야 한다. 사설 키는 소스에 복사하지 않았고 컨테이너의 기존 Android Debug 서명을 사용했다.

운영 서버는 V33으로 이 앱 계약이 반영되지 않았으므로 이 결과는 QA 후보이며 배포 또는 실기기 검증 완료를 뜻하지 않는다.

소스 해시는 Windows 작업 트리의 CRLF 파일이 아니라 `git archive`로 읽은 고정 커밋의 LF 바이트를 기준으로 한다. `bundle-check.json`은 동일 LF 입력과 sourcemap 내용을 비교하므로 작업 트리 파일의 SHA-256과 다를 수 있다.

재현 시 PowerShell 텍스트 파이프가 CR을 추가하지 않도록 LF 바이트를 별도 임시 파일로 만든 다음 복사한다. 아래 예시는 새 격리 컨테이너와 빈 출력 디렉터리에서만 사용한다. 기존 컨테이너의 `/w-ebd1`과 `candidate-ebd1.apk`는 스크립트가 덮어쓰지 않는다.

```powershell
python -c "from pathlib import Path; p=Path('docs/handoffs/S15P31E109-574/qa-apk-ebd1-20261112/build-offline.sh'); Path('build-offline-ebd1.lf.sh').write_bytes(p.read_bytes().replace(bytes([13,10]),bytes([10])))"
docker cp build-offline-ebd1.lf.sh robotable-apk-20261112:/tmp/build-offline-ebd1.sh
docker exec robotable-apk-20261112 sh /tmp/build-offline-ebd1.sh
```

조율 담당자가 별도로 `git archive`의 고정 커밋 앱 200개를 메모리에서 읽어 일반 파일의 Git blob SHA와 LFS 포인터 OID를 `source-manifest.json`의 각 SHA와 모두 대조했다. 이는 현재 작업 트리와의 비교가 아니다.

검증 후 전용 컨테이너만 중지했다. 기존 APK와 컨테이너 캐시는 보존했다.

# ARM64 시험 APK 설치 호환성 정적 확인

2026-11-11 요청된 `TEST-ONLY-4d2d20528c-arm64.apk`를 수정하지 않고 읽었다. 파일 SHA-256은 `570b2db12a062f1e0df0937c5f916e1deae78a9b9de5258c7aaae75a56992c47`, 크기 112,442,756바이트다. 이 증거는 해당 파일에만 적용되며 후속 UI를 포함한 최종 APK는 해시와 검사를 다시 확인해야 한다.

Android SDK build-tools 36.0.0 `aapt dump badging`: 패키지 `com.robotable.cooking`, versionCode 1, versionName 0.4.0, minSdk 24, targetSdk 36, ABI `arm64-v8a`만 포함. 기기가 실제로 이 ABI와 최소 SDK를 지원하는지는 기기에서 확인해야 하며 32비트 전용 기기는 이 APK의 ABI 대상이 아니다. Fold8의 실제 사양을 추정하지 않았다.

`apksigner verify --verbose --print-certs`는 성공했고 v2 서명 1개를 확인했다. 인증서 표시 이름은 Android Debug이며 인증서 SHA-256은 `fac61745dc0903786fb9ede62a962b399f7348f0bb6f899b8332667591033b9c`다. 이는 공개 인증서 지문으로 비밀키가 아니다. 같은 패키지의 기존 설치본과 업데이트 호환 여부는 기존 설치본의 서명과 비교해야 한다. 이 결과는 프로덕션 배포용 서명이라는 뜻이 아니다.

Android 공식 가이드는 ZIP 정렬뿐 아니라 각 공유 라이브러리 ELF LOAD 세그먼트도 16KB 기준으로 확인하도록 안내한다. [Android Developers: 16KB 페이지 크기 지원](https://developer.android.com/guide/practices/page-sizes), [zipalign 사용법](https://developer.android.com/tools/zipalign). `zipalign -c -P 16 -v 4`는 `Verification successful`과 종료 코드 0이었다. `AndroidManifest.xml`의 `extractNativeLibs=false`도 확인했다. ZIP에서 압축 해제 파일을 쓰지 않고 메모리로 읽은 ELF64 little-endian `.so` 29개의 PT_LOAD 87개를 직접 파싱한 결과, 모두 `p_align=0x4000`이고 `p_offset`과 `p_vaddr`의 16,384 나머지가 같았다. NDK 27.1의 `llvm-readelf -lW -`에 각 라이브러리를 표준입력으로 전달해 독립 재확인한 결과도 29개·87개 LOAD 모두 동일했다. 모든 `.so` ZIP 항목은 비압축이다. 실제 16KB 환경 실행은 별도 확인이 필요하다.

이 정적 점검은 APK가 특정 Fold 기기에 실제 설치되거나 실행됨, OAuth/판독이 성공함, 특정 기기가 16KB 페이지를 사용함을 증명하지 않는다. 기기별 ABI·OS·기존 설치본 서명·가용 저장 공간과 설치 후 실제 실행을 별도 확인해야 한다. APK, 빌드 소스, 서명키는 변경하지 않았다.

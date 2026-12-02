# 백그라운드 진행 알림을 복구하고 홈 이동 뒤 갱신을 유지한다

Jira [S15P31E109-821](https://ssafy.atlassian.net/browse/S15P31E109-821), 담당 장효준. 관련 작업: 818(UI 배포), 795(백그라운드 서비스), 796(네 단계 알림).

사용자가 분석 중 홈으로 나갔을 때 진행 알림이 없다고 보고했다. 실제 휴대폰은 알림 권한이 허용돼 있고 진행 채널도 켜져 있었다. 설치된 직전 배포 APK(db7a1f…)에는 SplitKeepAliveService의 manifest 선언과 DEX 코드가 없었다. 어제의 기능 소스는 남아 있었지만, 임시 Windows 소스 복사의 재귀 `ignore_patterns('android')`가 루트 생성 폴더와 함께 `modules/split-keepalive/android`도 제외했다. optional native module이 null이면 앱이 계속 동작하므로 UI·타입·서명 검사만으로는 누락을 발견하지 못했다.

모듈을 복구한 뒤 실제 휴대폰으로 추가 확인하니 알림·서비스는 유지되지만 홈 이동 뒤 JS 타이머의 진행 갱신이 멈췄다. headless task 시작 로그와 foregroundId=7301은 있는데 합성 진행이 고정된 상태였다. 그래서 포장 복구와 함께 Android의 메시지 큐에서 다음 조회 대기를 해제하도록 바꿨다. 서버 조회·사용자 확인·종료 판정은 기존 JS 로직을 유지한다.

## 바뀐 동작

- `prepare-native-source.py`: 원본 네이티브 소스를 먼저 확인하고 생성 폴더는 앱 루트에서만 제외한다. 복사 뒤에도 모듈 소스를 확인하고, 기존 대상 폴더는 덮어쓰지 않는다.
- `verify-native-release.py`: APK의 서비스 선언·정확한 권한·서비스 DEX·제품 패키지·Android 대기 API를 검사한다. 소스를 함께 주면 Expo 등록과 R8 출력도 확인한다. 합성 검증 진입점이 들어간 APK는 차단한다.
- `SplitKeepAliveModule.waitForUpdate`: Android Handler가 Promise를 해제한다. 대기는 50~60,000ms로 제한하고 모듈 종료 때 예약을 제거한다.
- `bgSplit.ts`: Android에서는 이 대기로 서버 상태 조회를 이어간다. 조회 주기·계정 확인·기존 종료 및 취소 조건은 유지한다. iOS와 웹의 기존 처리는 그대로다.

```mermaid
flowchart LR
 A[전체 소스 확인] --> B[루트 생성 폴더만 제외]
 B --> C[Expo 등록 · Gradle]
 C --> D[APK · DEX · 등록 · R8 검사]
 D --> E[기존 서명 · 실기기 업데이트]
 F[홈 이동] --> G[foreground service 유지]
 G --> H[Android 대기 신호]
 H --> I[기존 서버 상태 조회 · 알림 갱신]
 I --> H
 I -->|완료 · 취소| J[서비스 종료]
```

## 실제 검증

| 확인 | 결과 |
|---|---|
| 소스 복사 시험 | 2개 통과. 루트 android 제외·하위 모듈 보존·소스 누락 및 기존 대상 거절 |
| 타입 / 앱 회귀 | 오류 0 / 앱 599개 통과(알림 계산 12개 포함) |
| 부정 대조 | 실제 잘못된 배포 APK와 별도 검증 패키지를 제품 배포 검사에서 거절 |
| 수정 APK | 서비스 manifest·DEX·대기 API·Expo 등록·R8 출력·기존 서명 일치 확인 |
| 실기기 홈 이동 | SM_F971N에서 launcher가 앞에 있고 foregroundId=7301 유지. 앱을 다시 열지 않은 8초 동안 검증용 진행 35%→60%, 알림 갱신 시각 증가 |
| 사용자 데이터 | 제품 APK를 삭제 없이 업데이트. 같은 로그인·9단계 결과·0/9 확인 상태 보존, PackageManager에서 실제 서비스 조회 성공 |
| 검증용 앱 | 별도 패키지·데이터로 합성 진행만 표시. 서버·모델 호출 0, 완료 후 해당 검증 패키지 제거 |

수정 APK: 106,254,219바이트, SHA-256 `9d832402afd005f7c881881cac360bf2d845c4eb218adb7e7000df8e9e03dafe`. 서명 인증서 SHA-256은 기존과 같은 `fac61745dc0903786fb9ede62a962b399f7348f0bb6f899b8332667591033b9c`다. 상세 값과 실행 시각은 [verification.json](verification.json)에 보존했다.

![실기기 네 단계 진행 표시 첫 캡처](native-progress-first.png)
![같은 알림의 진행 막대 갱신 캡처](native-progress-second.png)

그림은 실제 분석 결과가 아닌 합성 검증이다. 원본 화면에서 이 앱의 알림 영역만 잘랐다. 지속적인 알림 갱신 때문에 UiAutomator가 idle 상태를 얻지 못하는 경우가 있어, 갱신 판정은 `cmd notification get`으로 해당 검증 알림 하나의 실제 값과 시각을 읽어 확인했다. 기존 타이머가 멈춘 검증을 성공으로 기록하지 않았다. 실제 새 영상 분석은 임의로 실행하지 않았다.

## 배포와 복귀

웹·서버 재배포는 필요하지 않다. 기존 공개 APK를 백업하고 같은 /app/recipick.apk를 교체한 뒤 다시 받아 해시를 비교한다. 실제 배포 결과는 Jira에 남긴다. 휴대폰의 사용자 기록·평가는 변경하거나 삭제하지 않았다. 상태바 로고 5안은 별도 제안이며 이 변경에서는 기존 아이콘을 유지한다.

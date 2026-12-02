# 실제 앱 어댑터와 격리 서버의 제출 계약 검증

2026-11-12 16:05~16:06 KST 실제 `submitRewardV2` 앱 코드와 로컬 Spring HTTP 서버를 연결했다. 최초 제출은 `screened_out`, 같은 UUID 재조회는 같은 결과였고, 판독 ID 또는 단계 버전이 다른 새 제출은 각각 409 `input_changed`였다. DB의 제출 행은 최종 1개였다. 두 프로세스는 정상 종료됐다.

기준 HEAD는 `99f0d1463582a9a45a7cc135b2b8d3a48e97e196`이다. 서버 `RewardApi.java` 작업 트리 SHA-256은 `fc8db068a0eb46036a247ed0931da2f1b31c39dc8dc81b6ca7af7b296e1c428e`, 앱 `rewardParticipation.ts`는 `ef84c46b9a52c9c84e6ff6bf80197b03f8250012b8a2698b2705c853c5b9ae01`이며 두 파일은 HEAD와 차이가 없었다. 시험 harness 해시는 아래와 같다.

| 파일 | 작업 트리 SHA-256 |
| --- | --- |
| `services/app-service/src/test/java/com/robotable/app/LocalRewardBindingRun.java` | `765636b910701a9d4b1b5e98e70d9234faf117060853e47b56bc8ec9a875192e` |
| `apps/cooking_app/tests/rewardBindingHttp.test.ts` | `ed3915bdd6d0ec5a7f5babd979c0c5f79832184364f70e05c9f2053bb910da38` |

Windows JDK 17.0.19 및 기존 Maven·Node 의존성으로 `services/app-service`에서 실행한다.

```powershell
$env:JAVA_HOME='C:/Users/SSAFY/tools/jdk-17.0.19+10'
$env:Path="$env:JAVA_HOME/bin;$env:Path"
./mvnw.cmd -q test-compile exec:java '-Dexec.mainClass=com.robotable.app.LocalRewardBindingRun' '-Dexec.classpathScope=test'
```

임시 PostgreSQL, 루프백 Spring 및 가짜 영상 사실 서비스를 생성하고 합성 캠페인·기록을 넣는다. Node가 실제 앱 소스를 esbuild로 묶고 `svcConfig`, `accessToken`, `Platform`만 시험 값으로 주입한다. fetch는 실제 로컬 HTTP이며 127.0.0.1 외 목적지를 거부하고 시험 토큰을 dev-header로 바꾼다. 서버에서 모델 호출과 음성 키는 명시적으로 비활성화했다. `REWARD_ADAPTER_FIXTURE_OK submissions=1`을 확인한 뒤 임시 서버와 DB를 닫는다.

첫 해시 확인 명령은 하위 실행 디렉터리에서 저장소 루트 상대 경로를 사용해 파일을 찾지 못했다. 저장소 루트에서 다시 실행해 위 해시와 HEAD 일치를 확인했다. 실제 인증·운영 서버·실기기·앱 전체 UI는 이 합성 시험에 포함하지 않으며 유료 호출과 배포는 하지 않았다.

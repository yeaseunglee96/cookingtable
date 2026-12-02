# 제출 계약 게시 후 추가 서버 회귀

2026-11-12 15:29~15:31 KST에 리워드 기존 흐름 14개와 모집 평가 영상 1개가 모두 통과했다. 실패·오류·건너뜀은 각각 0개다. [시험 결과](results.xml)는 JUnit 결과에서 시험명과 시간만 보존한 것이다.

실행 당시 HEAD는 `f86a2eb54f56e46abbd92a5336b3c31a4bf602d1`이며 제출 계약 커밋 `fb72ca45ab`을 포함한다. 두 커밋 사이와 실행 전 작업 트리에서 `services/app-service/src/main` 및 `src/test` 차이는 없었다. 다음은 Windows 작업 트리 파일 바이트의 SHA-256이다.

| 파일 | SHA-256 |
| --- | --- |
| RewardApi.java | b392bdae0cba2723493bc883961080a6fa0c503895a6b16c5e820c6d904377c3 |
| VideoApi.java | cb2128b256e114ac0a9b6d8a36eef3ec1e9efe6d3c72a646c9127bb634b6b90a |
| AppApi.java | 3b04d5bed04b41103b5dad68b2548e2c84f6bcbe4ca59fe4b4ae7d8a451f8a18 |
| RewardIntegrationTest.java | c3558afcff757fa24631072fec36ea467dda37dd504734d6cf82222308cf58ba |
| EvaluationMediaIntegrationTest.java | 10ce8de35550a2aadf551ffeeeddd88573a6ca2db85290101640c15a7a1e576ae |

Windows JDK 17.0.19, 임베디드 PostgreSQL과 로컬 HTTP 가짜 서비스를 사용했다. 저장소 루트에서 재현 명령은 다음과 같다.

```powershell
$env:JAVA_HOME='C:/Users/SSAFY/tools/jdk-17.0.19+10'
$env:Path="$env:JAVA_HOME/bin;$env:Path"
Set-Location services/app-service
./mvnw.cmd -q '-Dtest=RewardIntegrationTest,EvaluationMediaIntegrationTest' test
```

기존 리워드 제출·승인·가용·가짜 지급·삭제와 모집 영상 등록·학습 경계 및 제출 관문을 회귀 확인했다. 이 회차에는 앞서 통과한 전용 멱등·모집·동시성 19개를 반복하지 않았다. 운영 서버, 실제 송금, 유료 호출 및 실제 기기 연동은 검증하지 않았다. 소스 수정이나 배포는 없었다.

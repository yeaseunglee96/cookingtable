# 종이 테스트 모집의 목소리 등록 근거

V40은 기존 `app_click` 녹음의 개인 동의 문구와 시각을 보존한다. 별도 테스트 모집의 명시 녹음 등록에서는 `paper_test_campaign_id`와 `consent=false`를 받고 활성 정책을 확인해 `consent_source=paper_test`, 모집 ID와 정책 적용 시각만 저장한다. 개인 클릭 문구·시각은 null이며 개인이 종이에 실제 서명했는지는 확인하지 않는다. 다른 근거 또는 다른 모집의 기존 녹음을 자동으로 덮어쓰지 않고 409로 보존한다. 일반 녹음은 기존 클릭 동의가 필요하다.

테스트 요청의 GET은 동의 문구가 없는 별도 녹음 문장을 제공한다. 실제 녹음 등록은 사용자 명시 행동이며, 등록만으로 음성 생성이나 모델 호출을 하지 않는다. 공개 테스트 정책과 사용 동의 정책에 `consent_evidence_text: 모집 때 종이로 받음`을 별도로 추가했다. 이 문구는 정책 근거이지 개인 서명의 증거가 아니다. 공개 서비스 복원 전 테스트 빌드와 서버 flag를 끄며, 기존 종이모집 자료는 자동으로 지우지 않는다.

2026-11-12 17:42 KST JDK 17.0.19, CPU 2·힙 768MiB, 단일 임시 PostgreSQL에서 전용 시험 1개가 통과했다([결과 XML](results.xml)). V39에서 기존 클릭 녹음을 심고 V40으로 올려 기존 문구·시각·음성 바이트 보존, 테스트 및 일반 등록 근거, 출처 충돌, flag 종료와 기간 만료, 동의 이벤트·음성 작업 미생성을 확인했다. Spring MockMvc의 GET·multipart PUT 바인딩을 사용했고 녹음 변환은 합성 바이트를 반환하는 대역이다. 실제 ffmpeg, 목소리, 모델, 운영 서버와 실기기는 검증하지 않았다.

```powershell
$env:JAVA_HOME='C:/Users/SSAFY/tools/jdk-17.0.19+10'
$env:Path="$env:JAVA_HOME/bin;$env:Path"
$env:MAVEN_OPTS='-XX:ActiveProcessorCount=2 -Xmx768m'
$env:JAVA_TOOL_OPTIONS='-XX:ActiveProcessorCount=2 -Xmx768m'
Set-Location services/app-service
./mvnw.cmd -q '-Dtest=PaperTestVoiceIntegrationTest' test
```

양성 fixture는 실제 서버 시계와 11월 18일 종료를 사용하므로 이후 같은 활성 상태의 재현은 불가능하다. 만료 후에는 비활성 응답과 기존 자료 보존을 별도 검증해야 한다. 앱과 서버의 실제 multipart 네트워크 연결, 실제 종이 제출 확인, 운영 배포·병합은 남아 있다.

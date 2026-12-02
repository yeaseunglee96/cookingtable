# 종이 모집 음성의 격리 HTTP와 ffmpeg 검증

2026-11-12 19:13 KST 통합 소스 `0839b2eaba382c9af08103cca5c2614bf0700ad8`의 `services/app-service`를 Git archive로 별도 임시 폴더에 추출하고 [시험 fixture](PaperVoiceRealHttpHomeTest.java)만 시험 사본에 추가했다. 기존 공유 작업 트리의 소스·DB는 수정하지 않았다. Windows x64, Temurin 21.0.11, PostgreSQL 16.13 embedded, ffmpeg 8.1.1과 오프라인 Maven을 사용했다. [결과](result.json): JUnit 1개 통과, 실패·오류·건너뜀 0, 시험 전체 18.062초다. 이 시간은 변환 latency가 아니다.

fixture는 32kHz 16bit 모노 440Hz의 합성 tone 4초를 메모리에서 만들고, loopback Spring 서버의 실제 `PUT /api/app/v1/publish/voice/mine`에 multipart `audio`, `consent=false`, `paper_test_campaign_id=paper`를 Java HttpClient로 전송한다. 이 서버는 임시 PostgreSQL과 dev-header 인증, 기본 작업자 토큰 공백, 판독 비활성으로 시작한다. ffmpeg 대역 없이 실제 `MyVoice.toWav` 경로를 실행했고 응답은 200, 등록 true, 변환 4.0000315초·DB 저장 WAV 256046 bytes였다. 입력은 사람 음성이나 개인정보가 아니다. 처리 시간·음질은 측정하지 않았다.

정책 조회에서 활성 모집, 개인 확인 `unknown`, `training_export=false`를 확인했다. 저장된 음성의 `consent_source=paper_test`, 정책 모집 ID와 적용 시각이 있고 개인 클릭 `consent_text`·`consent_at`은 null이다. `usage_consent_event`, 학습 `consent_event`, `voice_job`은 각각 0건이다. 앱이나 서버 소스를 변경하지 않고 개인 클릭 이력을 만들지 않았다. 임시 DB 및 서버는 종료됐다. 이 시험은 실제 음성 내보내기나 평가 영상 export를 실행하지 않으므로 `training_export=false`는 정책 응답의 확인이다. 학습 영상 등록 차단과 기존 이력 보존에 관한 별도 기존 합성 근거는 [training-guard](../qa-evaluation-media-20261112/training-guard.md)를 참조한다.

재현은 위 커밋의 서비스 추적 파일을 새 빈 폴더에 `git archive`로 추출하고 fixture를 `services/app-service/src/test/java/com/robotable/app/`에 복사한 후 Java 21과 실제 ffmpeg를 PATH에 지정해 `./mvnw.cmd -o -q '-Dtest=PaperVoiceRealHttpHomeTest' test`를 실행한다. fixture의 종이 모집 종료는 2026-11-18 23:59 KST이므로 그 이후 활성 양성 시험으로 재현되지 않는다. 새로운 모집·DB·운영 flag 변경 권한을 의미하지 않는다.

Java 테스트가 multipart 본문을 직접 작성했으므로 실제 앱 `registerMyVoice`, 파일 선택·앱 인증, 실제 휴대폰 녹음·권한, 실제 개인 종이 제출, 운영 서버, 모델 호출, 실메일은 검증하지 않았다. 운영 배포·병합·유료 호출은 하지 않았다.

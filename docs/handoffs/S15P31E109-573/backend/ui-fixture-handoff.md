# 격리 검수 UI fixture 인수

`services/app-service/src/test/java/com/robotable/app/LocalReviewRun.java`는 루프백 18975와 임시 PostgreSQL에 가상 계정·판독 초안을 만든다. 계정 `review-fixture`와 소유하지 않은 계정 `review-other`는 시험용 문자열이며 인증 비밀이 아니다. read UUID 끝 573~582, 584~585는 10초 fixture이고 582는 다른 단계의 후속 결과다. 581의 기존 불만족→요청→582 결과 chain은 `video_match=unverified`다. 583은 공개 샘플 영상에 붙여 시험하기 위한 사전 단계이며 새 모델 결과나 사람 검수 정답이 아니다.

재현은 앱 서비스 디렉터리에서 JDK 21과 Maven wrapper를 준비한 뒤 다음 명령을 사용한다. 별도 실제 데이터베이스가 필요 없고 모델 호출은 하지 않는다. 이미 실행 중인 같은 포트의 서비스가 있으면 건드리지 말고 먼저 소유자를 확인한다.

```powershell
.\mvnw.cmd test-compile exec:java '-Dexec.mainClass=com.robotable.app.LocalReviewRun' '-Dexec.classpathScope=test'
```

이번 실행의 V30 fixture는 실제 UI 연동에 사용했고, 현 소스의 V31 조건이 추가된 전체 fixture 재시작은 하지 않았다. 서버를 끄면 임시 DB는 영속 저장소가 아니므로 사라질 수 있다. 현재 운영 DB나 별도의 기존 사용자 데이터가 아니며, 실제 APK·기기·운영 인증 검증을 대신하지 않는다. 전체 서비스 회귀와 최종 V31 전체 업그레이드/복구 재시험은 미완료다.

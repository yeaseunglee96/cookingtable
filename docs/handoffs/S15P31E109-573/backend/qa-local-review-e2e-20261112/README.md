# 로컬 검수 큐와 서버 연동 합성 QA

관련 작업: S15P31E109-573, S15P31E109-603. 2026-11-12 10:09~10:11 KST, Windows x64, JDK 17.0.19, PostgreSQL 16.13. 소스 기준 HEAD `73d17418471b1de79d661ba11700fc6d2fe8f493`; 주요 4개 소스는 `f6e72a60ad5d51f5f8a5c22ba315cc5b066a50cd`와 diff가 없다. V34/V35는 실행 당시 로컬 파일을 포함하며 원격 반영 여부는 별도 확인한다.

실제 앱 `reviewqueue.ts`를 번들하고 AsyncStorage, UUID, appsvc 전송, draftBody 및 미사용 네이티브 의존성을 시험 대체물로 연결했다. HTTP 요청은 `127.0.0.1:18975/api/app/v1`만 사용하며 `services/app-service/src/main/resources/application.properties` 2행의 `server.address=127.0.0.1` 설정과 fixture의 PostgreSQL `listen_addresses=127.0.0.1` 설정을 사용했다. 실행 중 리스너 주소는 별도 관측하지 못했다. 인증은 fixture 전용 dev header, DB는 embedded PostgreSQL 임시 DB다. 실제 UI, 실제 appsvc 구현, 기기 저장소, OAuth, 운영 DB, 실제 사용자 100명, 모델 호출 및 운영 배포는 검증하지 않았다. 실제 사람 검수나 성능 평가가 아니다.

최종 1회 통과: 판독 fixture 580에서 라벨 변경, 인접 경계 이동, 전체 구간 이동(인접 경계 동반), 삭제를 순서대로 기록해 수정 완료했다. 첫 revision HTTP 201 수신 후 클라이언트에 응답 유실을 주입했고 재전송의 HTTP 200과 동일 본문·동일 revision ID를 확인했다. owner GET에서 revision 1개와 corrected 이벤트 1개를 확인했다. 이후 추가 라벨 변경과 두 번째 완료를 보내 후속 review의 previous_review_id와 revision의 parent_revision_id가 첫 검수를 가리키는지 확인했다. 요청 및 owner GET 원본은 `result.json`이다. 전체 19개 HTTP 요청, 이 중 revision POST 3개다.

실패 이력: 첫 실행은 시험 하네스가 API prefix를 빠뜨려 /me 404; 다음 두 실행은 시험 스냅샷이 구간 이동 규칙을 충족하지 못해 revision 422였다. 하네스 입력을 바로잡은 뒤 fixture 584에서 1회 성공했고, 후속 검수 연결 assertion을 추가한 최종 fixture 580 실행 1회가 통과했다. 이 오류들은 제품 결함으로 판정하지 않았다. 첫 404는 서버 변경 없이 끝났고 422 실행들은 해당 임시 DB에 미완료 review를 남겼다.

재현: 포트 소유자를 먼저 확인하고, 저장소 `services/app-service`에서 `$env:JAVA_HOME='C:\Users\SSAFY\tools\jdk-17.0.19+10'; $env:Path="$env:JAVA_HOME\bin;$env:Path"; .\mvnw.cmd test-compile exec:java '-Dexec.mainClass=com.robotable.app.LocalReviewRun' '-Dexec.classpathScope=test'`를 실행해 `REVIEW_FIXTURE_READY`를 기다린다. 다른 셸에서 저장소 루트 기준 `node docs/handoffs/S15P31E109-573/backend/qa-local-review-e2e-20261112/run.cjs`를 실행한다. 동일 DB에 같은 fixture를 재사용하면 초기 검수가 이미 존재하므로 새 임시 서버를 시작한다. 완료 후 실행한 서버만 종료한다. Maven 의존성 취득 외 외부 서비스 요청은 시험 경로에 없다.

SHA-256: reviewqueue.ts `e276bd8e890bab9e339569ee017aa6c091a12907cefdcf9aeda10f67e8273894`; reviewaudit.ts `55cdb61e287a5795424f99dcc049e83bbae7f7d033030f5b241b655ffa629970`; LocalReviewRun.java `b2f60da9ff7b9421780c4c7dff192f87ec842228aeee93cf210e8b67ceba2900`; ReviewApi.java `136a265255d3c1fd775be48e4c1f0027d92e170ab79af60eddf4e821a48a7334`; run.cjs `49d4a5efa8e916e954a0542cd81f7a01941b6575b263693da1143731c3533298`.

종료: 실행 세션에 Ctrl+C를 보냈고 `netstat -ano -p tcp` 재조회에서 포트 18975와 60028의 LISTEN은 없고 18975 관련 TIME_WAIT만 확인했다.

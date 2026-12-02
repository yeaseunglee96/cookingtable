# V41 적용 전후 종이·평가 이력의 격리 확인

S15P31E109-718 · QA Epic687 / 점검 Story688 / sprint59372 · 591과 709 관련. 2026-11-12 23:47 KST, 고정 소스 `6983d33aac4dda20b2cda159b6ed3e99d8096295`의 `services/app-service` 추적 파일을 새 임시 폴더에 Git archive로 복사했다. Windows, Temurin21.0.11, 오프라인 Maven, 임시 PostgreSQL16.13과 루프백 Spring을 사용했다. 합성 계정·행만 넣었고 실제 DB·개인정보·실제 개인 동의·유료 모델을 사용하지 않았다.

최종 JUnit 1개 통과, 실패·오류·건너뜀 0, 19.98초. 1차 시험은 같은 항목 중 종이 flag 기본값 확인을 포함하지 않았고 통과했다. 최종 시험에 그 단언을 추가해 새 임시 DB로 다시 실행했다. 시험 전체 시간은 마이그레이션 또는 API 성능 수치가 아니다.

V40까지 이행 후 합성 종이 모집, 평가 기록과 별도 일반 기록, 학습 동의, 평가 영상 메타데이터, 종이 근거 목소리, 일반 영상 소개 철회 이력, 기존 삭제표시를 넣었다. V41 적용 전후 다음 8개 테이블의 전체 행을 `row_to_json`으로 비교해 동일함을 확인했다: `reward.campaign`, `record`, `consent_event`, `evaluation_record`, `record_video`, `my_voice`, `usage_consent_event`, `record_tombstone`. 목소리 바이트는 합성 3바이트다. V41의 신규 문서·등록·서약 표는 각각 0행이었다.

평가 기록에 의도적으로 학습 동의 true를 심은 경계 조건에서 `trainable_record`는 해당 평가 0행, 일반 대조 1행을 V41 전후 유지했다. 새 Spring 컨텍스트에서 종이 테스트 flag와 참여 신청 flag가 기본 off이고 참여 문서 메서드가 503을 반환함을 확인했다. 이어 합성 평가 기록의 `AppApi.deleteRecord` 메서드를 직접 호출해 삭제표시 생성·최신 학습 동의 false·평가 trainable 0을 확인하고 종이 음성 행이 유지됨을 확인했다. 이는 테스트용 직접 메서드 호출이며 HTTP 인증·트랜잭션 경계, 비동기 보존 작업이나 실제 파일 삭제를 검증하지 않는다.

[시험 소스](V41PaperPreservationTest.java) SHA-256 `51e3e12d304f99b22f4769933867b3d90c27720fe76ced7354acf504a0eee760`; V41 SQL SHA-256 `457040a771d69fed489edda5be951315c1a19114a8be03d519973b44cd97daff`. [결과](result.txt). 최종 PostgreSQL은 `127.0.0.1:51582`에서만 수신했고 시험 종료 뒤 해당 포트의 LISTEN이 없었다. Spring 및 임시 DB는 시험의 자원 종료를 통해 끝났다. 임시 데이터 디렉터리와 소스 사본은 보존한다.

## 재현과 한계

고정 커밋의 `services/app-service`를 새 빈 임시 폴더에 `git archive`로 추출하고 위 시험 소스를 `src/test/java/com/robotable/app/`에 복사한다. Java 21을 지정한 뒤 그 사본에서 `./mvnw.cmd -o -q '-Dtest=V41PaperPreservationTest' test`를 실행한다. 임시 PostgreSQL 생성 권한과 오프라인 의존성이 필요하다. 실제 운영 DB에 연결하지 않는다.

V41 이외 마이그레이션의 모든 과거 적용 상태, IR 브랜치와 충돌 해결·병합, 실제 데이터 복원, 운영 flag·운영 공개, 전체 삭제·객체 저장소 정리, 실OAuth·실기기는 시험하지 않았다. 이 결과는 기존 591 전체 완료나 실제 공개 승인이 아니다.

## S15P31E109-719 · 23:52 V41 포함 새 DB의 기존 HTTP 회귀

동일 고정 소스 `6983d33aac4dda20b2cda159b6ed3e99d8096295`의 별도 임시 사본에서 기존 `EvaluationMediaIntegrationTest`를 실행했다. 시험 사본의 Spring 실행 인자에만 `--server.address=127.0.0.1`을 추가하고 제품 소스는 변경하지 않았다. 시험 사본 SHA-256 `712ac78bc1bd319a023e5b5f28046b8acbca17171163a0b82d43cbbab8011e7e`. 오프라인 Maven·Temurin21·일회용 PostgreSQL16.13, 가짜 요청/업로드 서버, 임시 파일·합성 계정을 사용했다. V1~V41을 빈 DB에 적용한 후 기존 JUnit1개 통과, 실패·오류·건너뜀0, 전체 16.75초다. 이 시간은 API 성능이 아니다.

시험의 주요 단언은 평가 기록의 신규 학습 내보내기 제외, 평가 등록만으로 기존 훈련 사본을 지우지 않는 점, 가짜 업로드 취소·503 실패 후 정리 재시도, 기록 HTTP DELETE204 뒤 가짜 저장소의 해당 평가·훈련 업로드 삭제 표시와 삭제 기록 재등록410이다. 실제 객체 저장소·사용자 영상·외부 서버·실OAuth·운영 삭제는 시험하지 않았다. 실행한 기존 시험은 평가 전후 동시성 및 리워드 합성 관문도 포함한다. [결과](evaluation-http-result.txt). 기존 23:47 V40 합성 행 보존 시험과 별개로, 이번 회차는 V41까지 신규 DB에 적용한 HTTP 회귀다.

재현: 위 고정 커밋을 별도 임시 폴더에 추출하고 `src/test/java/com/robotable/app/EvaluationMediaIntegrationTest.java`의 `SpringApplicationBuilder(...).run("--server.port=0",`에 `"--server.address=127.0.0.1",` 인자를 추가한다. 같은 오프라인 Maven 환경에서 `./mvnw.cmd -o -q '-Dtest=EvaluationMediaIntegrationTest' test`를 실행한다. PostgreSQL `127.0.0.1:62406`, Spring `127.0.0.1:62426`은 종료 뒤 LISTEN이 없었다. 임시 가짜 서버는 테스트 종료에서 정리됐다. 운영 공개·IR 통합·기존 실제 자료의 삭제 검증은 이 결과에 포함되지 않는다.


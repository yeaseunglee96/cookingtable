# QA-ERROR-REPORT-001 · 오류 보고 중복과 관리자 접근

[Jira S15P31E109-635](https://ssafy.atlassian.net/browse/S15P31E109-635) · 관련 구현 [328](https://ssafy.atlassian.net/browse/S15P31E109-328) · 상태: **격리 시험 통과 · 전체 범위 미검증**.

## 사전 조건과 입력

격리 DB·서비스, 합성 오류와 관리자·일반 사용자 계정. 고정 코드 `7f2d1735ef1cca0d951de86d63b2baae215abb4b`를 읽은 결과 별도 요청 ID는 없고 동일 요청도 각각 INSERT하며 fingerprint로 묶는다. 성공 응답 202는 내부 DB 저장 성공을 보장하지 않는다. 운영 장애 주입이나 실사용자 데이터는 사용하지 않는다.

## 절차와 기대 결과

합성 오류를 전송하고 같은 요청을 재전송한다. 관리자 조회와 비관리자 접근, 출력에 비밀·개인정보가 포함되는지 확인한다. DB 저장이 가능한 조건에서 동일 요청 두 번은 같은 fingerprint의 두 행·집계 2건이고, 비관리자 관리 API는 거절되는 것이 코드상 기대다. DB 쓰기 실패 시에도 접수 응답이 나갈 수 있으므로 응답과 실제 저장을 별도로 대조한다. 비밀처럼 보이는 합성 문자열만 사용한다.

## 현재 근거와 미검증

기능 조사 569는 client-errors와 관리자 error-reports 경로를 식별했다. 당시 569 조사 자체에는 해당 시나리오의 실행 결과가 없었다. 고정 코드 조사에서 메시지 정리는 제어 문자 제거·길이 제한이며 비밀값 자동 제거는 확인되지 않았다. 실제 비밀이나 개인 정보는 입력하지 않고, 예상되는 노출 범위를 격리 환경에서 확인한다. [접수 코드](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/7f2d1735ef1cca0d951de86d63b2baae215abb4b/services/app-service/src/main/java/com/robotable/app/ClientErrors.java) · [저장·조회 코드](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/7f2d1735ef1cca0d951de86d63b2baae215abb4b/services/app-service/src/main/java/com/robotable/app/ErrorReports.java). 이는 정적 조사이며 실행 결과가 아니다. [고정 기능 조사](https://lab.ssafy.com/s15-final/S15P31E109/-/tree/18985b02aa836a1a74802b94a0c4e1fb9c3a91c0/reports/20261111_S15P31E109-569_app_qa). 조사만으로 실행 성공을 주장하지 않는다.

## 실행 결과와 재시험

사전 계획: `7f2d1735ef1cca0d951de86d63b2baae215abb4b`의 app-service를 저장소 밖 임시 폴더에 추출해 `ErrorReportsIntegrationTest`만 실행한다. 임시 PostgreSQL·loopback HTTP와 합성 메시지를 사용한다. 숫자만 다른 보고의 두 행·하나의 그룹, 관리자 키 없음/오류 거절 및 정상 조회를 기존 테스트가 검사할 것으로 기대한다. 동일 바이트 재전송, DB 쓰기 실패 및 비밀 문자열 처리까지 이 테스트가 입증한다고 추정하지 않는다. 실행 후 시각·주체·결과를 별도 회차에 기록한다. 관련 UI·API·권한 계약이 바뀌면 별도 격리 fixture로 재시험한다.


## 2026-11-12 격리 부분 실행

Codex가 KST 01:12:41~01:13:31에 고정 커밋 `7f2d1735ef1cca0d951de86d63b2baae215abb4b`의 app-service를 저장소 밖 임시 폴더에 추출해 Temurin JDK 21.0.11과 `mvnw.cmd -q -Dtest=ErrorReportsIntegrationTest test`로 실행했다. 테스트는 임시 PostgreSQL 16·loopback HTTP·합성 메시지와 시험 관리자 키를 사용했다. 7개 중 실패 0·오류 0·건너뜀 0, 테스트 시간 18.92초다. 숫자만 다른 앱 보고 2행이 한 fingerprint로 묶이고 관리자 키 없는 요청이 거절되는 기존 assertions가 포함됐다. [요약 증거](../evidence/QA-ERROR-REPORT-001-20261112.txt).

이 실행은 동일 바이트 두 번의 전송·DB 저장 실패 시 202·합성 비밀 문자열의 노출을 직접 검증하지 않았다. 이 회차에는 해당 경계를 확인하지 않았고 아래 별도 회차에서 동일 요청과 특정 저장 실패를 추가했다. 실제 개인정보 제거 보장은 미검증으로 남는다.


## 추가 격리 시험 사전 계획

같은 `7f2d1735ef` 임시 소스와 기존 통합 fixture에 테스트 전용 메서드 하나를 추가해, 동일 합성 메시지 `TEST_ONLY_PLACEHOLDER`를 두 번 전송한다. DB 저장이 가능한 경우 202 두 번·두 행·한 fingerprint를 기대한다. 임시 DB의 `error_report` 표 이름을 시험 중 잠시 바꿔 저장 실패를 유도하고 다른 합성 표식을 전송한 뒤 원래 이름을 복원한다. 코드상 응답은 202일 수 있고 복원 후 해당 표식 행은 없어야 한다. 최초 표식이 저장 메시지에 그대로 남는지도 확인한다. 실제 비밀·사용자 자료는 넣지 않으며 운영 DB에 접속하지 않는다. 실패 유도·복원은 시험 전용 DB에만 적용하고 예외가 나도 복원한다. 테스트 코드와 실행 시각·결과를 회차별로 남긴다.


## 추가 격리 실행 결과

2026-11-12 01:23:38~01:24:11 KST Codex가 위 사전 계획대로 임시 사본에 테스트 전용 메서드 하나를 넣어 기존 suite와 함께 실행했다. 8개 중 실패·오류·skip 0, 테스트 시간 19.42초다. 동일 합성 표식 두 번은 202·두 행·한 fingerprint였고 표식은 저장 메시지에 그대로 남았다. 임시 DB에서 표 이름을 바꿔 저장 실패를 유도한 요청도 202였으며 이름을 복원한 뒤 해당 표식 행은 0이었다. [실행 요약](../evidence/QA-ERROR-REPORT-001-extra-20261112.txt) · [추가 테스트 메서드](../evidence/QA-ERROR-REPORT-001-extra-method.java.txt).

같은 세 파일은 현재 573 고정 `b97738a209`와 실행 기준 `7f2d1735ef` 사이 Git diff가 없었다. 이 관측은 코드·단일 합성 표식·특정 테이블 부재에 한정된다. 접수 202를 DB 저장 보장으로 취급할 수 없고, 제어 문자 제거·길이 제한을 비밀값 자동 제거로 취급할 근거도 없다. 모든 민감정보·장애 유형이나 운영 설정의 결과는 아니다. 서버 코드와 운영 환경은 변경하지 않았다.


2026-11-12 추가 소스 대조: 573 최신 조회 `d83f11e9dadb0176859ee4ab2d98bde5399908d7`와 실행 기준 `7f2d1735ef`의 `ClientErrors.java` Git blob은 둘 다 `1b021bd343cfc27cab54d88a5f8a09e6cd7830e0`, `ErrorReports.java`는 둘 다 `c0d8ae019582b564849a6dd02485964ddb5761e1`이다. 테스트 파일도 두 커밋 간 diff가 없다. 이는 세 파일의 바이트 대조이며 운영 배포 버전이나 다른 파일의 동일성은 아니다. 합성 일반 문자열의 보존은 실제 자격증명 노출·개인정보 유출 사건을 증명하지 않는다.

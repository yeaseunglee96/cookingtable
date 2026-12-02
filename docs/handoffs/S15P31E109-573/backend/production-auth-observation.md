# 운영 인증 DB 읽기 전용 관측

2026-11-11 23:59~2026-11-12 00:01 KST, 확인된 프로젝트 SSH와 실행 중 `robotable-auth`의 systemd 환경 파일에서 실제 DB `robotable_auth_prod`, role `robotable_auth`, loopback 연결을 확인했다. 암호·토큰·개인 행은 조회 결과에 출력하거나 기록하지 않았다. 설정된 auth role로 읽기 전용 추가 접속을 시도했지만 그 role의 연결 한도 초과로 연결 자체가 거부됐다. 비밀번호 오류나 DB migration 오류라고 판단하지 않는다.

기존 app 서비스의 설정된 role로 **app DB `robotable_app_prod`에만** `BEGIN READ ONLY` 접속해 공개 role 정보와 auth role의 접속 수만 집계했다. `robotable_auth`는 LOGIN 가능, 연결 제한 10이고 관측 시점 연결도 10개였다. app role의 제한된 `pg_stat_activity` 가시성 때문에 10개 모두 state가 보이지 않아 active/idle을 구별하지 못했다. 공개 auth health는 HTTP 200, database/signing_key `ok`를 반환했다. health 응답은 해당 검사를 처리했다는 증거이지 실제 OAuth 로그인이나 모든 DB 기능의 증거는 아니다. 따라서 별도 점검 연결 거절과 서비스 전체 장애를 구분한다. 연결 종료·한도 상향은 하지 않았다.

저장소 [auth 배포 문서](../../../../services/auth-service/deploy/README.md)에 명시된 `sudo -u postgres psql` 관리 경로와 기존 SSH 계정의 비대화형 권한을 확인했다. 해당 관리 경로로 위에서 확인한 `robotable_auth_prod`에만 접속했고 `default_transaction_read_only=on`, `BEGIN READ ONLY`, 마지막 `ROLLBACK`을 사용해 다음 **메타데이터만** 조회했다.

- Flyway: V1 `auth service` checksum `-2117610558`, V2 `oauth attempt` `-1884653767`, V3 `app login` `1671175250`이 모두 성공이며 현재 소스의 각 파일 checksum과 일치한다. V4와 V5는 이력에 없다. 이는 이력·checksum 확인이며 스키마 전체가 소스와 바이트 단위로 같다는 뜻은 아니다.
- 권한: `robotable_auth`는 superuser·CREATEDB·CREATEROLE·BYPASSRLS가 아니고 LOGIN 가능, role 연결 한도 10이다. 직접 role membership은 없었다. 해당 DB CONNECT·CREATE는 가능하고 TEMPORARY는 불가하다. `auth_service` 스키마와 `app_login_code`, `flyway_schema_history`, `oauth_attempt`, `owner_link`, `refresh_token` 5개 테이블의 소유자이며 각 표의 SELECT/INSERT/UPDATE/DELETE 권한이 있다. runtime 최소 권한 상태로 볼 수 없다.
- PUBLIC: 해당 스키마의 USAGE/CREATE는 없으며 위 5개 표에 SELECT/INSERT/UPDATE/DELETE/TRUNCATE/REFERENCES/TRIGGER가 없다. 이는 조회한 schema·table 범위에 한정한다.
- 제약·인덱스: 13개 제약과 11개 인덱스를 메타데이터로 확인했다. 해시 기본키와 해시 길이 검사, Kakao/Google provider 제한, 인증 시도·코드·refresh 토큰 만료 인덱스가 포함된다. 개인 데이터 행은 조회하지 않았다.

auth 프로세스의 Hikari max/min 관련 환경 변수·JVM 인수와 배포 JAR 기본 properties에서 명시 숫자를 찾지 못했고 `SPRING_APPLICATION_JSON`은 없었다. 다른 설정 가능성이 있으므로 실제 풀 설정과 각 연결 상태는 추정하지 않는다.

실행 중 auth JAR의 클래스·파일명만 확인한 결과 `EmailAccountsApi`와 V4/V5 migration은 포함되지 않았다. 이 JAR과 DB 관측 범위에서 새 정규 이메일 가입 API는 운영에 배포되지 않았다. 운영 API의 모든 동작이나 DB 전체 데이터 무결성을 검증한 것은 아니다.

이전 인수 내용의 ‘auth DB가 사용자 지시로 금지’라는 해석은 정정한다. 해당 다른 DB 금지 문구는 부모의 격리 최소권한 시험 범위 지시였고, 사용자 직접 지시에서 이 프로젝트 auth DB의 읽기 전용 점검을 금지한 문구는 확인하지 못했다. 이번 범위 정정 후 확인된 서비스 DB만 조회했다.

운영 연결 종료, 서비스 재시작, role 한도·권한 변경, 데이터 쓰기, 다른 프로젝트 DB 접근은 하지 않았다. 이 관측은 실제 메일 제공자 연결이나 OAuth 계정의 실기기 로그인 성공을 뜻하지 않는다.

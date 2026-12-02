-- S15P31E109-289: request-service 전용 DB 계정과 데이터베이스. 서버에서 사용자가 직접 한 번 실행합니다.
--   sudo -u postgres psql -v ON_ERROR_STOP=1 -f postgres-setup.sql
--   sudo -u postgres psql -c '\password robotable_request'      -- 비밀번호는 여기서 입력. 파일·명령 기록에 남기지 않습니다.
--
-- 왜 이렇게 나누나요?
-- - 서비스는 시작할 때 DB 이름이 robotable_service_ 로 시작하는지, recipe_pilot 스키마가 없는지 확인하고 아니면 멈춥니다(Application.java).
--   그래서 연구 DB나 다른 서비스 DB와 섞지 않고 전용 데이터베이스를 씁니다.
-- - 스키마 robotable_service 는 서비스가 첫 시작 때 Flyway V1 으로 직접 만듭니다(CREATE SCHEMA). 미리 만들어 두면 V1 이 실패합니다.
--   이를 위해 이 데이터베이스에 한해서만 CREATE 권한을 줍니다. 슈퍼유저·다른 DB 권한은 주지 않습니다.
-- - Flyway 기록 표 flyway_schema_history 는 public 스키마에 생기므로 public 에도 CREATE 가 필요합니다(PostgreSQL 15 이상은 기본으로 막혀 있음).
-- - app-service(이예승)는 app_service 스키마를 씁니다. 이 파일은 그 계정·스키마를 만들거나 권한을 주지 않습니다.
-- 이미 있는 계정·DB가 있으면 오류로 멈춥니다(ON_ERROR_STOP). 덮어쓰거나 지우는 문장은 없습니다.

CREATE ROLE robotable_request LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 20;

CREATE DATABASE robotable_service_prod OWNER postgres ENCODING 'UTF8' TEMPLATE template0;
REVOKE ALL ON DATABASE robotable_service_prod FROM PUBLIC;
GRANT CONNECT, TEMPORARY, CREATE ON DATABASE robotable_service_prod TO robotable_request;

\connect robotable_service_prod
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO robotable_request;

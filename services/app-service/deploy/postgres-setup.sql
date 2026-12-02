-- S15P31E109-305: app-service 전용 DB 계정과 데이터베이스. 서버에서 사용자가 직접 한 번 실행합니다.
--   sudo -u postgres psql -v ON_ERROR_STOP=1 -f postgres-setup.sql
--   sudo -u postgres psql -c '\password robotable_app'      -- 비밀번호는 여기서 입력. 파일·명령 기록에 남기지 않습니다.
--
-- 왜 이렇게 나누나요?
-- - request-service(robotable_request, robotable_service_prod)와 계정·DB를 나눕니다. 한쪽 사고가 다른 쪽 데이터에 닿지 않게 합니다.
-- - 스키마 app_service 와 Flyway 기록 표(app_service.flyway_schema_history)는 서비스가 첫 시작 때 직접 만듭니다
--   (spring.flyway.create-schemas=true, default-schema=app_service). 그래서 이 DB 에 한해서만 CREATE 권한을 줍니다.
--   public 스키마에는 아무것도 만들지 않으므로 public 쓰기 권한은 주지 않습니다.
-- - 슈퍼유저·다른 DB 권한은 주지 않습니다. 이미 있는 계정·DB가 있으면 오류로 멈춥니다(ON_ERROR_STOP). 지우는 문장은 없습니다.

CREATE ROLE robotable_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 20;

CREATE DATABASE robotable_app_prod OWNER postgres ENCODING 'UTF8' TEMPLATE template0;
REVOKE ALL ON DATABASE robotable_app_prod FROM PUBLIC;
GRANT CONNECT, TEMPORARY, CREATE ON DATABASE robotable_app_prod TO robotable_app;

\connect robotable_app_prod
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

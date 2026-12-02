-- S15P31E109-284: 로그인 담당(auth-service) 전용 DB 계정과 데이터베이스. 서버에서 한 번 실행합니다.
--   sudo -u postgres psql -v ON_ERROR_STOP=1 -f postgres-setup.sql
--   sudo -u postgres psql -c '\password robotable_auth'      -- 비밀번호는 여기서 입력. 파일·명령 기록에 남기지 않습니다.
--
-- 왜 따로 두나요?
-- - 로그인 연결 표(owner_link)와 갱신 토큰 해시는 다른 서비스가 읽을 이유가 없습니다. DB·계정을 나눠 서로 못 보게 합니다.
-- - 스키마 auth_service 는 서비스가 첫 시작 때 Flyway 로 직접 만들고, Flyway 기록도 그 스키마 안에 둡니다(public 을 쓰지 않음).
--   그래서 이 데이터베이스에 한해서만 CREATE 권한을 줍니다. 슈퍼유저·다른 DB 권한은 주지 않습니다.
-- 이미 있는 계정·DB가 있으면 오류로 멈춥니다(ON_ERROR_STOP). 덮어쓰거나 지우는 문장은 없습니다.

CREATE ROLE robotable_auth LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 10;

CREATE DATABASE robotable_auth_prod OWNER postgres ENCODING 'UTF8' TEMPLATE template0;
REVOKE ALL ON DATABASE robotable_auth_prod FROM PUBLIC;
GRANT CONNECT, CREATE ON DATABASE robotable_auth_prod TO robotable_auth;

\connect robotable_auth_prod
REVOKE ALL ON SCHEMA public FROM PUBLIC;

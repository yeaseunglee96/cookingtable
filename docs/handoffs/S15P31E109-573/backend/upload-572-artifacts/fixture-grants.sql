-- S15P31E109-572: 업로드 수집기용 읽기 전용 DB 역할. 서버에서 한 번 실행한다(몇 번 실행해도 결과가 같다).
--   sudo -u postgres psql -X -v ON_ERROR_STOP=1 -f grants.sql
-- OS 계정 upload572_monitor(작업 관리자 수집기와 같은 계정)가 peer 인증으로 같은 이름의 역할로 붙는다. 비밀번호는 없다.
-- 쓰기 권한은 없고, 역할 기본값도 읽기 전용 트랜잭션이다. 닉네임·로그인 계정(owner_id)·user_id 열은 열지 않는다.
SELECT 'CREATE ROLE "upload572_monitor" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT'
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'upload572_monitor') \gexec
ALTER ROLE "upload572_monitor" SET default_transaction_read_only = on;
ALTER ROLE "upload572_monitor" SET statement_timeout = '10s';

\c upload572_app_fixture
GRANT CONNECT ON DATABASE upload572_app_fixture TO "upload572_monitor";
GRANT USAGE ON SCHEMA app_service TO "upload572_monitor";
GRANT SELECT ON app_service.record_video TO "upload572_monitor";
GRANT SELECT (id, client_id, dish, duration_s) ON app_service.record TO "upload572_monitor";
GRANT SELECT (record_id, seq, train, changed_at) ON app_service.consent_event TO "upload572_monitor";
GRANT SELECT ON app_service.trainable_record TO "upload572_monitor";

\c upload572_service_fixture
GRANT CONNECT ON DATABASE upload572_service_fixture TO "upload572_monitor";
GRANT USAGE ON SCHEMA robotable_service TO "upload572_monitor";
GRANT SELECT (id, size_bytes, sha256, chunk_bytes, part_count, state, created_at, finalized_at, purged_at, input_id)
   ON robotable_service.upload_session TO "upload572_monitor";
GRANT SELECT (upload_id, size_bytes, received_at) ON robotable_service.upload_part TO "upload572_monitor";
GRANT SELECT (id, state, size_bytes, sha256, finalized_at, purged_at, media_json) ON robotable_service.media_input TO "upload572_monitor";

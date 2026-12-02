-- S15P31E109-847: 서버 화면 수집기(collect_server.py)용 읽기 권한. 서버에서 한 번 실행한다(몇 번 실행해도 결과가 같다).
--   sudo -u postgres psql -X -v ON_ERROR_STOP=1 -f grants.sql
-- 역할 robotable-monitor는 업로드 수집기(tools/upload_monitor/grants.sql)가 만든 읽기 전용 역할이다.
-- 집계에 필요한 열만 연다. owner_id·input_ref·idempotency_key·record_client_id·source_sha256 같은 사용자 식별 열은 열지 않는다.

-- 새 분석 경로(S15P31E109-783): 요청 상태·실패 이유·시각·진행 단계만
\c robotable_service_prod
GRANT CONNECT ON DATABASE robotable_service_prod TO "robotable-monitor";
GRANT USAGE ON SCHEMA robotable_service TO "robotable-monitor";
GRANT SELECT (result_kind, state, error_code, accepted_at, updated_at, published_at, stage_code, completed_units, total_units)
  ON robotable_service.request TO "robotable-monitor";

-- 판독 결과가 새 경로에서 왔는지 가르는 연결 열만(나머지 step_read 열은 tools/stats_monitor/grants.sql이 이미 연다)
\c robotable_app_prod
GRANT SELECT (read_id) ON app_service.analysis_result_binding TO "robotable-monitor";

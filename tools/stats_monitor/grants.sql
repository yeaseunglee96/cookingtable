-- S15P31E109-826: 통계 수집기용 읽기 권한. 서버에서 한 번 실행한다(몇 번 실행해도 결과가 같다).
--   sudo -u postgres psql -X -v ON_ERROR_STOP=1 -f grants.sql
-- 역할 robotable-monitor는 업로드 수집기(tools/upload_monitor/grants.sql)가 만든 읽기 전용 역할이다(기본 트랜잭션 읽기 전용, 10초 제한).
-- 집계에 필요한 열만 연다. user_id·닉네임·로그인 계정·연락처(participation_contact)는 열지 않는다.
\c robotable_app_prod
GRANT CONNECT ON DATABASE robotable_app_prod TO "robotable-monitor";
GRANT USAGE ON SCHEMA app_service TO "robotable-monitor";
GRANT SELECT (state, model, build_id, seconds, read_at, finished_at) ON app_service.step_read TO "robotable-monitor";
GRANT SELECT (steps) ON app_service.step_read_draft TO "robotable-monitor";
GRANT SELECT (id, previous_review_id) ON app_service.review_session TO "robotable-monitor";
GRANT SELECT (session_id, kind) ON app_service.review_event TO "robotable-monitor";
GRANT SELECT (planned_video_count) ON app_service.participation_registration TO "robotable-monitor";
-- S15P31E109-828: 운영 모델 판독만 집계하려고 판독과 단계·검토를 잇는 열과 고친 내용(changes)을 추가로 연다
GRANT SELECT (id, requested_model) ON app_service.step_read TO "robotable-monitor";
GRANT SELECT (read_id) ON app_service.step_read_draft TO "robotable-monitor";
GRANT SELECT (read_id) ON app_service.review_session TO "robotable-monitor";
GRANT SELECT (linked_revision_id) ON app_service.review_event TO "robotable-monitor";
GRANT SELECT (id, changes) ON app_service.review_revision TO "robotable-monitor";
GRANT SELECT (capacity) ON app_service.participation_capacity TO "robotable-monitor";
-- S15P31E109-871: 모델 판 이력에서 어떤 학습 가중치로 판독했는지 보이려고 adapter 열을 연다(READ_ADAPTER 값, 개인정보 없음)
GRANT SELECT (adapter) ON app_service.step_read TO "robotable-monitor";
-- S15P31E109-938: 최근 처리한 영상에 요리 이름과 판독·정리 시간을 나눠 보이기 위해
GRANT SELECT (record_client_id) ON app_service.step_read TO "robotable-monitor";
GRANT SELECT (client_id, dish) ON app_service.record TO "robotable-monitor";
GRANT SELECT (read_id, stage, ms) ON app_service.read_usage TO "robotable-monitor";

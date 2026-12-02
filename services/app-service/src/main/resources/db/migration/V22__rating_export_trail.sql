-- S15P31E109-565: 모델 개선 내보내기(rating_export)의 한 행만 보고도 어떤 판독 조건에서 나온 결과를 사용자가 평가했는지 알게 한다.
-- 장효준 요청(2026-11-09) 대조에서 찾은 빈틈이다. read_id는 V13에서 이미 내보냈지만, 그 판독의 조건(요청 모델, effort,
-- 프레임 수·간격·길이, 지시문 해시, 판독 상태)은 /admin/reads/{id}를 행마다 따로 불러야 알 수 있었다.
-- 또 평가 시점의 단계(rated_revision) 뒤에 사용자가 더 고쳤는지 알 수 있게 그 기록의 최신 단계 버전 번호를 더한다.
-- 기존 열과 순서는 그대로 두고 맨 뒤에 붙인다(CREATE OR REPLACE VIEW의 규칙). 표는 바꾸지 않는다.
-- 번호: V18 계정 삭제(542), V20 영상 전달(562), V21 리워드 경합(560). V19는 비어 있다. 기존 V1~V21은 바꾸지 않는다.
CREATE OR REPLACE VIEW app_service.rating_export AS
SELECT r.id                    AS rating_id,
       r.record_id,
       r.request_id,
       r.source,
       'user_rating_not_reviewed_gt'::text AS label_trust,
       r.score, r.scale, r.reasons, r.comment, r.rated_at,
       r.draft_steps,
       s.steps                 AS final_steps,
       s.confirm_mode          AS final_confirm_mode,
       r.rated_revision,
       r.edits, r.edits_version,
       r.analyzer, r.model, r.prompt_version, r.pipeline_version, r.artifact_id, r.app_version,
       rec.duration_s,
       r.read_id,
       sr.requested_model      AS read_requested_model,   -- 설정한 모델. 실제로 답한 모델은 위 model
       sr.effort               AS read_effort,
       sr.seconds              AS read_seconds,           -- 판독한 영상 길이(초)
       sr.frames               AS read_frames,
       sr.every_s              AS read_every_s,           -- 프레임 간격(초)
       sr.prompt_sha256        AS read_prompt_sha256,     -- 실제로 보낸 지시문 파일들의 해시
       sr.state                AS read_state,
       (SELECT max(x.revision) FROM app_service.step_revision x WHERE x.record_id = r.record_id) AS latest_revision
  FROM app_service.result_rating r
  JOIN app_service.record rec ON rec.id = r.record_id
  LEFT JOIN app_service.step_revision s ON s.record_id = r.record_id AND s.revision = r.rated_revision
  LEFT JOIN app_service.step_read sr ON sr.id = r.read_id
 WHERE coalesce((SELECT c.train FROM app_service.consent_event c WHERE c.record_id = r.record_id ORDER BY c.seq DESC LIMIT 1), false);

-- 재요청 불만은 같은 검수의 직전 재라벨 결과를 선택적으로 참조한다.
ALTER TABLE app_service.review_event DROP CONSTRAINT review_event_prior_fk;
ALTER TABLE app_service.review_event DROP CONSTRAINT review_event_reference_shape;
ALTER TABLE app_service.review_event DROP COLUMN expected_prior_kind;
ALTER TABLE app_service.review_event ADD COLUMN expected_prior_kind text GENERATED ALWAYS AS
  (CASE kind WHEN 'dissatisfied' THEN CASE WHEN payload ? 'reference_event_id' THEN 'relabel_result' ELSE NULL END
             WHEN 'relabel_requested' THEN 'dissatisfied' WHEN 'relabel_result' THEN 'relabel_requested'
             WHEN 'followup_satisfaction' THEN 'relabel_result' ELSE NULL END) STORED;
ALTER TABLE app_service.review_event
  ADD CONSTRAINT review_event_reference_shape CHECK ((expected_prior_kind IS NULL) = (reference_event_id IS NULL)),
  ADD CONSTRAINT review_event_prior_fk FOREIGN KEY(reference_event_id,session_id,expected_prior_kind)
    REFERENCES app_service.review_event(id,session_id,kind) ON DELETE CASCADE;

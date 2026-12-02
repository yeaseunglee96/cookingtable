-- S15P31E109-842: a review completion without a saved record may end its steps 1 s after the video, like one with a record.
--
-- Why: the server reads a video in whole seconds rounded UP, so the draft it registered before S15P31E109-841 could end up to 1 s after
-- the real end (121 for a 120.163 s video). The Java checks now allow StepBounds.END_TOLERANCE_S = 1 s everywhere, but this database
-- function (V32) still allowed only 0.5 s when review_session.record_id IS NULL, so a person who accepted or corrected such an already
-- saved draft got "completion does not match the immutable draft and revision" and the confirmation was not stored. A completion with a
-- record already had 1 s (CASE ... ELSE 1). New drafts are cut to the recorded length when they are registered (841); this only lets the
-- drafts that are already saved through.
--
-- Only the tolerance changed (0.5 -> 1 for every completion). The completion is still compared with the immutable draft, steps must
-- still be in order with a positive length, and a step ending more than 1 s after the video is still refused.
CREATE OR REPLACE FUNCTION app_service.review_completion_matches(p_session uuid,p_kind text,p_payload jsonb) RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE original jsonb; supplied jsonb; rec uuid; v_read_id uuid; duration numeric;
BEGIN
  SELECT s.record_id,s.read_id,d.steps,s.video_duration_s INTO rec,v_read_id,original,duration FROM app_service.review_session s
    JOIN app_service.step_read_draft d ON d.read_id=s.read_id WHERE s.id=p_session;
  IF p_payload ? 'revision' THEN
    SELECT steps INTO supplied FROM app_service.step_revision WHERE record_id=rec AND revision=(p_payload->>'revision')::int AND step_revision.read_id=v_read_id FOR SHARE;
  ELSIF p_payload ? 'review_revision_id' THEN
    SELECT steps INTO supplied FROM app_service.review_revision WHERE id=(p_payload->>'review_revision_id')::uuid AND session_id=p_session;
  ELSE supplied=p_payload->'accepted_steps'; END IF;
  IF supplied IS NULL OR original IS NULL OR NOT app_service.review_steps_valid(supplied,duration,1) THEN RETURN false; END IF;
  RETURN app_service.review_same_steps(original,supplied) = (p_kind='accepted_unchanged');
END $$;

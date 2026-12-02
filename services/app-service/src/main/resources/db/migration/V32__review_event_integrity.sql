-- Reject invalid historic chains rather than rewriting or deleting them.
ALTER TABLE app_service.review_event ADD CONSTRAINT review_event_identity UNIQUE(id,session_id,kind);
ALTER TABLE app_service.review_revision ADD CONSTRAINT review_revision_identity UNIQUE(id,session_id);
ALTER TABLE app_service.review_event
  ADD COLUMN reference_event_id uuid GENERATED ALWAYS AS ((payload->>'reference_event_id')::uuid) STORED,
  ADD COLUMN expected_prior_kind text GENERATED ALWAYS AS
    (CASE kind WHEN 'relabel_requested' THEN 'dissatisfied' WHEN 'relabel_result' THEN 'relabel_requested'
               WHEN 'followup_satisfaction' THEN 'relabel_result' ELSE NULL END) STORED,
  ADD COLUMN result_read_id uuid GENERATED ALWAYS AS ((payload->>'result_read_id')::uuid) STORED,
  ADD COLUMN linked_revision_id uuid GENERATED ALWAYS AS ((payload->>'review_revision_id')::uuid) STORED,
  ADD COLUMN linked_record_revision int GENERATED ALWAYS AS ((payload->>'revision')::int) STORED,
  ADD COLUMN linked_rating_id uuid GENERATED ALWAYS AS ((payload->>'rating_id')::uuid) STORED,
  ADD COLUMN linked_record_id uuid,
  ADD COLUMN linked_read_id uuid,
  ADD CONSTRAINT review_event_reference_shape CHECK ((expected_prior_kind IS NULL) = (reference_event_id IS NULL)),
  ADD CONSTRAINT review_event_result_shape CHECK ((kind='relabel_result') = (result_read_id IS NOT NULL)),
  ADD CONSTRAINT review_event_revision_shape CHECK (linked_revision_id IS NULL OR kind='corrected'),
  ADD CONSTRAINT review_event_record_revision_shape CHECK (linked_record_revision IS NULL OR (kind IN ('accepted_unchanged','corrected') AND linked_record_revision>0)),
  ADD CONSTRAINT review_event_rating_shape CHECK (linked_rating_id IS NULL OR kind='followup_satisfaction'),
  ADD CONSTRAINT review_event_completion_shape CHECK (
    CASE WHEN kind='accepted_unchanged' THEN (linked_record_revision IS NOT NULL) <> (payload ? 'accepted_steps')
         WHEN kind='corrected' THEN (linked_record_revision IS NOT NULL) <> (linked_revision_id IS NOT NULL)
         ELSE linked_record_revision IS NULL AND linked_revision_id IS NULL AND NOT payload ? 'accepted_steps' END),
  ADD CONSTRAINT review_event_followup_decision CHECK (kind<>'followup_satisfaction' OR
    ((linked_rating_id IS NOT NULL AND NOT payload ? 'satisfaction') OR
     (linked_rating_id IS NULL AND coalesce(payload->>'satisfaction' IN ('satisfied','dissatisfied'),false)))),
  ADD CONSTRAINT review_event_result_trust CHECK (kind<>'relabel_result' OR coalesce(payload->>'video_match'='unverified',false)),
  ADD CONSTRAINT review_event_prior_fk FOREIGN KEY(reference_event_id,session_id,expected_prior_kind)
    REFERENCES app_service.review_event(id,session_id,kind) ON DELETE CASCADE,
  ADD CONSTRAINT review_event_result_fk FOREIGN KEY(result_read_id) REFERENCES app_service.step_read_draft(read_id) ON DELETE CASCADE,
  ADD CONSTRAINT review_event_revision_fk FOREIGN KEY(linked_revision_id,session_id) REFERENCES app_service.review_revision(id,session_id) ON DELETE CASCADE,
  ADD CONSTRAINT review_event_rating_fk FOREIGN KEY(linked_rating_id) REFERENCES app_service.result_rating(id) ON DELETE CASCADE;
-- Backfill only new linkage columns; keep historic payload and timestamps unchanged.
ALTER TABLE app_service.review_event DISABLE TRIGGER review_event_keep;
UPDATE app_service.review_event e SET linked_record_id=s.record_id, linked_read_id=s.read_id
  FROM app_service.review_session s WHERE s.id=e.session_id AND e.linked_record_revision IS NOT NULL;
ALTER TABLE app_service.review_event ENABLE TRIGGER review_event_keep;
ALTER TABLE app_service.step_revision ADD CONSTRAINT review_step_revision_identity UNIQUE(record_id,revision,read_id);
ALTER TABLE app_service.review_event
  ADD CONSTRAINT review_record_link_shape CHECK ((linked_record_revision IS NULL) = (linked_record_id IS NULL) AND (linked_record_revision IS NULL) = (linked_read_id IS NULL)),
  ADD CONSTRAINT review_record_revision_fk FOREIGN KEY(linked_record_id,linked_record_revision,linked_read_id)
    REFERENCES app_service.step_revision(record_id,revision,read_id) DEFERRABLE INITIALLY DEFERRED;
CREATE FUNCTION app_service.review_event_fill_record() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.payload ? 'revision' THEN
    SELECT record_id,read_id INTO NEW.linked_record_id,NEW.linked_read_id FROM app_service.review_session WHERE id=NEW.session_id;
  ELSE NEW.linked_record_id=NULL; NEW.linked_read_id=NULL; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER review_event_fill_record BEFORE INSERT ON app_service.review_event FOR EACH ROW EXECUTE FUNCTION app_service.review_event_fill_record();
CREATE UNIQUE INDEX review_event_one_completion ON app_service.review_event(session_id) WHERE kind IN ('accepted_unchanged','corrected');
CREATE UNIQUE INDEX review_event_one_followup ON app_service.review_event(session_id,reference_event_id) WHERE kind='followup_satisfaction';

-- Compare semantic fields, not the historic delimiter-based digest or confirmation flags.
CREATE FUNCTION app_service.review_same_steps(a jsonb,b jsonb) RETURNS boolean LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN
  IF jsonb_typeof(a) IS DISTINCT FROM 'array' OR jsonb_typeof(b) IS DISTINCT FROM 'array' OR
     jsonb_array_length(a)=0 OR jsonb_array_length(a)<>jsonb_array_length(b) THEN RETURN false; END IF;
  RETURN NOT EXISTS (
    SELECT 1 FROM jsonb_array_elements(a) WITH ORDINALITY x(step,n)
      FULL JOIN jsonb_array_elements(b) WITH ORDINALITY y(step,n) ON x.n=y.n
     WHERE x.step->>'label' IS DISTINCT FROM y.step->>'label' OR
           (x.step->>'start_s')::numeric IS DISTINCT FROM (y.step->>'start_s')::numeric OR
           (x.step->>'end_s')::numeric IS DISTINCT FROM (y.step->>'end_s')::numeric
  );
END $$;
CREATE FUNCTION app_service.review_steps_valid(steps jsonb,duration numeric,tolerance numeric) RETURNS boolean LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE step jsonb; previous_end numeric:=0; start_time numeric; end_time numeric;
BEGIN
  IF jsonb_typeof(steps) IS DISTINCT FROM 'array' THEN RETURN false; END IF;
  IF jsonb_array_length(steps)<1 OR jsonb_array_length(steps)>100 THEN RETURN false; END IF;
  FOR step IN SELECT value FROM jsonb_array_elements(steps) LOOP
    IF jsonb_typeof(step->'label') IS DISTINCT FROM 'string' OR length(step->>'label')>60 OR length(regexp_replace(step->>'label','[[:space:]]','','g'))=0 OR
       jsonb_typeof(step->'start_s') IS DISTINCT FROM 'number' OR jsonb_typeof(step->'end_s') IS DISTINCT FROM 'number' THEN RETURN false; END IF;
    start_time=(step->>'start_s')::numeric;end_time=(step->>'end_s')::numeric;
    IF start_time<previous_end-0.000001 OR end_time<=start_time OR (duration IS NOT NULL AND end_time>duration+tolerance) THEN RETURN false; END IF;
    previous_end=end_time;
  END LOOP;
  RETURN true;
END $$;
CREATE FUNCTION app_service.review_completion_matches(p_session uuid,p_kind text,p_payload jsonb) RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE original jsonb; supplied jsonb; rec uuid; v_read_id uuid; duration numeric;
BEGIN
  SELECT s.record_id,s.read_id,d.steps,s.video_duration_s INTO rec,v_read_id,original,duration FROM app_service.review_session s
    JOIN app_service.step_read_draft d ON d.read_id=s.read_id WHERE s.id=p_session;
  IF p_payload ? 'revision' THEN
    SELECT steps INTO supplied FROM app_service.step_revision WHERE record_id=rec AND revision=(p_payload->>'revision')::int AND step_revision.read_id=v_read_id FOR SHARE;
  ELSIF p_payload ? 'review_revision_id' THEN
    SELECT steps INTO supplied FROM app_service.review_revision WHERE id=(p_payload->>'review_revision_id')::uuid AND session_id=p_session;
  ELSE supplied=p_payload->'accepted_steps'; END IF;
  IF supplied IS NULL OR original IS NULL OR NOT app_service.review_steps_valid(supplied,duration,CASE WHEN rec IS NULL THEN 0.5 ELSE 1 END) THEN RETURN false; END IF;
  RETURN app_service.review_same_steps(original,supplied) = (p_kind='accepted_unchanged');
END $$;
-- FKs alone cannot prove that a result reading belongs to the same person, nor that a linked rating is for that result.
CREATE FUNCTION app_service.review_event_owner_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE u uuid; original_read uuid; original_client text; next_client text; linked_user uuid; expected_read uuid; rec uuid;
BEGIN
  SELECT user_id,read_id,record_id INTO u,original_read,rec FROM app_service.review_session WHERE id=NEW.session_id;
  IF NEW.kind IN ('accepted_unchanged','corrected') AND NOT app_service.review_completion_matches(NEW.session_id,NEW.kind,NEW.payload) THEN
    RAISE EXCEPTION 'completion does not match the immutable draft and revision' USING ERRCODE='check_violation';
  END IF;
  IF NEW.kind IN ('accepted_unchanged','corrected') AND NEW.payload ? 'revision' AND NOT EXISTS (
    SELECT 1 FROM app_service.step_revision WHERE record_id=rec AND revision=(NEW.payload->>'revision')::int AND read_id=original_read) THEN
    RAISE EXCEPTION 'record revision does not match review' USING ERRCODE='check_violation';
  END IF;
  IF NEW.kind='relabel_result' THEN
    SELECT r.user_id,coalesce(d.record_client_id,r.record_client_id) INTO linked_user,next_client
      FROM app_service.step_read r JOIN app_service.step_read_draft d ON d.read_id=r.id WHERE r.id=(NEW.payload->>'result_read_id')::uuid;
    SELECT coalesce(d.record_client_id,r.record_client_id) INTO original_client
      FROM app_service.step_read r JOIN app_service.step_read_draft d ON d.read_id=r.id WHERE r.id=original_read;
    IF linked_user IS NULL OR linked_user<>u OR (NEW.payload->>'result_read_id')::uuid=original_read OR
       (original_client IS NOT NULL AND next_client IS NOT NULL AND original_client<>next_client) THEN
      RAISE EXCEPTION 'relabel result owner or record identity mismatch' USING ERRCODE='check_violation';
    END IF;
  END IF;
  IF NEW.kind='followup_satisfaction' AND NEW.payload ? 'rating_id' THEN
    SELECT (payload->>'result_read_id')::uuid INTO expected_read FROM app_service.review_event
      WHERE id=(NEW.payload->>'reference_event_id')::uuid AND session_id=NEW.session_id AND kind='relabel_result';
    IF NOT EXISTS (SELECT 1 FROM app_service.result_rating WHERE id=(NEW.payload->>'rating_id')::uuid
                   AND user_id=u AND record_id=rec AND read_id=expected_read) THEN
      RAISE EXCEPTION 'rating does not match review result' USING ERRCODE='check_violation';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER review_event_owner_guard BEFORE INSERT ON app_service.review_event FOR EACH ROW EXECUTE FUNCTION app_service.review_event_owner_guard();
-- Validate existing rows through the same ownership rule without mutating their payloads.
DO $$
DECLARE e record; u uuid; original_read uuid; rec uuid; original_client text; next_client text; linked_user uuid; expected_read uuid;
BEGIN
  FOR e IN SELECT * FROM app_service.review_event LOOP
    SELECT user_id,read_id,record_id INTO u,original_read,rec FROM app_service.review_session WHERE id=e.session_id;
    IF e.kind IN ('accepted_unchanged','corrected') AND NOT app_service.review_completion_matches(e.session_id,e.kind,e.payload) THEN
      RAISE EXCEPTION 'existing completion does not match draft and revision' USING ERRCODE='check_violation';
    END IF;
    IF e.kind IN ('accepted_unchanged','corrected') AND e.linked_record_revision IS NOT NULL AND NOT EXISTS (
      SELECT 1 FROM app_service.step_revision WHERE record_id=rec AND revision=e.linked_record_revision AND read_id=original_read) THEN
      RAISE EXCEPTION 'existing record revision does not match review' USING ERRCODE='check_violation';
    END IF;
    IF e.kind='relabel_result' THEN
      SELECT r.user_id,coalesce(d.record_client_id,r.record_client_id) INTO linked_user,next_client FROM app_service.step_read r JOIN app_service.step_read_draft d ON d.read_id=r.id WHERE r.id=e.result_read_id;
      SELECT coalesce(d.record_client_id,r.record_client_id) INTO original_client FROM app_service.step_read r JOIN app_service.step_read_draft d ON d.read_id=r.id WHERE r.id=original_read;
      IF linked_user IS NULL OR linked_user<>u OR e.result_read_id=original_read OR (original_client IS NOT NULL AND next_client IS NOT NULL AND original_client<>next_client) THEN
        RAISE EXCEPTION 'existing relabel result owner or record mismatch' USING ERRCODE='check_violation';
      END IF;
    ELSIF e.linked_rating_id IS NOT NULL THEN
      SELECT result_read_id INTO expected_read FROM app_service.review_event WHERE id=e.reference_event_id AND session_id=e.session_id AND kind='relabel_result';
      IF NOT EXISTS (SELECT 1 FROM app_service.result_rating WHERE id=e.linked_rating_id AND user_id=u AND record_id=rec AND read_id=expected_read) THEN
        RAISE EXCEPTION 'existing rating does not match review result' USING ERRCODE='check_violation';
      END IF;
    END IF;
  END LOOP;
END $$;


-- A review may only bind a draft, record, and predecessor belonging to the same user and reading.
CREATE FUNCTION app_service.review_session_owner_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM app_service.step_read WHERE id=NEW.read_id AND user_id=NEW.user_id) OR
     (NEW.record_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM app_service.record WHERE id=NEW.record_id AND user_id=NEW.user_id)) OR
     (NEW.previous_review_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM app_service.review_session p WHERE p.id=NEW.previous_review_id AND p.user_id=NEW.user_id AND p.read_id=NEW.read_id AND EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.session_id=p.id AND e.kind IN ('accepted_unchanged','corrected')))) THEN
    RAISE EXCEPTION 'review owner or predecessor mismatch' USING ERRCODE='check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER review_session_owner_guard BEFORE INSERT ON app_service.review_session FOR EACH ROW EXECUTE FUNCTION app_service.review_session_owner_guard();
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM app_service.review_session s LEFT JOIN app_service.step_read r ON r.id=s.read_id
             LEFT JOIN app_service.record rec ON rec.id=s.record_id LEFT JOIN app_service.review_session p ON p.id=s.previous_review_id
             WHERE r.user_id IS DISTINCT FROM s.user_id OR (s.record_id IS NOT NULL AND rec.user_id IS DISTINCT FROM s.user_id)
                OR (s.previous_review_id IS NOT NULL AND (p.user_id IS DISTINCT FROM s.user_id OR p.read_id IS DISTINCT FROM s.read_id OR NOT EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.session_id=p.id AND e.kind IN ('accepted_unchanged','corrected'))))) THEN
    RAISE EXCEPTION 'existing review owner or predecessor mismatch' USING ERRCODE='check_violation';
  END IF;
END $$;



-- A referenced revision cannot be modified; the deferred FK also protects deletion.
-- Completion reads acquire FOR SHARE, so a concurrent delete/update waits for the event transaction.
CREATE FUNCTION app_service.review_referenced_step_keep() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM app_service.review_event e JOIN app_service.review_session s ON s.id=e.session_id
              WHERE s.record_id=OLD.record_id AND e.linked_record_revision=OLD.revision) THEN
    RAISE EXCEPTION 'step revision is referenced by a review' USING ERRCODE='check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER review_referenced_step_keep BEFORE UPDATE ON app_service.step_revision
  FOR EACH ROW EXECUTE FUNCTION app_service.review_referenced_step_keep();

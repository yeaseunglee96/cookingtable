-- A campaign reserves planned videos before filming. The counter is serialized by its row lock.
CREATE TABLE app_service.participation_capacity (
  campaign_id text PRIMARY KEY,
  capacity int NOT NULL DEFAULT 90 CHECK (capacity = 90),
  reserved_count int NOT NULL DEFAULT 0 CHECK (reserved_count BETWEEN 0 AND 90)
);
ALTER TABLE app_service.participation_registration
  ADD COLUMN planned_video_count int CHECK (planned_video_count BETWEEN 1 AND 3);
CREATE TABLE app_service.participation_contact (
  registration_id uuid PRIMARY KEY REFERENCES app_service.participation_registration(id) ON DELETE CASCADE,
  key_id text NOT NULL,
  nonce bytea NOT NULL CHECK (octet_length(nonce)=12),
  ciphertext bytea NOT NULL,
  created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE app_service.participation_record (
  registration_id uuid NOT NULL REFERENCES app_service.participation_registration(id) ON DELETE CASCADE,
  record_id uuid NOT NULL REFERENCES app_service.record(id) ON DELETE CASCADE,
  linked_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (registration_id, record_id),
  UNIQUE (record_id)
);
CREATE INDEX participation_registration_campaign ON app_service.participation_registration(campaign_id);
CREATE TABLE app_service.participation_selection (
  registration_id uuid PRIMARY KEY REFERENCES app_service.participation_registration(id) ON DELETE CASCADE,
  selected_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  selected_by text NOT NULL,
  evidence_type text NOT NULL CHECK (evidence_type IN ('rating','review')),
  evidence_id uuid NOT NULL,
  reason text NOT NULL CHECK (char_length(reason) BETWEEN 10 AND 1000)
);
CREATE TABLE app_service.participation_selection_event (
  id bigserial PRIMARY KEY,
  -- Keep the audit trail after account withdrawal deletes the registration.
  registration_id uuid NOT NULL,
  action text NOT NULL CHECK (action IN ('selected','cancelled')),
  actor text NOT NULL,
  evidence_type text,
  evidence_id uuid,
  reason text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- Independent research history: account/record deletion must not erase the consented work.
-- The random registration UUID is the only participant key; contacts and auth IDs are excluded.
CREATE TABLE app_service.participation_research_event (
  id bigserial PRIMARY KEY,
  participation_id uuid NOT NULL,
  record_id uuid,
  source_table text NOT NULL,
  source_id text NOT NULL,
  payload jsonb NOT NULL,
  captured_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX participation_research_by_participant ON app_service.participation_research_event(participation_id,id);

-- Only declared research fields enter the durable copy. Future source columns do not enter automatically.
CREATE FUNCTION app_service.participation_payload(kind text,p jsonb) RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$
SELECT CASE kind
 WHEN 'record' THEN jsonb_build_object('id',p->'id','client_id',p->'client_id','dish',p->'dish','recorded_on',p->'recorded_on','duration_s',p->'duration_s','request_id',p->'request_id','created_at',p->'created_at')
 WHEN 'record_video' THEN jsonb_build_object('upload_id',p->'upload_id','record_id',p->'record_id','size_bytes',p->'size_bytes','sha256',p->'sha256','registered_at',p->'registered_at','finalized_at',p->'finalized_at','superseded_at',p->'superseded_at','purged_at',p->'purged_at','purge_reason',p->'purge_reason','purpose',p->'purpose','campaign_id',p->'campaign_id')
 WHEN 'step_revision' THEN jsonb_build_object('record_id',p->'record_id','revision',p->'revision','analyzer',p->'analyzer','steps',p->'steps','fixed_count',p->'fixed_count','submitted_at',p->'submitted_at','read_id',p->'read_id','confirm_mode',p->'confirm_mode')
 WHEN 'result_rating' THEN jsonb_build_object('id',p->'id','record_id',p->'record_id','read_id',p->'read_id','rating_schema',p->'rating_schema','score',p->'score','scale',p->'scale','segment_score',p->'segment_score','label_score',p->'label_score','rated_revision',p->'rated_revision','draft_steps',p->'draft_steps','edits',p->'edits','rated_at',p->'rated_at','model',p->'model','analyzer',p->'analyzer','request_id',p->'request_id','source',p->'source','train_consent_at_rating',p->'train_consent_at_rating')
 WHEN 'step_read' THEN jsonb_build_object('id',p->'id','record_client_id',p->'record_client_id','requested_model',p->'requested_model','model',p->'model','effort',p->'effort','prompt_version',p->'prompt_version','prompt_sha256',p->'prompt_sha256','seconds',p->'seconds','frames',p->'frames','every_s',p->'every_s','state',p->'state','read_at',p->'read_at','finished_at',p->'finished_at','adapter',p->'adapter','frame_width_px',p->'frame_width_px','build_id',p->'build_id')
 WHEN 'step_read_draft' THEN jsonb_build_object('read_id',p->'read_id','steps',p->'steps','steps_sha256',p->'steps_sha256','postprocess_version',p->'postprocess_version','record_client_id',p->'record_client_id','shown_at',p->'shown_at')
 WHEN 'step_read_log' THEN jsonb_build_object('read_id',p->'read_id','seconds',p->'seconds','recipe',p->'recipe','ko',p->'ko','ingredients',p->'ingredients','ingredients_source',p->'ingredients_source','created_at',p->'created_at')
 WHEN 'review_session' THEN jsonb_build_object('id',p->'id','record_id',p->'record_id','read_id',p->'read_id','video_sha256',p->'video_sha256','video_size_bytes',p->'video_size_bytes','video_identity_source',p->'video_identity_source','video_duration_s',p->'video_duration_s','client_observed_at',p->'client_observed_at','previous_review_id',p->'previous_review_id','created_at',p->'created_at')
 WHEN 'review_event' THEN jsonb_build_object('id',p->'id','session_id',p->'session_id','kind',p->'kind','payload',p->'payload','reference_event_id',p->'reference_event_id','result_read_id',p->'result_read_id','linked_revision_id',p->'linked_revision_id','linked_record_revision',p->'linked_record_revision','linked_rating_id',p->'linked_rating_id','linked_record_id',p->'linked_record_id','linked_read_id',p->'linked_read_id','received_at',p->'received_at')
 WHEN 'review_revision' THEN jsonb_build_object('id',p->'id','session_id',p->'session_id','client_revision_id',p->'client_revision_id','parent_revision_id',p->'parent_revision_id','changes',p->'changes','steps',p->'steps','created_at',p->'created_at')
 WHEN 'review_frame_evidence' THEN jsonb_build_object('id',p->'id','review_id',p->'review_id','record_id',p->'record_id','upload_id',p->'upload_id','video_sha256',p->'video_sha256','size_bytes',p->'size_bytes','pts_sha256',p->'pts_sha256','original_pts',p->'original_pts','frame_count',p->'frame_count')
 WHEN 'review_video_claim' THEN jsonb_build_object('review_id',p->'review_id','video_sha256',p->'video_sha256','video_size_bytes',p->'video_size_bytes','received_at',p->'received_at')
 ELSE '{}'::jsonb END
$$;

CREATE FUNCTION app_service.participation_capture() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE rid uuid; review_id uuid; read_key uuid; body jsonb;
BEGIN
  body := app_service.participation_payload(TG_TABLE_NAME,to_jsonb(NEW));
  CASE TG_TABLE_NAME
    WHEN 'record' THEN rid := NEW.id;
    WHEN 'record_video' THEN rid := NEW.record_id;
    WHEN 'step_revision' THEN rid := NEW.record_id;
    WHEN 'result_rating' THEN rid := NEW.record_id;
    WHEN 'review_session' THEN rid := NEW.record_id; read_key := NEW.read_id;
    WHEN 'review_frame_evidence' THEN rid := NEW.record_id;
    WHEN 'step_read' THEN read_key := NEW.id;
    WHEN 'step_read_draft' THEN read_key := NEW.read_id;
    WHEN 'step_read_log' THEN read_key := NEW.read_id;
    WHEN 'review_event' THEN review_id := NEW.session_id;
    WHEN 'review_revision' THEN review_id := NEW.session_id;
    WHEN 'review_video_claim' THEN review_id := NEW.review_id;
  END CASE;
  IF review_id IS NOT NULL THEN
    SELECT rs.record_id,rs.read_id INTO rid,read_key FROM app_service.review_session rs WHERE rs.id=review_id;
  END IF;
  IF rid IS NULL AND read_key IS NOT NULL THEN
    SELECT rec.id INTO rid FROM app_service.step_read sr JOIN app_service.record rec
      ON rec.user_id=sr.user_id AND rec.client_id=sr.record_client_id WHERE sr.id=read_key;
  END IF;
  IF rid IS NOT NULL THEN
    INSERT INTO app_service.participation_research_event(participation_id,record_id,source_table,source_id,payload)
      SELECT pr.registration_id,rid,TG_TABLE_NAME,coalesce(body->>'id',body->>'upload_id',body->>'read_id',body->>'review_id',body->>'client_event_id',rid::text),body
        FROM app_service.participation_record pr WHERE pr.record_id=rid;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER participation_capture_record AFTER INSERT OR UPDATE ON app_service.record FOR EACH ROW EXECUTE FUNCTION app_service.participation_capture();
CREATE TRIGGER participation_capture_video AFTER INSERT OR UPDATE ON app_service.record_video FOR EACH ROW EXECUTE FUNCTION app_service.participation_capture();
CREATE TRIGGER participation_capture_steps AFTER INSERT ON app_service.step_revision FOR EACH ROW EXECUTE FUNCTION app_service.participation_capture();
CREATE TRIGGER participation_capture_rating AFTER INSERT ON app_service.result_rating FOR EACH ROW EXECUTE FUNCTION app_service.participation_capture();
CREATE TRIGGER participation_capture_read AFTER INSERT OR UPDATE ON app_service.step_read FOR EACH ROW EXECUTE FUNCTION app_service.participation_capture();
CREATE TRIGGER participation_capture_draft AFTER INSERT ON app_service.step_read_draft FOR EACH ROW EXECUTE FUNCTION app_service.participation_capture();
CREATE TRIGGER participation_capture_read_log AFTER INSERT ON app_service.step_read_log FOR EACH ROW EXECUTE FUNCTION app_service.participation_capture();
CREATE TRIGGER participation_capture_review AFTER INSERT ON app_service.review_session FOR EACH ROW EXECUTE FUNCTION app_service.participation_capture();
CREATE TRIGGER participation_capture_review_event AFTER INSERT ON app_service.review_event FOR EACH ROW EXECUTE FUNCTION app_service.participation_capture();
CREATE TRIGGER participation_capture_review_revision AFTER INSERT ON app_service.review_revision FOR EACH ROW EXECUTE FUNCTION app_service.participation_capture();
CREATE TRIGGER participation_capture_review_frames AFTER INSERT ON app_service.review_frame_evidence FOR EACH ROW EXECUTE FUNCTION app_service.participation_capture();
CREATE TRIGGER participation_capture_review_video AFTER INSERT ON app_service.review_video_claim FOR EACH ROW EXECUTE FUNCTION app_service.participation_capture();

-- Capture work made between filming and attaching the record to the reservation.
CREATE FUNCTION app_service.participation_backfill(pid uuid,rid uuid) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO app_service.participation_research_event(participation_id,record_id,source_table,source_id,payload)
    SELECT pid,rid,'record',r.id::text,app_service.participation_payload('record',to_jsonb(r)) FROM app_service.record r WHERE r.id=rid;
  INSERT INTO app_service.participation_research_event(participation_id,record_id,source_table,source_id,payload)
    SELECT pid,rid,'record_video',v.upload_id::text,app_service.participation_payload('record_video',to_jsonb(v)) FROM app_service.record_video v WHERE v.record_id=rid;
  INSERT INTO app_service.participation_research_event(participation_id,record_id,source_table,source_id,payload)
    SELECT pid,rid,'step_revision',s.revision::text,app_service.participation_payload('step_revision',to_jsonb(s)) FROM app_service.step_revision s WHERE s.record_id=rid;
  INSERT INTO app_service.participation_research_event(participation_id,record_id,source_table,source_id,payload)
    SELECT pid,rid,'result_rating',x.id::text,app_service.participation_payload('result_rating',to_jsonb(x)) FROM app_service.result_rating x WHERE x.record_id=rid;
  INSERT INTO app_service.participation_research_event(participation_id,record_id,source_table,source_id,payload)
    SELECT pid,rid,'step_read',x.id::text,app_service.participation_payload('step_read',to_jsonb(x)) FROM app_service.step_read x JOIN app_service.record r ON r.user_id=x.user_id AND r.client_id=x.record_client_id WHERE r.id=rid;
  INSERT INTO app_service.participation_research_event(participation_id,record_id,source_table,source_id,payload)
    SELECT pid,rid,'step_read_draft',d.read_id::text,app_service.participation_payload('step_read_draft',to_jsonb(d)) FROM app_service.step_read_draft d JOIN app_service.step_read x ON x.id=d.read_id JOIN app_service.record r ON r.user_id=x.user_id AND r.client_id=x.record_client_id WHERE r.id=rid;
  INSERT INTO app_service.participation_research_event(participation_id,record_id,source_table,source_id,payload)
    SELECT pid,rid,'step_read_log',l.read_id::text,app_service.participation_payload('step_read_log',to_jsonb(l)) FROM app_service.step_read_log l JOIN app_service.step_read x ON x.id=l.read_id JOIN app_service.record r ON r.user_id=x.user_id AND r.client_id=x.record_client_id WHERE r.id=rid;
  INSERT INTO app_service.participation_research_event(participation_id,record_id,source_table,source_id,payload)
    SELECT pid,rid,'review_session',x.id::text,app_service.participation_payload('review_session',to_jsonb(x)) FROM app_service.review_session x WHERE x.record_id=rid OR x.read_id IN (SELECT x2.id FROM app_service.step_read x2 JOIN app_service.record r ON r.user_id=x2.user_id AND r.client_id=x2.record_client_id WHERE r.id=rid);
  INSERT INTO app_service.participation_research_event(participation_id,record_id,source_table,source_id,payload)
    SELECT pid,rid,'review_event',e.id::text,app_service.participation_payload('review_event',to_jsonb(e)) FROM app_service.review_event e JOIN app_service.review_session x ON x.id=e.session_id WHERE x.record_id=rid OR x.read_id IN (SELECT x2.id FROM app_service.step_read x2 JOIN app_service.record r ON r.user_id=x2.user_id AND r.client_id=x2.record_client_id WHERE r.id=rid);
  INSERT INTO app_service.participation_research_event(participation_id,record_id,source_table,source_id,payload)
    SELECT pid,rid,'review_revision',v.id::text,app_service.participation_payload('review_revision',to_jsonb(v)) FROM app_service.review_revision v JOIN app_service.review_session x ON x.id=v.session_id WHERE x.record_id=rid OR x.read_id IN (SELECT x2.id FROM app_service.step_read x2 JOIN app_service.record r ON r.user_id=x2.user_id AND r.client_id=x2.record_client_id WHERE r.id=rid);
  INSERT INTO app_service.participation_research_event(participation_id,record_id,source_table,source_id,payload)
    SELECT pid,rid,'review_frame_evidence',f.id::text,app_service.participation_payload('review_frame_evidence',to_jsonb(f)) FROM app_service.review_frame_evidence f WHERE f.record_id=rid;
  INSERT INTO app_service.participation_research_event(participation_id,record_id,source_table,source_id,payload)
    SELECT pid,rid,'review_video_claim',c.review_id::text,app_service.participation_payload('review_video_claim',to_jsonb(c)) FROM app_service.review_video_claim c JOIN app_service.review_session x ON x.id=c.review_id WHERE x.record_id=rid OR x.read_id IN (SELECT x2.id FROM app_service.step_read x2 JOIN app_service.record r ON r.user_id=x2.user_id AND r.client_id=x2.record_client_id WHERE r.id=rid);
END $$;

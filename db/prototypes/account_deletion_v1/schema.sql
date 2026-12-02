-- 계정 삭제 설계안 v1 (S15P31E109-522). 운영 마이그레이션이 아니라 검증용 설계안이다.
-- 장효준 2026-11-09 검토: 앱은 앱 DB와 로그인 DB만 지우고 분석 요청 DB·업로드 파일은 빠지며, 중간에 실패하면 일부만 지워진다.
--
-- 실제로 옮길 때는 서비스마다 자기 DB에 다음 Flyway 번호로 나눠 넣는다.
--   ① auth_service 부분 → 로그인 DB (조정자: 삭제 요청과 단계별 상태)
--   ② app_service 부분 → 앱 DB (차단 표와 지우기 함수)
--   ③ robotable_service 부분 → 분석 요청 DB (차단 표, 지우기 함수, 파일 삭제 대기열)
-- 이 검사에서는 세 스키마를 한 DB에 올려 시험한다. 서비스 사이 호출은 check.mjs가 흉내 낸다.
--
-- 원칙
--  1. 삭제 요청은 서버에 먼저 기록한다. 휴대폰이 꺼지거나 앱을 지워도 서버가 끝까지 이어 간다.
--  2. 먼저 모든 서비스에서 그 사람을 차단(tombstone)하고, 그다음에 지운다. 차단 뒤에는 남은 1시간짜리 접근 토큰으로도
--     새 데이터를 만들 수 없으므로, 지운 뒤에 데이터가 다시 생기지 않는다.
--  3. 단계마다 상태·시도 횟수·다음 시도 시각을 남기고 실패하면 다시 한다. 지우기는 몇 번을 다시 해도 결과가 같다.
--  4. 파일은 DB 행을 지울 때 삭제 대기열에 넣고, 실제로 없어진 것을 확인한 뒤에만 그 단계를 끝낸다.
--  5. 로그인 연결(owner_link)은 맨 마지막에 지운다. 지우는 동안 같은 소셜 계정으로 다시 로그인하면 거절한다.

-- ───────────────────────── ① 로그인 DB: 조정자 ─────────────────────────
CREATE TABLE auth_service.deletion_request (
  id            uuid PRIMARY KEY,
  owner_id      uuid NOT NULL,
  state         text NOT NULL DEFAULT 'running' CHECK (state IN ('running', 'done')),
  requested_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  done_at       timestamptz,
  CHECK ((state = 'done') = (done_at IS NOT NULL))
);
-- 한 사람에게 진행 중인 삭제는 하나뿐이다. 두 번 눌러도, 두 기기에서 동시에 눌러도 한 줄만 남는다.
CREATE UNIQUE INDEX deletion_request_one_running ON auth_service.deletion_request(owner_id) WHERE state = 'running';

-- 단계: 같은 순번(ord)끼리는 순서가 없고, 앞 순번이 모두 끝나야 다음 순번을 시작한다.
CREATE TABLE auth_service.deletion_step (
  request_id       uuid NOT NULL REFERENCES auth_service.deletion_request(id),
  step             text NOT NULL CHECK (step IN ('block_app', 'block_request', 'purge_app', 'purge_request', 'purge_auth')),
  ord              smallint NOT NULL CHECK (ord BETWEEN 1 AND 3),
  state            text NOT NULL DEFAULT 'pending' CHECK (state IN ('pending', 'done')),
  attempts         int NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  next_attempt_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  lease_epoch      int NOT NULL DEFAULT 0,          -- 처리기가 맡을 때마다 1씩 오른다. 늦게 온 결과는 이 값으로 걸러 낸다
  leased_by        text,
  lease_until      timestamptz,
  last_error       text CHECK (char_length(last_error) <= 200),   -- 오류 코드만(사람 정보·응답 원문을 넣지 않는다)
  done_at          timestamptz,
  PRIMARY KEY (request_id, step),
  CHECK ((state = 'done') = (done_at IS NOT NULL))
);

-- 삭제 요청: 진행 중인 것이 있으면 그것을, 없으면 새로 만든다. 같은 트랜잭션에서 갱신 토큰을 모두 끊어
-- 더는 새 접근 토큰이 나가지 않게 한다(남은 접근 토큰은 각 서비스의 차단 표가 막는다).
CREATE FUNCTION auth_service.request_deletion(p_owner uuid, p_id uuid, p_now timestamptz DEFAULT clock_timestamp())
RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE v uuid;
BEGIN
  SELECT id INTO v FROM auth_service.deletion_request WHERE owner_id = p_owner AND state = 'running';
  IF v IS NOT NULL THEN RETURN v; END IF;
  BEGIN
    INSERT INTO auth_service.deletion_request(id, owner_id, requested_at) VALUES (p_id, p_owner, p_now);
  EXCEPTION WHEN unique_violation THEN   -- 다른 연결이 방금 만들었다
    SELECT id INTO v FROM auth_service.deletion_request WHERE owner_id = p_owner AND state = 'running';
    RETURN v;
  END;
  INSERT INTO auth_service.deletion_step(request_id, step, ord, next_attempt_at) VALUES
    (p_id, 'block_app', 1, p_now), (p_id, 'block_request', 1, p_now),
    (p_id, 'purge_app', 2, p_now), (p_id, 'purge_request', 2, p_now),
    (p_id, 'purge_auth', 3, p_now);
  UPDATE auth_service.refresh_token SET revoked_at = p_now WHERE owner_id = p_owner AND revoked_at IS NULL;
  DELETE FROM auth_service.app_login_code WHERE owner_id = p_owner;
  RETURN p_id;
END $$;

-- 처리기 하나가 할 일 하나를 맡는다. 앞 순번이 다 끝났고, 다시 할 시각이 됐고, 다른 처리기가 맡고 있지 않은 단계.
-- SKIP LOCKED로 처리기 여럿이 동시에 돌아도 같은 단계를 둘이 맡지 않는다.
CREATE FUNCTION auth_service.claim_deletion_step(p_worker text, p_now timestamptz, p_lease_s int DEFAULT 60)
RETURNS TABLE (request_id uuid, step text, owner_id uuid, lease_epoch int) LANGUAGE plpgsql AS $$
DECLARE r record;
BEGIN
  SELECT s.request_id, s.step INTO r
    FROM auth_service.deletion_step s JOIN auth_service.deletion_request q ON q.id = s.request_id
   WHERE s.state = 'pending' AND q.state = 'running' AND s.next_attempt_at <= p_now
     AND (s.lease_until IS NULL OR s.lease_until <= p_now)
     AND NOT EXISTS (SELECT 1 FROM auth_service.deletion_step e
                      WHERE e.request_id = s.request_id AND e.ord < s.ord AND e.state <> 'done')
   ORDER BY q.requested_at, s.ord, s.step
   LIMIT 1 FOR UPDATE OF s SKIP LOCKED;
  IF NOT FOUND THEN RETURN; END IF;
  RETURN QUERY
    UPDATE auth_service.deletion_step s
       SET lease_epoch = s.lease_epoch + 1, leased_by = p_worker, lease_until = p_now + make_interval(secs => p_lease_s),
           attempts = s.attempts + 1
      FROM auth_service.deletion_request q
     WHERE s.request_id = r.request_id AND s.step = r.step AND q.id = s.request_id
    RETURNING s.request_id, s.step, q.owner_id, s.lease_epoch;
END $$;

-- 결과 기록. 맡은 번호(lease_epoch)가 지금 번호와 다르면 늦게 온 결과라 거절한다.
-- 실패면 10초 → 20초 → … 최대 1시간 뒤에 다시 한다. 모든 단계가 끝나면 요청을 끝낸다.
CREATE FUNCTION auth_service.finish_deletion_step(p_request uuid, p_step text, p_epoch int, p_ok boolean, p_error text, p_now timestamptz)
RETURNS text LANGUAGE plpgsql AS $$
DECLARE s auth_service.deletion_step;
BEGIN
  SELECT * INTO s FROM auth_service.deletion_step WHERE request_id = p_request AND step = p_step FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'no_such_step'; END IF;
  IF s.state = 'done' THEN RETURN 'already_done'; END IF;
  IF s.lease_epoch <> p_epoch THEN RAISE EXCEPTION 'stale_lease' USING ERRCODE = 'serialization_failure'; END IF;
  IF p_ok THEN
    UPDATE auth_service.deletion_step SET state = 'done', done_at = p_now, leased_by = NULL, lease_until = NULL, last_error = NULL
     WHERE request_id = p_request AND step = p_step;
    IF NOT EXISTS (SELECT 1 FROM auth_service.deletion_step WHERE request_id = p_request AND state <> 'done') THEN
      UPDATE auth_service.deletion_request SET state = 'done', done_at = p_now WHERE id = p_request;
      RETURN 'request_done';
    END IF;
    RETURN 'step_done';
  END IF;
  UPDATE auth_service.deletion_step
     SET next_attempt_at = p_now + least(interval '1 hour', interval '10 seconds' * power(2, s.attempts - 1)),
         leased_by = NULL, lease_until = NULL, last_error = left(coalesce(p_error, 'unknown'), 200)
   WHERE request_id = p_request AND step = p_step;
  RETURN 'retry_later';
END $$;

-- 로그인 콜백이 부른다. 지우는 중인 사람은 다시 로그인할 수 없다(끝나면 owner_link가 없어 새 계정이 된다).
CREATE FUNCTION auth_service.login_blocked(p_owner uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM auth_service.deletion_request WHERE owner_id = p_owner AND state = 'running') $$;

-- 마지막 단계(로그인 서비스 자기 DB). 삭제 요청 기록은 남긴다: 백업을 복원했을 때 다시 지우는 근거다.
CREATE FUNCTION auth_service.purge_owner(p_owner uuid) RETURNS text LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM auth_service.app_login_code WHERE owner_id = p_owner;
  DELETE FROM auth_service.refresh_token WHERE owner_id = p_owner;
  DELETE FROM auth_service.owner_link WHERE owner_id = p_owner;
  RETURN 'done';
END $$;

-- 운영자가 볼 곳: 오래 걸리거나 여러 번 실패한 삭제. 사람 정보 없이 단계와 오류 코드만 보인다.
CREATE VIEW auth_service.deletion_stuck AS
SELECT q.id AS request_id, q.requested_at, s.step, s.attempts, s.last_error, s.next_attempt_at
  FROM auth_service.deletion_request q JOIN auth_service.deletion_step s ON s.request_id = q.id
 WHERE q.state = 'running' AND s.state = 'pending' AND (s.attempts >= 8 OR q.requested_at < clock_timestamp() - interval '24 hours');

-- ───────────────────────── ② 앱 DB ─────────────────────────
-- 차단 표. 이 표에 있는 owner_id는 API가 410(account_deleted)으로 거절하고, DB도 새 사용자 행을 막는다.
CREATE TABLE app_service.owner_tombstone (
  owner_id    text PRIMARY KEY,
  blocked_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  purged_at   timestamptz
);
CREATE FUNCTION app_service.owner_blocked(p_owner text) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM app_service.owner_tombstone WHERE owner_id = p_owner) $$;
CREATE FUNCTION app_service.block_owner(p_owner text) RETURNS text LANGUAGE sql AS $$
  INSERT INTO app_service.owner_tombstone(owner_id) VALUES (p_owner) ON CONFLICT DO NOTHING; SELECT 'done' $$;

-- 차단된 사람의 사용자 행이 다시 생기지 않게 DB가 막는다(지운 뒤 늦게 도착한 요청 대비).
CREATE FUNCTION app_service.refuse_blocked_owner() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF app_service.owner_blocked(NEW.owner_id) THEN RAISE EXCEPTION 'account_deleted' USING ERRCODE = 'insufficient_privilege'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER app_user_not_blocked BEFORE INSERT ON app_service.app_user FOR EACH ROW EXECUTE FUNCTION app_service.refuse_blocked_owner();

-- 지금의 DELETE /me(AppApi.deleteMe)와 같은 범위. 차단이 먼저 돼 있어야 한다. 몇 번을 불러도 결과가 같다.
-- 리워드(!386, V10)가 들어오면 원장은 세법상 보존을 위해 가명 처리하는 줄이 여기에 더해진다.
CREATE FUNCTION app_service.purge_owner(p_owner text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE u uuid;
BEGIN
  IF NOT app_service.owner_blocked(p_owner) THEN RAISE EXCEPTION 'not_blocked'; END IF;
  SELECT id INTO u FROM app_service.app_user WHERE owner_id = p_owner;
  IF u IS NOT NULL THEN
    DELETE FROM app_service.publish_link WHERE user_id = u;
    DELETE FROM app_service.publish_post WHERE user_id = u;
    DELETE FROM app_service.publish_media WHERE user_id = u;
    DELETE FROM app_service.read_usage WHERE user_id = u;
    DELETE FROM app_service.consent_event WHERE record_id IN (SELECT id FROM app_service.record WHERE user_id = u);
    DELETE FROM app_service.step_revision WHERE record_id IN (SELECT id FROM app_service.record WHERE user_id = u);
    DELETE FROM app_service.score_event WHERE user_id = u;
    DELETE FROM app_service.record WHERE user_id = u;
    DELETE FROM app_service.follow WHERE user_id = u;
    DELETE FROM app_service.friendship WHERE user_id = u OR friend_id = u;
    DELETE FROM app_service.friend_code WHERE user_id = u;
    DELETE FROM app_service.app_user WHERE id = u;
  END IF;
  UPDATE app_service.owner_tombstone SET purged_at = coalesce(purged_at, clock_timestamp()) WHERE owner_id = p_owner;
  RETURN 'done';
END $$;

-- ───────────────────────── ③ 분석 요청 DB ─────────────────────────
CREATE TABLE robotable_service.owner_tombstone (
  owner_id    text PRIMARY KEY,
  blocked_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  rows_purged_at timestamptz,          -- DB 행을 지운 시각
  purged_at   timestamptz              -- 파일까지 모두 없어진 것을 확인한 시각
);
CREATE FUNCTION robotable_service.owner_blocked(p_owner text) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM robotable_service.owner_tombstone WHERE owner_id = p_owner) $$;
CREATE FUNCTION robotable_service.block_owner(p_owner text) RETURNS text LANGUAGE sql AS $$
  INSERT INTO robotable_service.owner_tombstone(owner_id) VALUES (p_owner) ON CONFLICT DO NOTHING; SELECT 'done' $$;
CREATE FUNCTION robotable_service.refuse_blocked_owner() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF robotable_service.owner_blocked(NEW.owner_id) THEN RAISE EXCEPTION 'account_deleted' USING ERRCODE = 'insufficient_privilege'; END IF;
  RETURN NEW;
END $$;
-- 사람이 새로 만드는 뿌리 행 세 가지. 나머지 행은 모두 이 뿌리에 매달려 있다.
CREATE TRIGGER request_not_blocked BEFORE INSERT ON robotable_service.request FOR EACH ROW EXECUTE FUNCTION robotable_service.refuse_blocked_owner();
CREATE TRIGGER media_input_not_blocked BEFORE INSERT ON robotable_service.media_input FOR EACH ROW EXECUTE FUNCTION robotable_service.refuse_blocked_owner();
CREATE TRIGGER upload_session_not_blocked BEFORE INSERT ON robotable_service.upload_session FOR EACH ROW EXECUTE FUNCTION robotable_service.refuse_blocked_owner();

-- 파일 삭제 대기열. 파일 처리기가 지우고, 실제로 없어진 것을 확인한 뒤 deleted_at을 채운다.
-- file_ref: 'input/<media_input id>'(한 파일), 'upload/<upload_session id>'(조각 폴더), 'artifact/<artifact id>'(결과 파일)
CREATE TABLE robotable_service.file_delete (
  file_ref     text PRIMARY KEY CHECK (file_ref ~ '^(input|upload|artifact)/[0-9a-f-]{36}$'),
  owner_id     text NOT NULL,
  enqueued_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  attempts     int NOT NULL DEFAULT 0,
  last_error   text CHECK (char_length(last_error) <= 200),
  deleted_at   timestamptz
);
CREATE INDEX file_delete_pending ON robotable_service.file_delete(owner_id) WHERE deleted_at IS NULL;

-- 사람의 분석 요청·업로드·결과를 지운다. 연구 등록부(research_*)는 팀 연구원의 기록이라 대상이 아니다.
-- 반환: 'files_pending'(행은 지웠고 파일 확인을 기다림) 또는 'done'. 조정자는 'done'일 때만 단계를 끝낸다.
CREATE FUNCTION robotable_service.purge_owner(p_owner text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE reqs uuid[]; atts uuid[];
BEGIN
  IF NOT robotable_service.owner_blocked(p_owner) THEN RAISE EXCEPTION 'not_blocked'; END IF;
  SELECT coalesce(array_agg(id), '{}') INTO reqs FROM robotable_service.request WHERE owner_id = p_owner;
  SELECT coalesce(array_agg(id), '{}') INTO atts FROM robotable_service.attempt WHERE request_id = ANY (reqs);
  -- 1) 지울 파일을 먼저 대기열에 넣는다(행이 사라지면 경로를 알 수 없다)
  INSERT INTO robotable_service.file_delete(file_ref, owner_id)
    SELECT 'artifact/' || a.id, p_owner FROM robotable_service.artifact a WHERE a.attempt_id = ANY (atts)
    UNION ALL
    SELECT 'input/' || m.id, p_owner FROM robotable_service.media_input m WHERE m.owner_id = p_owner AND m.storage_kind = 'file'
    UNION ALL
    SELECT 'upload/' || u.id, p_owner FROM robotable_service.upload_session u WHERE u.owner_id = p_owner
  ON CONFLICT (file_ref) DO NOTHING;
  -- 2) 행을 지운다(외래 키 순서)
  DELETE FROM robotable_service.draft_publication_head WHERE request_id = ANY (reqs);
  DELETE FROM robotable_service.draft_publication WHERE request_id = ANY (reqs);
  DELETE FROM robotable_service.draft_authorization_revocation WHERE request_id = ANY (reqs);
  DELETE FROM robotable_service.draft_authorization WHERE request_id = ANY (reqs);
  DELETE FROM robotable_service.operation WHERE request_id = ANY (reqs);
  DELETE FROM robotable_service.progress_observation WHERE request_id = ANY (reqs);
  DELETE FROM robotable_service.artifact WHERE attempt_id = ANY (atts);
  UPDATE robotable_service.request SET current_attempt = NULL WHERE id = ANY (reqs) AND current_attempt IS NOT NULL;
  DELETE FROM robotable_service.attempt WHERE id = ANY (atts);
  DELETE FROM robotable_service.request WHERE id = ANY (reqs);
  DELETE FROM robotable_service.upload_part WHERE upload_id IN (SELECT id FROM robotable_service.upload_session WHERE owner_id = p_owner);
  DELETE FROM robotable_service.upload_session WHERE owner_id = p_owner;
  DELETE FROM robotable_service.media_input WHERE owner_id = p_owner;
  UPDATE robotable_service.owner_tombstone SET rows_purged_at = coalesce(rows_purged_at, clock_timestamp()) WHERE owner_id = p_owner;
  -- 3) 파일이 모두 없어졌는지
  IF EXISTS (SELECT 1 FROM robotable_service.file_delete WHERE owner_id = p_owner AND deleted_at IS NULL) THEN
    RETURN 'files_pending';
  END IF;
  UPDATE robotable_service.owner_tombstone SET purged_at = coalesce(purged_at, clock_timestamp()) WHERE owner_id = p_owner;
  RETURN 'done';
END $$;

-- S15P31E109-912: 둘러보기 서버 피드. 새 표 2개와 색인만 더한다(V1~V52의 표·뷰·함수는 바꾸지 않는다).
-- feed_item.record_id에는 FK를 걸지 않는다(record_video와 같은 이유: 기록·계정이 지워진 뒤에도 사본 파일을 찾아 지워야 한다).
-- 보이는 조건(숨김·삭제·탈퇴)은 조회 쿼리(FeedApi.VISIBLE)에서 매번 보므로, 삭제는 정리 작업을 기다리지 않고 바로 반영된다.
CREATE TABLE app_service.feed_item (
  id               uuid PRIMARY KEY,
  card_key         text NOT NULL UNIQUE CHECK (card_key ~ '^[A-Za-z0-9_-]{1,40}$'),   -- follow.card_key와 같은 규칙. 앱이 보는 항목 id
  source           text NOT NULL CHECK (source IN ('team','record')),
  record_id        uuid,                 -- source='record'
  user_id          uuid,
  client_id        text,
  source_upload_id uuid,                 -- analysis_result_binding.source_upload_id (원본은 request-service가 가진다)
  source_sha256    char(64) CHECK (source_sha256 ~ '^[0-9a-f]{64}$'),
  team_by          text CHECK (char_length(team_by) <= 40),   -- source='team' 표시 이름
  team_steps       jsonb CHECK (team_steps IS NULL OR jsonb_typeof(team_steps) = 'array'),   -- source='team' 단계 [{label,start,end}]
  dish             text NOT NULL CHECK (char_length(dish) BETWEEN 1 AND 60),   -- 등록 때의 요리 이름(목록은 기록의 현재 이름을 쓴다)
  duration_s       numeric(9,3) NOT NULL CHECK (duration_s > 0),
  portrait         boolean NOT NULL DEFAULT false,
  letterbox        boolean NOT NULL DEFAULT false,
  media_state      text NOT NULL DEFAULT 'pending' CHECK (media_state IN ('pending','ready','failed','removed')),
  media_error      text CHECK (char_length(media_error) <= 500),
  attempts         int NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  video_bytes      bigint,
  published_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
  ready_at         timestamptz,
  admin_hidden_at  timestamptz,
  admin_hidden_reason text CHECK (char_length(admin_hidden_reason) <= 200),
  admin_hidden_by  text CHECK (char_length(admin_hidden_by) <= 160),
  removed_at       timestamptz,
  remove_reason    text CHECK (remove_reason IN ('record_deleted','account_deleted','source_purged','superseded')),
  CHECK ((source = 'record') = (record_id IS NOT NULL AND user_id IS NOT NULL AND client_id IS NOT NULL AND source_upload_id IS NOT NULL)),
  CHECK ((removed_at IS NULL) = (remove_reason IS NULL))
);
-- 한 기록에 살아 있는 항목은 하나
CREATE UNIQUE INDEX feed_item_one_per_record ON app_service.feed_item(record_id) WHERE removed_at IS NULL;
CREATE INDEX feed_item_recent ON app_service.feed_item(published_at DESC, id DESC) WHERE media_state = 'ready' AND removed_at IS NULL AND admin_hidden_at IS NULL;
CREATE INDEX feed_item_short  ON app_service.feed_item(duration_s, id) WHERE media_state = 'ready' AND removed_at IS NULL AND admin_hidden_at IS NULL;
CREATE INDEX feed_item_pending ON app_service.feed_item(published_at) WHERE media_state = 'pending';
CREATE INDEX feed_item_owner ON app_service.feed_item(user_id, client_id) WHERE user_id IS NOT NULL;

-- 본인 숨김 이력(D1: 기본 공개). 최신 행이 현재 상태이고, 행이 없으면 보인다. (사용자, 앱 기록 id) 쌍으로 두어
-- 피드 항목이 생기기 전에 끈 선택도 남는다(record_tombstone·record_cover와 같은 방식). 계정 행이 지워지면 함께 지워진다.
CREATE TABLE app_service.feed_visibility_event (
  user_id    uuid NOT NULL REFERENCES app_service.app_user(id) ON DELETE CASCADE,
  client_id  text NOT NULL CHECK (client_id ~ '^[A-Za-z0-9_-]{1,64}$'),
  seq        int  NOT NULL CHECK (seq > 0),
  visible    boolean NOT NULL,
  changed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (user_id, client_id, seq)
);

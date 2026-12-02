-- 독립 계정은 OAuth 제공자 계정과 연결하지 않는다. 이메일 소유 여부는 확인되지 않았다.
CREATE TABLE local_account (
    email text PRIMARY KEY CHECK (email = lower(email) AND length(email) <= 254),
    password_hash text NOT NULL,
    owner_id uuid NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now()
);

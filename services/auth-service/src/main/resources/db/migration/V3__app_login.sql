-- 휴대폰 앱 로그인 (S15P31E109-284 3단계). 웹 흐름은 그대로; 앱이 시작한 로그인만 app_challenge를 가진다.
-- app_challenge is S256(verifier) from the phone app; the verifier itself never reaches the server until /app/token.
ALTER TABLE oauth_attempt ADD COLUMN app_challenge text CHECK (app_challenge IS NULL OR length(app_challenge) = 43);

-- One-time code handed to the app through its deep link. Only the hash is kept; it lives 60 seconds and is deleted on
-- first use, right or wrong verifier, so an intercepted code is worth nothing without the app's verifier.
CREATE TABLE app_login_code (
    code_hash      bytea       PRIMARY KEY CHECK (length(code_hash) = 32),
    owner_id       uuid        NOT NULL,
    app_challenge  text        NOT NULL CHECK (length(app_challenge) = 43),
    expires_at     timestamptz NOT NULL
);
CREATE INDEX app_login_code_expiry ON app_login_code (expires_at);

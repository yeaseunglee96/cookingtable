-- 로그인 시작 한 번 = 한 줄 (S15P31E109-284 2단계). state는 해시만 두고, 콜백에서 한 번 쓰면 지운다.
-- code_verifier is the PKCE secret for this attempt; it never leaves the server except to the provider's token endpoint.
CREATE TABLE oauth_attempt (
    state_hash     bytea       PRIMARY KEY CHECK (length(state_hash) = 32),
    provider       text        NOT NULL CHECK (provider IN ('kakao', 'google')),
    code_verifier  text        NOT NULL,
    return_to      text        NOT NULL,
    expires_at     timestamptz NOT NULL
);
CREATE INDEX oauth_attempt_expiry ON oauth_attempt (expires_at);

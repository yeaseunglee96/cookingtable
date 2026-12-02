-- 운영 로그인 담당 (S15P31E109-284). Only links and refresh-token hashes; no names, e-mails or provider tokens.

-- One owner_id per (provider, provider account). The provider's own id never leaves this table: tokens carry owner_id.
CREATE TABLE owner_link (
    provider          text        NOT NULL CHECK (provider IN ('kakao', 'google')),
    provider_subject  text        NOT NULL CHECK (length(provider_subject) BETWEEN 1 AND 255),
    owner_id          uuid        NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT now(),
    last_login_at     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (provider, provider_subject)
);
CREATE INDEX owner_link_owner ON owner_link (owner_id);

-- Refresh tokens rotate on every use. A family is one login; reusing an already-rotated token revokes the whole family
-- (a stolen copy and the real client cannot both keep going). Only SHA-256 of the token is stored.
CREATE TABLE refresh_token (
    token_hash   bytea       PRIMARY KEY CHECK (length(token_hash) = 32),
    family_id    uuid        NOT NULL,
    owner_id     uuid        NOT NULL,
    issued_at    timestamptz NOT NULL,
    expires_at   timestamptz NOT NULL,
    rotated_at   timestamptz,
    revoked_at   timestamptz
);
CREATE INDEX refresh_token_family ON refresh_token (family_id);
CREATE INDEX refresh_token_expiry ON refresh_token (expires_at);

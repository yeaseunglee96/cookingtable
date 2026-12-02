CREATE TABLE email_account (
    email text PRIMARY KEY,
    owner_id uuid NOT NULL UNIQUE,
    password_hash text NOT NULL,
    verified_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE email_action_token (
    token_hash bytea PRIMARY KEY,
    email text NOT NULL REFERENCES email_account(email) ON DELETE CASCADE,
    purpose text NOT NULL CHECK (purpose IN ('verify', 'reset')),
    expires_at timestamptz NOT NULL,
    consumed_at timestamptz
);
CREATE INDEX email_action_token_email_purpose ON email_action_token(email, purpose);
CREATE TABLE email_rate_limit (
    bucket bytea NOT NULL,
    window_start timestamptz NOT NULL,
    attempts integer NOT NULL,
    PRIMARY KEY (bucket, window_start)
);

CREATE TABLE email_outbox (
    id uuid PRIMARY KEY,
    email text NOT NULL REFERENCES email_account(email) ON DELETE CASCADE,
    purpose text NOT NULL CHECK (purpose IN ('verify', 'reset')),
    token_hash bytea NOT NULL REFERENCES email_action_token(token_hash) ON DELETE CASCADE,
    encrypted_token bytea NOT NULL,
    attempts integer NOT NULL DEFAULT 0,
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    sent_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX email_outbox_due ON email_outbox(next_attempt_at) WHERE sent_at IS NULL;

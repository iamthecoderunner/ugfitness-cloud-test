CREATE TABLE IF NOT EXISTS login_failures (
    username_key BYTEA PRIMARY KEY CHECK (octet_length(username_key) = 32),
    failure_count SMALLINT NOT NULL CHECK (failure_count > 0),
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_login_failures_expiry ON login_failures(expires_at);

-- Social sign-in (Google, Microsoft, LinkedIn) - 2026-12-02
-- Run once on the Railway Postgres database. Safe to run again.

CREATE TABLE IF NOT EXISTS user_identities (
    id            SERIAL PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider      VARCHAR(20)  NOT NULL,
    subject       VARCHAR(255) NOT NULL,
    email         VARCHAR(255),
    created_at    TIMESTAMP    NOT NULL DEFAULT NOW(),
    last_used_at  TIMESTAMP,
    CONSTRAINT uq_user_identities_provider_subject UNIQUE (provider, subject)
);
CREATE INDEX IF NOT EXISTS ix_user_identities_user_id ON user_identities (user_id);

-- One-time hand-over tickets (valid 3 minutes, used once). Only a SHA-256 hash of the ticket is stored.
CREATE TABLE IF NOT EXISTS oauth_tickets (
    id            SERIAL PRIMARY KEY,
    token_hash    VARCHAR(64)  NOT NULL UNIQUE,
    user_id       INTEGER REFERENCES users(id) ON DELETE CASCADE,
    provider      VARCHAR(20)  NOT NULL,
    subject       VARCHAR(255) NOT NULL,
    email         VARCHAR(255),
    name          VARCHAR(255),
    account_type  VARCHAR(10),
    expires_at    TIMESTAMP    NOT NULL,
    used_at       TIMESTAMP,
    created_at    TIMESTAMP    NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_oauth_tickets_expires_at ON oauth_tickets (expires_at);

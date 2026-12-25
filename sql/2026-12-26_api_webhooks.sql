-- Public API keys and webhooks (2026-12-26).
CREATE TABLE IF NOT EXISTS company_api_keys (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    name VARCHAR(80) NOT NULL,
    prefix VARCHAR(16) NOT NULL,
    key_hash VARCHAR(64) NOT NULL UNIQUE,
    scopes TEXT NOT NULL DEFAULT '{}',
    service_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMP,
    revoked_at TIMESTAMP,
    last_used_at TIMESTAMP,
    last_ip VARCHAR(64),
    request_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_company_api_keys_company ON company_api_keys (company_id);
CREATE TABLE IF NOT EXISTS company_webhooks (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    url VARCHAR(1000) NOT NULL,
    description VARCHAR(200),
    events TEXT NOT NULL DEFAULT '["*"]',
    secret_enc TEXT NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    failure_count INTEGER NOT NULL DEFAULT 0,
    disabled_reason VARCHAR(200),
    last_success_at TIMESTAMP,
    last_failure_at TIMESTAMP,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_company_webhooks_company ON company_webhooks (company_id);
CREATE TABLE IF NOT EXISTS company_webhook_deliveries (
    id BIGSERIAL PRIMARY KEY,
    webhook_id INTEGER NOT NULL REFERENCES company_webhooks(id) ON DELETE CASCADE,
    company_id INTEGER NOT NULL,
    event_id BIGINT,
    event_type VARCHAR(80) NOT NULL,
    payload TEXT NOT NULL,
    status VARCHAR(10) NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMP NOT NULL DEFAULT NOW(),
    last_status_code INTEGER,
    last_error VARCHAR(300),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    sent_at TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_company_webhook_deliveries_due ON company_webhook_deliveries (status, next_attempt_at);
CREATE INDEX IF NOT EXISTS ix_company_webhook_deliveries_hook ON company_webhook_deliveries (webhook_id, id);

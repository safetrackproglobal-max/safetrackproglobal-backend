-- Status page heartbeats + per-company IP allowlist (2026-12-26).
CREATE TABLE IF NOT EXISTS status_beats (
    minute TIMESTAMP PRIMARY KEY,
    db_ms INTEGER,
    queue_pending INTEGER,
    ok BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS company_ip_rules (
    company_id INTEGER PRIMARY KEY REFERENCES companies(id) ON DELETE CASCADE,
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    ranges TEXT NOT NULL DEFAULT '',
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

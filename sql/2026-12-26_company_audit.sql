-- Company audit trail (2026-12-26): append-only, hash-chained per company.
CREATE TABLE IF NOT EXISTS company_audit_events (
    id BIGSERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL,
    user_id INTEGER,
    actor_name VARCHAR(120),
    actor_email VARCHAR(255),
    source VARCHAR(12) NOT NULL DEFAULT 'web',
    area VARCHAR(60),
    action VARCHAR(300) NOT NULL,
    item VARCHAR(120),
    method VARCHAR(8),
    path VARCHAR(300),
    status INTEGER,
    ip VARCHAR(64),
    user_agent VARCHAR(200),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    prev_hash VARCHAR(64),
    hash VARCHAR(64) NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_company_audit_company_id ON company_audit_events (company_id, id);
CREATE INDEX IF NOT EXISTS ix_company_audit_company_time ON company_audit_events (company_id, created_at);
CREATE INDEX IF NOT EXISTS ix_company_audit_user ON company_audit_events (company_id, user_id);
CREATE OR REPLACE FUNCTION company_audit_guard() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'company_audit_events is append-only';
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS company_audit_guard_trg ON company_audit_events;
CREATE TRIGGER company_audit_guard_trg BEFORE UPDATE OR DELETE ON company_audit_events FOR EACH ROW EXECUTE FUNCTION company_audit_guard();

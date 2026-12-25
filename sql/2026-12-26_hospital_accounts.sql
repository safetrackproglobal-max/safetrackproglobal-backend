-- Hospital accounts & security (2026-12-26): separate hospital realm, mandatory MFA, server sessions, hash-chained audit.
ALTER TABLE users ADD COLUMN IF NOT EXISTS realm VARCHAR(12) NOT NULL DEFAULT 'hse';
ALTER TABLE users ADD COLUMN IF NOT EXISTS hosp_role VARCHAR(30);
CREATE INDEX IF NOT EXISTS ix_users_realm ON users (realm);
CREATE TABLE IF NOT EXISTS hosp_orgs (
    id SERIAL PRIMARY KEY, hospital_id INTEGER NOT NULL UNIQUE REFERENCES hospitals(id) ON DELETE CASCADE,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE, country VARCHAR(80), trial_ends_at TIMESTAMP,
    status VARCHAR(12) NOT NULL DEFAULT 'active', created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_hosp_orgs_company ON hosp_orgs (company_id);
CREATE TABLE IF NOT EXISTS hosp_mfa (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, secret_enc TEXT NOT NULL, enabled_at TIMESTAMP,
    recovery TEXT, last_step BIGINT, created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS hosp_sessions (
    id VARCHAR(64) PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, hospital_id INTEGER NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(), last_seen TIMESTAMP NOT NULL DEFAULT NOW(), expires_at TIMESTAMP NOT NULL,
    revoked_at TIMESTAMP, revoke_reason VARCHAR(40), ip VARCHAR(64), user_agent VARCHAR(300)
);
CREATE INDEX IF NOT EXISTS ix_hosp_sessions_user ON hosp_sessions (user_id);
CREATE INDEX IF NOT EXISTS ix_hosp_sessions_hospital ON hosp_sessions (hospital_id);
CREATE TABLE IF NOT EXISTS hosp_invites (
    id SERIAL PRIMARY KEY, hospital_id INTEGER NOT NULL, email VARCHAR(128) NOT NULL, name VARCHAR(160), role VARCHAR(30) NOT NULL,
    token_hash VARCHAR(64) NOT NULL UNIQUE, expires_at TIMESTAMP NOT NULL, accepted_at TIMESTAMP, revoked_at TIMESTAMP,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_hosp_invites_hospital ON hosp_invites (hospital_id);
CREATE TABLE IF NOT EXISTS hosp_tokens (
    id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, kind VARCHAR(12) NOT NULL,
    token_hash VARCHAR(64) NOT NULL UNIQUE, expires_at TIMESTAMP NOT NULL, used_at TIMESTAMP, created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_hosp_tokens_user ON hosp_tokens (user_id);
CREATE TABLE IF NOT EXISTS hosp_audit (
    id BIGSERIAL PRIMARY KEY, hospital_id INTEGER NOT NULL, user_id INTEGER, session_id VARCHAR(64), action VARCHAR(20) NOT NULL,
    method VARCHAR(8), path VARCHAR(300), resource VARCHAR(60), resource_id VARCHAR(40), status INTEGER, detail VARCHAR(300),
    ip VARCHAR(64), at TIMESTAMP NOT NULL DEFAULT NOW(), prev_hash VARCHAR(64), hash VARCHAR(64) NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_hosp_audit_hospital ON hosp_audit (hospital_id, id);
CREATE INDEX IF NOT EXISTS ix_hosp_audit_user ON hosp_audit (user_id);
CREATE INDEX IF NOT EXISTS ix_hosp_audit_at ON hosp_audit (at);
CREATE TABLE IF NOT EXISTS hosp_audit_head (
    hospital_id INTEGER PRIMARY KEY, last_hash VARCHAR(64), count BIGINT NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS hosp_guard (
    key VARCHAR(80) PRIMARY KEY, fails INTEGER NOT NULL DEFAULT 0, window_start TIMESTAMP NOT NULL DEFAULT NOW(), locked_until TIMESTAMP
);
-- audit rows can be added, never changed or removed (also blocks the app's own database user)
CREATE OR REPLACE FUNCTION hosp_audit_no_change() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'hosp_audit rows cannot be changed or deleted';
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_hosp_audit_no_change ON hosp_audit;
CREATE TRIGGER trg_hosp_audit_no_change BEFORE UPDATE OR DELETE ON hosp_audit FOR EACH ROW EXECUTE FUNCTION hosp_audit_no_change();

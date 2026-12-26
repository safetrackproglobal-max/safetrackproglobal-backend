-- Hospital stage 4 (2026-12-27): speak up (staff voice). Incidents, assets, stock and maintenance use hx_records.
CREATE TABLE IF NOT EXISTS hosp_voice (
    hospital_id INTEGER PRIMARY KEY, enabled BOOLEAN NOT NULL DEFAULT FALSE, token VARCHAR(40) UNIQUE,
    guardian_ids TEXT NOT NULL DEFAULT '[]', intro TEXT, updated_at TIMESTAMP NOT NULL DEFAULT NOW(), updated_by INTEGER
);
CREATE TABLE IF NOT EXISTS hosp_voice_cases (
    id SERIAL PRIMARY KEY, hospital_id INTEGER NOT NULL, code VARCHAR(16) NOT NULL UNIQUE, key_hash VARCHAR(64) NOT NULL,
    category VARCHAR(60), status VARCHAR(20) NOT NULL DEFAULT 'New', data_enc TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(), updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    guardian_unread BOOLEAN NOT NULL DEFAULT TRUE, reporter_unread BOOLEAN NOT NULL DEFAULT FALSE, first_reply_at TIMESTAMP, incident_id INTEGER
);
CREATE INDEX IF NOT EXISTS ix_hosp_voice_cases_hospital ON hosp_voice_cases (hospital_id);
CREATE TABLE IF NOT EXISTS hosp_voice_msgs (
    id SERIAL PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES hosp_voice_cases(id) ON DELETE CASCADE, sender VARCHAR(10) NOT NULL,
    author_id INTEGER, body_enc TEXT NOT NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_hosp_voice_msgs_case ON hosp_voice_msgs (case_id);
CREATE INDEX IF NOT EXISTS ix_hx_records_hospital_kind_status ON hx_records (hospital_id, kind, status);

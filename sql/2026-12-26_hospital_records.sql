-- Hospital stage 2 (2026-12-26): encrypted clinical + operational records with version history, notification reads.
CREATE TABLE IF NOT EXISTS hx_records (
    id SERIAL PRIMARY KEY, hospital_id INTEGER NOT NULL, kind VARCHAR(30) NOT NULL, patient_id INTEGER, status VARCHAR(40),
    data_enc TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_by INTEGER, updated_by INTEGER,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(), updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMP, deleted_by INTEGER, delete_reason VARCHAR(300)
);
CREATE INDEX IF NOT EXISTS ix_hx_records_hospital_kind ON hx_records (hospital_id, kind);
CREATE INDEX IF NOT EXISTS ix_hx_records_patient ON hx_records (patient_id);
CREATE TABLE IF NOT EXISTS hx_record_versions (
    id SERIAL PRIMARY KEY, record_id INTEGER NOT NULL REFERENCES hx_records(id) ON DELETE CASCADE, version INTEGER NOT NULL,
    data_enc TEXT NOT NULL, status VARCHAR(40), changed_by INTEGER, changed_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_hx_record_versions_record ON hx_record_versions (record_id);
CREATE TABLE IF NOT EXISTS hx_reads (
    record_id INTEGER NOT NULL REFERENCES hx_records(id) ON DELETE CASCADE, user_id INTEGER NOT NULL,
    read_at TIMESTAMP NOT NULL DEFAULT NOW(), PRIMARY KEY (record_id, user_id)
);

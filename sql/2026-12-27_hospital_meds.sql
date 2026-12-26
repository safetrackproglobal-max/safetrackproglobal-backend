-- Hospital stage 5 (2026-12-27): medication safety. Doses are hx_records (kind med_admin); this table stops repeat late-dose alerts.
CREATE TABLE IF NOT EXISTS hosp_mar_alerts (
    id SERIAL PRIMARY KEY, hospital_id INTEGER NOT NULL, prescription_id INTEGER NOT NULL, slot VARCHAR(25) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_hosp_mar_alert UNIQUE (prescription_id, slot)
);
CREATE INDEX IF NOT EXISTS ix_hosp_mar_alerts_hospital ON hosp_mar_alerts (hospital_id);
CREATE INDEX IF NOT EXISTS ix_hx_records_patient_kind ON hx_records (patient_id, kind);

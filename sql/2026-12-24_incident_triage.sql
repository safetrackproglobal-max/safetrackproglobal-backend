-- Incident AI triage (2026-12-24): one suggestion per incident; a supervisor accepts or changes it.
CREATE TABLE IF NOT EXISTS incident_triage (
    id SERIAL PRIMARY KEY,
    company_id INTEGER REFERENCES companies(id) ON DELETE CASCADE,
    incident_id INTEGER NOT NULL UNIQUE REFERENCES incidents(id) ON DELETE CASCADE,
    source VARCHAR(10) NOT NULL,
    severity VARCHAR(12),
    potential_severity VARCHAR(12),
    category VARCHAR(80),
    sif_potential BOOLEAN NOT NULL DEFAULT FALSE,
    reasons TEXT,
    missing_info TEXT,
    confidence INTEGER,
    decision VARCHAR(10),
    decided_severity VARCHAR(12),
    decided_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    decided_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_incident_triage_company ON incident_triage (company_id);

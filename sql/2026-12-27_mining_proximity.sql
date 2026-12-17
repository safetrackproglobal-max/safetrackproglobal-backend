-- Mining proximity / collision events and distance rules (2026-12-27). Idempotent.
CREATE TABLE IF NOT EXISTS mn_prox_events (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    device_id INTEGER REFERENCES mn_devices(id) ON DELETE SET NULL,
    at TIMESTAMP NOT NULL,
    vehicle VARCHAR(80) NOT NULL,
    vehicle_class VARCHAR(20) NOT NULL DEFAULT 'other',
    party VARCHAR(8) NOT NULL DEFAULT 'person',
    other VARCHAR(80),
    distance_m DOUBLE PRECISION,
    speed_kmh DOUBLE PRECISION,
    zone VARCHAR(120),
    lat DOUBLE PRECISION,
    lon DOUBLE PRECISION,
    level VARCHAR(8) NOT NULL DEFAULT 'warning',
    source VARCHAR(8) NOT NULL DEFAULT 'manual',
    note VARCHAR(500),
    reviewed BOOLEAN NOT NULL DEFAULT FALSE,
    action VARCHAR(500),
    reviewed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_mn_prox_events_company_id ON mn_prox_events (company_id);
CREATE INDEX IF NOT EXISTS ix_mn_prox_events_at ON mn_prox_events (at);
CREATE TABLE IF NOT EXISTS mn_prox_rules (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    vehicle_class VARCHAR(20) NOT NULL,
    warn_m DOUBLE PRECISION NOT NULL,
    critical_m DOUBLE PRECISION NOT NULL,
    speed_kmh DOUBLE PRECISION,
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_mn_prox_rule UNIQUE (company_id, vehicle_class)
);
CREATE INDEX IF NOT EXISTS ix_mn_prox_rules_company_id ON mn_prox_rules (company_id);

-- Equipment maintenance: service plans, hour meters, service log (2026-12-26).
CREATE TABLE IF NOT EXISTS eq_service_plans (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    equipment_id INTEGER NOT NULL REFERENCES equipment_items(id) ON DELETE CASCADE,
    task VARCHAR(160) NOT NULL, every_days INTEGER, every_hours DOUBLE PRECISION, critical BOOLEAN NOT NULL DEFAULT FALSE,
    last_done_on DATE, last_done_hours DOUBLE PRECISION, active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_eq_service_plans_company ON eq_service_plans (company_id);
CREATE INDEX IF NOT EXISTS ix_eq_service_plans_item ON eq_service_plans (equipment_id);
CREATE TABLE IF NOT EXISTS eq_meters (
    equipment_id INTEGER PRIMARY KEY REFERENCES equipment_items(id) ON DELETE CASCADE, company_id INTEGER NOT NULL,
    hours DOUBLE PRECISION NOT NULL, read_on DATE NOT NULL, read_by INTEGER REFERENCES users(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS eq_service_log (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL, equipment_id INTEGER NOT NULL REFERENCES equipment_items(id) ON DELETE CASCADE,
    plan_id INTEGER REFERENCES eq_service_plans(id) ON DELETE SET NULL, done_on DATE NOT NULL, hours DOUBLE PRECISION,
    work_done TEXT NOT NULL, parts TEXT, cost DOUBLE PRECISION, done_by VARCHAR(120),
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_eq_service_log_item ON eq_service_log (equipment_id);

-- Lift 3D: rigging checks and practice sessions (2026-12-30). Idempotent.
CREATE TABLE IF NOT EXISTS lift_rig_checks (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    plan_id INTEGER NOT NULL REFERENCES lift_plans(id) ON DELETE CASCADE,
    part_key VARCHAR(30) NOT NULL,
    part_label VARCHAR(80),
    status VARCHAR(10) NOT NULL,
    note VARCHAR(300),
    equipment_id INTEGER REFERENCES equipment_items(id) ON DELETE SET NULL,
    out_of_service BOOLEAN NOT NULL DEFAULT FALSE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_lift_rig_checks_company_id ON lift_rig_checks (company_id);
CREATE INDEX IF NOT EXISTS ix_lift_rig_checks_plan_id ON lift_rig_checks (plan_id);
CREATE TABLE IF NOT EXISTS lift_sessions (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    plan_id INTEGER NOT NULL REFERENCES lift_plans(id) ON DELETE CASCADE,
    title VARCHAR(160) NOT NULL,
    frames TEXT NOT NULL,
    duration_s DOUBLE PRECISION,
    stops INTEGER NOT NULL DEFAULT 0,
    warnings INTEGER NOT NULL DEFAULT 0,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_lift_sessions_company_id ON lift_sessions (company_id);
CREATE INDEX IF NOT EXISTS ix_lift_sessions_plan_id ON lift_sessions (plan_id);

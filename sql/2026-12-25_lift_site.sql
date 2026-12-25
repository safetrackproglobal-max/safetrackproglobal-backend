-- Live 3D twin (2026-12-25): crane pose readings pushed by the lift device.
CREATE TABLE IF NOT EXISTS lift_poses (
    id SERIAL PRIMARY KEY,
    company_id INTEGER REFERENCES companies(id) ON DELETE CASCADE,
    plan_id INTEGER NOT NULL REFERENCES lift_plans(id) ON DELETE CASCADE,
    slew_deg DOUBLE PRECISION,
    radius_m DOUBLE PRECISION,
    hook_m DOUBLE PRECISION,
    load_t DOUBLE PRECISION,
    device_id INTEGER REFERENCES lift_devices(id) ON DELETE SET NULL,
    recorded_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_lift_poses_plan_at ON lift_poses (plan_id, recorded_at);

-- Lift-day data: readings (wind, load cell, crane computer) and connected devices - 2026-12-05.
-- Idempotent; applied automatically at startup (AUTO_MIGRATIONS).
CREATE TABLE IF NOT EXISTS lift_devices (
    id            SERIAL PRIMARY KEY,
    company_id    INTEGER REFERENCES companies(id) ON DELETE CASCADE,
    owner_id      INTEGER REFERENCES users(id) ON DELETE SET NULL,
    plan_id       INTEGER REFERENCES lift_plans(id) ON DELETE SET NULL,
    name          VARCHAR(80) NOT NULL,
    kind          VARCHAR(16) NOT NULL DEFAULT 'anemometer',
    key_hash      VARCHAR(64) NOT NULL,
    key_hint      VARCHAR(8),
    active        BOOLEAN NOT NULL DEFAULT TRUE,
    last_seen_at  TIMESTAMP,
    created_by    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at    TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_lift_devices_key_hash ON lift_devices (key_hash);
CREATE INDEX IF NOT EXISTS ix_lift_devices_company_id ON lift_devices (company_id);
CREATE TABLE IF NOT EXISTS lift_readings (
    id            SERIAL PRIMARY KEY,
    company_id    INTEGER REFERENCES companies(id) ON DELETE CASCADE,
    plan_id       INTEGER NOT NULL REFERENCES lift_plans(id) ON DELETE CASCADE,
    kind          VARCHAR(10) NOT NULL,
    value         DOUBLE PRECISION,
    gust          DOUBLE PRECISION,
    radius_m      DOUBLE PRECISION,
    pct           DOUBLE PRECISION,
    source        VARCHAR(10) NOT NULL DEFAULT 'manual',
    device_id     INTEGER REFERENCES lift_devices(id) ON DELETE SET NULL,
    note          VARCHAR(300),
    recorded_by   INTEGER REFERENCES users(id) ON DELETE SET NULL,
    recorded_at   TIMESTAMP NOT NULL DEFAULT NOW(),
    created_at    TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_lift_readings_plan_id ON lift_readings (plan_id, recorded_at);

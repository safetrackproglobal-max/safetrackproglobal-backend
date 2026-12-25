-- Real-time environmental monitoring (2026-12-24): device keys, per-sensor limits, exceedances.
CREATE TABLE IF NOT EXISTS env_device_keys (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    sensor_id INTEGER NOT NULL REFERENCES air_quality_sensors(id) ON DELETE CASCADE,
    key_hash VARCHAR(64) NOT NULL UNIQUE,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    last_seen_at TIMESTAMP,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_env_device_keys_sensor ON env_device_keys (sensor_id);
CREATE TABLE IF NOT EXISTS env_sensor_limits (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    sensor_id INTEGER NOT NULL REFERENCES air_quality_sensors(id) ON DELETE CASCADE,
    pollutant VARCHAR(8) NOT NULL,
    limit_value DOUBLE PRECISION NOT NULL,
    source VARCHAR(200),
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    UNIQUE (sensor_id, pollutant)
);
CREATE TABLE IF NOT EXISTS env_exceedances (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    sensor_id INTEGER NOT NULL REFERENCES air_quality_sensors(id) ON DELETE CASCADE,
    pollutant VARCHAR(8) NOT NULL,
    value DOUBLE PRECISION NOT NULL,
    limit_value DOUBLE PRECISION NOT NULL,
    limit_source VARCHAR(16) NOT NULL,
    at TIMESTAMP NOT NULL DEFAULT NOW(),
    alerted BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS ix_env_exceedances_sensor_at ON env_exceedances (sensor_id, at);

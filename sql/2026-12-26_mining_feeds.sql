-- Mining device feeds (2026-12-26): devices, feed log, sensor id on monitoring points. Idempotent.
CREATE TABLE IF NOT EXISTS mn_devices (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    vendor VARCHAR(120),
    key_hash VARCHAR(64) NOT NULL UNIQUE,
    key_hint VARCHAR(8),
    url VARCHAR(500),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    last_seen TIMESTAMP,
    last_error VARCHAR(300),
    unmatched TEXT,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_mn_devices_company_id ON mn_devices (company_id);
CREATE TABLE IF NOT EXISTS mn_feed_logs (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    device_id INTEGER REFERENCES mn_devices(id) ON DELETE CASCADE,
    source VARCHAR(8) NOT NULL,
    rows_ok INTEGER NOT NULL DEFAULT 0,
    rows_skipped INTEGER NOT NULL DEFAULT 0,
    rows_bad INTEGER NOT NULL DEFAULT 0,
    message VARCHAR(500),
    at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_mn_feed_logs_company_id ON mn_feed_logs (company_id);
CREATE INDEX IF NOT EXISTS ix_mn_feed_logs_device_id ON mn_feed_logs (device_id);
CREATE INDEX IF NOT EXISTS ix_mn_feed_logs_at ON mn_feed_logs (at);
ALTER TABLE mn_monitor_points ADD COLUMN IF NOT EXISTS device_ref VARCHAR(80);

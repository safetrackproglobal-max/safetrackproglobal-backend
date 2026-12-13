-- Environmental location checks (2026-12-17, extended 2026-12-18): satellite water and air quality checks at a point,
-- watched points (repeat checks with alerts) and field / laboratory tests.
CREATE TABLE IF NOT EXISTS env_loc_checks (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    kind VARCHAR(8) NOT NULL,
    lat DOUBLE PRECISION NOT NULL,
    lon DOUBLE PRECISION NOT NULL,
    radius_m INTEGER NOT NULL,
    site_id INTEGER,
    label VARCHAR(160),
    period_from DATE NOT NULL,
    period_to DATE NOT NULL,
    result TEXT NOT NULL,
    image_path VARCHAR(300),
    pu DOUBLE PRECISION NOT NULL DEFAULT 0,
    watch_id INTEGER,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
ALTER TABLE env_loc_checks ADD COLUMN IF NOT EXISTS watch_id INTEGER;
CREATE INDEX IF NOT EXISTS ix_env_loc_checks_company_id ON env_loc_checks (company_id, created_at);
CREATE INDEX IF NOT EXISTS ix_env_loc_checks_watch_id ON env_loc_checks (watch_id);

CREATE TABLE IF NOT EXISTS env_loc_watches (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    kind VARCHAR(8) NOT NULL,
    lat DOUBLE PRECISION NOT NULL,
    lon DOUBLE PRECISION NOT NULL,
    radius_m INTEGER NOT NULL,
    days INTEGER NOT NULL,
    label VARCHAR(160),
    site_id INTEGER,
    every_days INTEGER NOT NULL DEFAULT 30,
    next_run DATE NOT NULL,
    last_check_id INTEGER,
    last_severity INTEGER,
    last_error VARCHAR(300),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_env_loc_watches_company_id ON env_loc_watches (company_id);

CREATE TABLE IF NOT EXISTS env_field_tests (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    check_id INTEGER,
    kind VARCHAR(8) NOT NULL,
    lat DOUBLE PRECISION,
    lon DOUBLE PRECISION,
    label VARCHAR(160),
    sampled_at TIMESTAMP NOT NULL,
    readings TEXT NOT NULL,
    instrument VARCHAR(160),
    lab_ref VARCHAR(80),
    notes TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_env_field_tests_company_id ON env_field_tests (company_id);
CREATE INDEX IF NOT EXISTS ix_env_field_tests_check_id ON env_field_tests (check_id);

CREATE TABLE IF NOT EXISTS env_s5p_months (
    id SERIAL PRIMARY KEY,
    cell VARCHAR(24) NOT NULL,
    product VARCHAR(20) NOT NULL,
    month VARCHAR(7) NOT NULL,
    value DOUBLE PRECISION,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_env_s5p_month UNIQUE (cell, product, month)
);
CREATE INDEX IF NOT EXISTS ix_env_s5p_months_cell ON env_s5p_months (cell);

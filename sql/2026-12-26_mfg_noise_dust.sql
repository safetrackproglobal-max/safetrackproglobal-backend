-- Manufacturing part 2: noise exposure, audiograms (hearing conservation), combustible dust (2026-12-26).
CREATE TABLE IF NOT EXISTS mf_noise_assessments (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    name VARCHAR(160) NOT NULL, location VARCHAR(160), segments TEXT NOT NULL, peak_dbc DOUBLE PRECISION,
    hpd_name VARCHAR(120), hpd_nrr DOUBLE PRECISION, people TEXT, measured_on DATE NOT NULL, instrument VARCHAR(160), notes TEXT,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_mf_noise_assessments_company ON mf_noise_assessments (company_id);
CREATE TABLE IF NOT EXISTS mf_audiograms (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, tested_on DATE NOT NULL, kind VARCHAR(12) NOT NULL DEFAULT 'annual',
    "left" TEXT NOT NULL, "right" TEXT NOT NULL, tester VARCHAR(160), notified_on DATE, notes TEXT,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_mf_audiograms_company ON mf_audiograms (company_id);
CREATE INDEX IF NOT EXISTS ix_mf_audiograms_user ON mf_audiograms (user_id);
CREATE TABLE IF NOT EXISTS mf_dust_areas (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    area VARCHAR(160) NOT NULL, material VARCHAR(160) NOT NULL, kst DOUBLE PRECISION, mie_mj DOUBLE PRECISION, dha_on DATE,
    check_every_days INTEGER NOT NULL DEFAULT 7, controls TEXT, active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_mf_dust_areas_company ON mf_dust_areas (company_id);
CREATE TABLE IF NOT EXISTS mf_dust_checks (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL, area_id INTEGER NOT NULL REFERENCES mf_dust_areas(id) ON DELETE CASCADE,
    checked_on DATE NOT NULL, layer_mm DOUBLE PRECISION NOT NULL, area_pct DOUBLE PRECISION, area_m2 DOUBLE PRECISION,
    overhead BOOLEAN NOT NULL DEFAULT FALSE, level VARCHAR(8) NOT NULL, note TEXT, capa_id INTEGER,
    checked_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_mf_dust_checks_area ON mf_dust_checks (area_id);

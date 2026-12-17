-- Chemical safety part 4 (2026-12-24): task assessments (control banding), health checks, reorder level. Idempotent.
CREATE TABLE IF NOT EXISTS chem_assessments (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    task VARCHAR(200) NOT NULL,
    location VARCHAR(160),
    item_id INTEGER REFERENCES chem_items(id) ON DELETE SET NULL,
    substance VARCHAR(200) NOT NULL,
    cas VARCHAR(40),
    h_codes VARCHAR(400),
    physical VARCHAR(8) NOT NULL DEFAULT 'liquid',
    amount VARCHAR(8) NOT NULL DEFAULT 'small',
    release VARCHAR(8) NOT NULL DEFAULT 'low',
    frequency VARCHAR(10),
    duration VARCHAR(10),
    people INTEGER,
    hazard_group VARCHAR(2),
    approach INTEGER,
    skin BOOLEAN NOT NULL DEFAULT FALSE,
    existing_controls TEXT,
    extra_controls TEXT,
    training TEXT,
    surveillance TEXT,
    status VARCHAR(10) NOT NULL DEFAULT 'draft',
    approved_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    approved_at TIMESTAMP,
    review_due DATE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_chem_assessments_company_id ON chem_assessments (company_id);
CREATE TABLE IF NOT EXISTS chem_health_checks (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    person VARCHAR(120) NOT NULL,
    substance VARCHAR(200) NOT NULL,
    reason VARCHAR(300),
    assessment_id INTEGER REFERENCES chem_assessments(id) ON DELETE SET NULL,
    exposure_id INTEGER REFERENCES chem_exposures(id) ON DELETE SET NULL,
    check_type VARCHAR(80) NOT NULL,
    interval_months INTEGER NOT NULL DEFAULT 12,
    last_done DATE,
    next_due DATE NOT NULL,
    result VARCHAR(24),
    provider VARCHAR(160),
    notified_on DATE,
    archived BOOLEAN NOT NULL DEFAULT FALSE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_chem_health_checks_company_id ON chem_health_checks (company_id);
ALTER TABLE chem_items ADD COLUMN IF NOT EXISTS min_quantity DOUBLE PRECISION;

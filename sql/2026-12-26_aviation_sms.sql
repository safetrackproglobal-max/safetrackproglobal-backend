-- Aviation safety management system (2026-12-26).
CREATE TABLE IF NOT EXISTS av_sms_settings (
    company_id INTEGER PRIMARY KEY REFERENCES companies(id) ON DELETE CASCADE,
    operator_type VARCHAR(12), authority VARCHAR(120), accountable_exec VARCHAR(120),
    safety_manager_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    manual_title VARCHAR(200), policy_title VARCHAR(200), policy_signed_on DATE, erp_title VARCHAR(200), objectives TEXT,
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL, updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS av_reports (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE, ref VARCHAR(20) NOT NULL,
    classification VARCHAR(20) NOT NULL DEFAULT 'occurrence', category VARCHAR(8) NOT NULL DEFAULT 'OTHR', phase VARCHAR(12),
    occurred_at TIMESTAMP NOT NULL, location VARCHAR(120), aircraft VARCHAR(60), title VARCHAR(200) NOT NULL, description TEXT NOT NULL,
    immediate_action TEXT, reporter_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    confidential BOOLEAN NOT NULL DEFAULT FALSE, anonymous BOOLEAN NOT NULL DEFAULT FALSE, reportable BOOLEAN NOT NULL DEFAULT FALSE,
    authority_ref VARCHAR(80), reported_to_authority_on DATE, status VARCHAR(14) NOT NULL DEFAULT 'new',
    hazard_id INTEGER, capa_id INTEGER, findings TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(), updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_av_reports_company ON av_reports (company_id, occurred_at);
CREATE TABLE IF NOT EXISTS av_hazards (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE, ref VARCHAR(20) NOT NULL,
    title VARCHAR(200) NOT NULL, area VARCHAR(120), consequence TEXT, probability INTEGER NOT NULL DEFAULT 3, severity VARCHAR(1) NOT NULL DEFAULT 'C',
    mitigations TEXT, residual_probability INTEGER, residual_severity VARCHAR(1),
    owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL, status VARCHAR(10) NOT NULL DEFAULT 'open', review_on DATE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW(), updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_av_hazards_company ON av_hazards (company_id);
CREATE TABLE IF NOT EXISTS av_spis (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE, name VARCHAR(160) NOT NULL,
    per INTEGER NOT NULL DEFAULT 1000, exposure_label VARCHAR(60) NOT NULL DEFAULT 'movements', source_category VARCHAR(8),
    target DOUBLE PRECISION, lower_better BOOLEAN NOT NULL DEFAULT TRUE, baseline_months INTEGER NOT NULL DEFAULT 12, active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_av_spis_company ON av_spis (company_id);
CREATE TABLE IF NOT EXISTS av_spi_values (
    id SERIAL PRIMARY KEY, spi_id INTEGER NOT NULL REFERENCES av_spis(id) ON DELETE CASCADE, company_id INTEGER NOT NULL,
    month DATE NOT NULL, count DOUBLE PRECISION, exposure DOUBLE PRECISION,
    CONSTRAINT uq_av_spi_values_month UNIQUE (spi_id, month)
);

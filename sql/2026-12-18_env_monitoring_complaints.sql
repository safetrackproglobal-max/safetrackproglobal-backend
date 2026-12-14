-- Environmental monitoring plan and community complaints (2026-12-18)
CREATE TABLE IF NOT EXISTS env_mon_points (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    name VARCHAR(160) NOT NULL,
    kind VARCHAR(20) NOT NULL,
    lat DOUBLE PRECISION,
    lon DOUBLE PRECISION,
    site_label VARCHAR(160),
    permit_ref VARCHAR(120),
    frequency_days INTEGER NOT NULL DEFAULT 30,
    params TEXT NOT NULL DEFAULT '[]',
    baseline_start DATE,
    responsible_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    notes TEXT,
    reminded_for DATE,
    overdue_alerted_for DATE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_env_mon_points_company_id ON env_mon_points (company_id);

CREATE TABLE IF NOT EXISTS env_mon_results (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    point_id INTEGER NOT NULL REFERENCES env_mon_points(id) ON DELETE CASCADE,
    sampled_at TIMESTAMP NOT NULL,
    readings TEXT NOT NULL,
    exceed INTEGER NOT NULL DEFAULT 0,
    lab_ref VARCHAR(80),
    notes TEXT,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_env_mon_results_company_id ON env_mon_results (company_id);
CREATE INDEX IF NOT EXISTS ix_env_mon_results_point_id ON env_mon_results (point_id, sampled_at);

CREATE TABLE IF NOT EXISTS env_complaints (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    ref VARCHAR(24) NOT NULL,
    received_at TIMESTAMP NOT NULL,
    channel VARCHAR(20) NOT NULL,
    category VARCHAR(20) NOT NULL,
    description TEXT NOT NULL,
    location_text VARCHAR(200),
    lat DOUBLE PRECISION,
    lon DOUBLE PRECISION,
    complainant_name VARCHAR(160),
    complainant_contact VARCHAR(200),
    anonymous BOOLEAN NOT NULL DEFAULT FALSE,
    point_id INTEGER,
    severity VARCHAR(10) NOT NULL DEFAULT 'medium',
    status VARCHAR(16) NOT NULL DEFAULT 'new',
    owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    ack_at TIMESTAMP,
    investigation TEXT,
    response TEXT,
    responded_at TIMESTAMP,
    outcome VARCHAR(16),
    closed_at TIMESTAMP,
    wind TEXT,
    history TEXT NOT NULL DEFAULT '[]',
    overdue_alerted VARCHAR(10),
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_env_complaints_company_id ON env_complaints (company_id, received_at);

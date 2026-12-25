-- ISO 14001 environmental management system records (2026-12-26).
CREATE TABLE IF NOT EXISTS ems_settings (
    company_id INTEGER PRIMARY KEY REFERENCES companies(id) ON DELETE CASCADE,
    scope_text TEXT, exclusions TEXT, policy_title VARCHAR(200), policy_approved_on DATE,
    threshold INTEGER NOT NULL DEFAULT 12,
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL, updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS ems_context (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    kind VARCHAR(20) NOT NULL, title VARCHAR(200) NOT NULL, detail TEXT, needs TEXT,
    is_obligation BOOLEAN NOT NULL DEFAULT FALSE, risk_or_opportunity TEXT, active BOOLEAN NOT NULL DEFAULT TRUE, reviewed_on DATE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW(), updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_ems_context_company ON ems_context (company_id);
CREATE TABLE IF NOT EXISTS ems_aspects (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    site VARCHAR(160), activity VARCHAR(200) NOT NULL, aspect VARCHAR(200) NOT NULL, impact VARCHAR(300) NOT NULL,
    condition VARCHAR(12) NOT NULL DEFAULT 'normal', stage VARCHAR(16) NOT NULL DEFAULT 'production',
    severity INTEGER NOT NULL DEFAULT 3, likelihood INTEGER NOT NULL DEFAULT 3, legal BOOLEAN NOT NULL DEFAULT FALSE, concern BOOLEAN NOT NULL DEFAULT FALSE,
    score INTEGER NOT NULL DEFAULT 9, significant BOOLEAN NOT NULL DEFAULT FALSE, controls TEXT, legal_ids TEXT,
    owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL, reviewed_on DATE, active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW(), updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_ems_aspects_company ON ems_aspects (company_id);
CREATE TABLE IF NOT EXISTS ems_objectives (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL, aspect_ids TEXT, metric VARCHAR(120) NOT NULL, unit VARCHAR(30),
    baseline DOUBLE PRECISION, target DOUBLE PRECISION NOT NULL, current DOUBLE PRECISION, target_date DATE NOT NULL,
    owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL, status VARCHAR(12) NOT NULL DEFAULT 'open', history TEXT NOT NULL DEFAULT '[]',
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW(), updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_ems_objectives_company ON ems_objectives (company_id);
CREATE TABLE IF NOT EXISTS ems_objective_actions (
    id SERIAL PRIMARY KEY, objective_id INTEGER NOT NULL REFERENCES ems_objectives(id) ON DELETE CASCADE, company_id INTEGER NOT NULL,
    text VARCHAR(300) NOT NULL, owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL, due_date DATE, done_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_ems_objective_actions_obj ON ems_objective_actions (objective_id);
CREATE TABLE IF NOT EXISTS ems_audits (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL, scope TEXT, auditor VARCHAR(120), planned_on DATE, done_on DATE,
    status VARCHAR(10) NOT NULL DEFAULT 'planned', checklist TEXT NOT NULL DEFAULT '[]', summary TEXT,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW(), updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_ems_audits_company ON ems_audits (company_id);
CREATE TABLE IF NOT EXISTS ems_reviews (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    held_on DATE NOT NULL, attendees TEXT, inputs TEXT NOT NULL DEFAULT '{}', notes TEXT, decisions TEXT NOT NULL DEFAULT '[]',
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_ems_reviews_company ON ems_reviews (company_id);

-- One company structure (2026-12-26): regions, sites, areas, departments, with name aliases for matching module records.
CREATE TABLE IF NOT EXISTS org_units (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    parent_id INTEGER REFERENCES org_units(id) ON DELETE RESTRICT,
    kind VARCHAR(12) NOT NULL DEFAULT 'site',
    name VARCHAR(120) NOT NULL,
    code VARCHAR(30),
    aliases TEXT,
    address VARCHAR(300),
    lat DOUBLE PRECISION,
    lon DOUBLE PRECISION,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_org_units_company ON org_units (company_id);
CREATE TABLE IF NOT EXISTS user_org_units (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    unit_id INTEGER NOT NULL REFERENCES org_units(id) ON DELETE CASCADE,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, unit_id)
);

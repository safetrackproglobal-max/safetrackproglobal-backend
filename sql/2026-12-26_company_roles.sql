-- Custom company roles (2026-12-26): per-area access levels, enforced on every API call.
CREATE TABLE IF NOT EXISTS company_roles (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    name VARCHAR(80) NOT NULL,
    description VARCHAR(300),
    base VARCHAR(12) NOT NULL DEFAULT 'worker',
    permissions TEXT NOT NULL DEFAULT '{}',
    idp_groups TEXT,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_company_roles_name UNIQUE (company_id, name)
);
CREATE TABLE IF NOT EXISTS user_company_roles (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    role_id INTEGER NOT NULL REFERENCES company_roles(id) ON DELETE CASCADE,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    source VARCHAR(10) NOT NULL DEFAULT 'manual',
    assigned_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    assigned_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_user_company_roles_role ON user_company_roles (role_id);

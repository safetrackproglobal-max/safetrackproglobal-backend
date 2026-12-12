-- Compliance frameworks (2026-12-16): frameworks a company switched on, its own requirements, and documents linked to them.
CREATE TABLE IF NOT EXISTS dm_frameworks (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    code VARCHAR(40) NOT NULL,
    name VARCHAR(200) NOT NULL,
    custom BOOLEAN NOT NULL DEFAULT FALSE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_dm_frameworks_company_code UNIQUE (company_id, code)
);
CREATE INDEX IF NOT EXISTS ix_dm_frameworks_company_id ON dm_frameworks (company_id);
CREATE TABLE IF NOT EXISTS dm_framework_reqs (
    id SERIAL PRIMARY KEY,
    framework_id INTEGER NOT NULL REFERENCES dm_frameworks(id) ON DELETE CASCADE,
    clause VARCHAR(20) NOT NULL,
    title VARCHAR(200) NOT NULL,
    position INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_dm_framework_reqs_framework_id ON dm_framework_reqs (framework_id);
CREATE TABLE IF NOT EXISTS dm_framework_links (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    framework_id INTEGER NOT NULL REFERENCES dm_frameworks(id) ON DELETE CASCADE,
    clause VARCHAR(20) NOT NULL,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_dm_framework_links UNIQUE (framework_id, clause, document_id)
);
CREATE INDEX IF NOT EXISTS ix_dm_framework_links_company_id ON dm_framework_links (company_id);
CREATE INDEX IF NOT EXISTS ix_dm_framework_links_framework_id ON dm_framework_links (framework_id);
CREATE INDEX IF NOT EXISTS ix_dm_framework_links_document_id ON dm_framework_links (document_id);

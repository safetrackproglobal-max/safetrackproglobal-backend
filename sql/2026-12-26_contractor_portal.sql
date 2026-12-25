-- Contractor self-service portal (2026-12-26).
CREATE TABLE IF NOT EXISTS contractor_portal_links (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    firm_id INTEGER NOT NULL REFERENCES contractor_firms(id) ON DELETE CASCADE,
    token_hash VARCHAR(64) NOT NULL UNIQUE, token_enc TEXT NOT NULL,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL, created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMP NOT NULL, revoked_at TIMESTAMP, last_used_at TIMESTAMP, uses INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_contractor_portal_links_firm ON contractor_portal_links (firm_id);
CREATE TABLE IF NOT EXISTS contractor_portal_items (
    id SERIAL PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    firm_id INTEGER NOT NULL REFERENCES contractor_firms(id) ON DELETE CASCADE,
    link_id INTEGER REFERENCES contractor_portal_links(id) ON DELETE SET NULL,
    kind VARCHAR(10) NOT NULL, payload TEXT NOT NULL DEFAULT '{}', file_name VARCHAR(200), file_mime VARCHAR(60),
    state VARCHAR(10) NOT NULL DEFAULT 'pending', review_note VARCHAR(500),
    reviewed_by INTEGER REFERENCES users(id) ON DELETE SET NULL, reviewed_at TIMESTAMP, created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_contractor_portal_items_company ON contractor_portal_items (company_id, state);
CREATE TABLE IF NOT EXISTS contractor_portal_reminders (
    doc_id INTEGER PRIMARY KEY REFERENCES contractor_docs(id) ON DELETE CASCADE,
    stage INTEGER NOT NULL DEFAULT 0, sent_at TIMESTAMP
);

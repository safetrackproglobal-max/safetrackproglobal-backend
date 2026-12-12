-- SDS register (2026-12-16): one register of supplier safety data sheets per company, shared by Document Management
-- and the Chemical workspace. Backfills the SDS files already uploaded against chemical register items: each becomes
-- a sheet waiting for review (its revision date has to be read from the sheet by a person).
CREATE TABLE IF NOT EXISTS sds_register (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    product_name VARCHAR(200) NOT NULL,
    product_code VARCHAR(80),
    supplier VARCHAR(160),
    emergency_phone VARCHAR(60),
    cas_numbers TEXT,
    un_number VARCHAR(10),
    signal_word VARCHAR(10),
    pictograms TEXT,
    hazard_statements TEXT,
    precautionary TEXT,
    ppe TEXT,
    first_aid TEXT,
    storage TEXT,
    language VARCHAR(20),
    country VARCHAR(60),
    revision_date DATE,
    version_label VARCHAR(40),
    file VARCHAR(60),
    file_sha256 VARCHAR(64),
    file_pages INTEGER,
    status VARCHAR(12) NOT NULL DEFAULT 'review',
    requested_from VARCHAR(200),
    requested_on DATE,
    request_due DATE,
    approved_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    approved_at TIMESTAMP,
    review_due DATE,
    supersedes_id INTEGER,
    superseded_by_id INTEGER,
    public_token VARCHAR(40) UNIQUE,
    notes TEXT,
    legacy_item_id INTEGER,
    notified_on DATE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_sds_register_company_id ON sds_register (company_id);
CREATE INDEX IF NOT EXISTS ix_sds_register_status ON sds_register (company_id, status);
CREATE TABLE IF NOT EXISTS sds_links (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    sds_id INTEGER NOT NULL REFERENCES sds_register(id) ON DELETE CASCADE,
    item_id INTEGER NOT NULL REFERENCES chem_items(id) ON DELETE CASCADE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_sds_links_sheet_item UNIQUE (sds_id, item_id)
);
CREATE INDEX IF NOT EXISTS ix_sds_links_company_id ON sds_links (company_id);
CREATE INDEX IF NOT EXISTS ix_sds_links_sds_id ON sds_links (sds_id);
CREATE INDEX IF NOT EXISTS ix_sds_links_item_id ON sds_links (item_id);
CREATE TABLE IF NOT EXISTS sds_events (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    sds_id INTEGER NOT NULL REFERENCES sds_register(id) ON DELETE CASCADE,
    action VARCHAR(30) NOT NULL,
    note VARCHAR(400),
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_sds_events_sds_id ON sds_events (sds_id);
CREATE INDEX IF NOT EXISTS ix_sds_events_company_id ON sds_events (company_id);
INSERT INTO sds_register (company_id, product_name, supplier, cas_numbers, file, status, legacy_item_id, notes, created_by, created_at, updated_at)
SELECT i.company_id, i.name, i.supplier, i.cas, i.sds_file, 'review', i.id,
       'Moved from the chemical register: check the revision date on the sheet and approve.', i.created_by, COALESCE(i.sds_uploaded_at, NOW()), NOW()
FROM chem_items i
WHERE i.sds_file IS NOT NULL AND i.sds_file <> ''
  AND NOT EXISTS (SELECT 1 FROM sds_register r WHERE r.legacy_item_id = i.id);
INSERT INTO sds_links (company_id, sds_id, item_id, created_by, created_at)
SELECT r.company_id, r.id, r.legacy_item_id, r.created_by, NOW()
FROM sds_register r
WHERE r.legacy_item_id IS NOT NULL
  AND EXISTS (SELECT 1 FROM chem_items i WHERE i.id = r.legacy_item_id AND i.company_id = r.company_id)
  AND NOT EXISTS (SELECT 1 FROM sds_links l WHERE l.sds_id = r.id AND l.item_id = r.legacy_item_id);

-- SDS register part 3 (2026-12-16): read and acknowledge, mixtures (section 3) and transport (section 14).
ALTER TABLE sds_register ADD COLUMN IF NOT EXISTS ingredients TEXT;
ALTER TABLE sds_register ADD COLUMN IF NOT EXISTS shipping_name VARCHAR(200);
ALTER TABLE sds_register ADD COLUMN IF NOT EXISTS transport_class VARCHAR(20);
ALTER TABLE sds_register ADD COLUMN IF NOT EXISTS packing_group VARCHAR(5);
ALTER TABLE sds_register ADD COLUMN IF NOT EXISTS marine_pollutant BOOLEAN;
CREATE TABLE IF NOT EXISTS sds_reads (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    sds_id INTEGER NOT NULL REFERENCES sds_register(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    requested_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    requested_at TIMESTAMP NOT NULL DEFAULT NOW(),
    due_on DATE,
    read_at TIMESTAMP,
    reminded_on DATE,
    CONSTRAINT uq_sds_reads_sheet_user UNIQUE (sds_id, user_id)
);
CREATE INDEX IF NOT EXISTS ix_sds_reads_company_id ON sds_reads (company_id);
CREATE INDEX IF NOT EXISTS ix_sds_reads_sds_id ON sds_reads (sds_id);
CREATE INDEX IF NOT EXISTS ix_sds_reads_user_id ON sds_reads (user_id);

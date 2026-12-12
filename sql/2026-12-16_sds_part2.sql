-- SDS register part 2 (2026-12-16): one point-of-use QR per store / area listing every current SDS kept there.
CREATE TABLE IF NOT EXISTS sds_locations (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    location VARCHAR(160) NOT NULL,
    token VARCHAR(40) NOT NULL UNIQUE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_sds_locations_company_location UNIQUE (company_id, location)
);
CREATE INDEX IF NOT EXISTS ix_sds_locations_company_id ON sds_locations (company_id);

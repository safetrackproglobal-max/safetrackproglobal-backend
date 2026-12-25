-- Crane mats library (2026-12-25): the mats a company owns, with the maker's rated load, picked in lift plans.
CREATE TABLE IF NOT EXISTS lift_mats (
    id SERIAL PRIMARY KEY,
    company_id INTEGER REFERENCES companies(id) ON DELETE CASCADE,
    owner_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    material VARCHAR(20) NOT NULL DEFAULT 'timber',
    length_m DOUBLE PRECISION NOT NULL,
    width_m DOUBLE PRECISION NOT NULL,
    thickness_mm DOUBLE PRECISION,
    rated_load_t DOUBLE PRECISION,
    weight_kg DOUBLE PRECISION,
    quantity INTEGER,
    notes VARCHAR(300),
    archived BOOLEAN NOT NULL DEFAULT FALSE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_lift_mats_company ON lift_mats (company_id);

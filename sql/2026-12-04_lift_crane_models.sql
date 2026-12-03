-- Crane library: each company's cranes with their load charts (from the maker's chart) - 2026-12-04.
-- Idempotent; applied automatically at startup (AUTO_MIGRATIONS).
CREATE TABLE IF NOT EXISTS lift_crane_models (
    id                SERIAL PRIMARY KEY,
    company_id        INTEGER REFERENCES companies(id) ON DELETE CASCADE,
    owner_id          INTEGER REFERENCES users(id) ON DELETE SET NULL,
    maker             VARCHAR(80)  NOT NULL,
    model             VARCHAR(120) NOT NULL,
    equipment_type    VARCHAR(30)  NOT NULL DEFAULT 'mobile_crane',
    max_capacity_t    DOUBLE PRECISION,
    data              TEXT,
    source            VARCHAR(300),
    is_example        BOOLEAN NOT NULL DEFAULT FALSE,
    verified_by       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    verified_name     VARCHAR(120),
    verified_at       TIMESTAMP,
    archived          BOOLEAN NOT NULL DEFAULT FALSE,
    created_by        INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at        TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_lift_crane_models_company_id ON lift_crane_models (company_id);

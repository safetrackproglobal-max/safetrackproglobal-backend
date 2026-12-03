-- Lifting permits (all types) - 2026-12-03. Idempotent; applied automatically at startup (AUTO_MIGRATIONS).
CREATE TABLE IF NOT EXISTS lift_permits (
    id                SERIAL PRIMARY KEY,
    company_id        INTEGER REFERENCES companies(id) ON DELETE CASCADE,
    plan_id           INTEGER NOT NULL REFERENCES lift_plans(id) ON DELETE CASCADE,
    number            VARCHAR(20)  NOT NULL,
    ptype             VARCHAR(20)  NOT NULL DEFAULT 'general',
    status            VARCHAR(12)  NOT NULL DEFAULT 'draft',
    valid_from        TIMESTAMP,
    valid_to          TIMESTAMP,
    conditions        TEXT,
    extra_conditions  TEXT,
    area_authority    VARCHAR(120),
    receiver_name     VARCHAR(120),
    issued_by         INTEGER REFERENCES users(id) ON DELETE SET NULL,
    issued_at         TIMESTAMP,
    accepted_by       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    accepted_at       TIMESTAMP,
    closed_at         TIMESTAMP,
    close_note        VARCHAR(1000),
    suspend_reason    VARCHAR(500),
    created_by        INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at        TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_lift_permits_plan_id ON lift_permits (plan_id);
CREATE INDEX IF NOT EXISTS ix_lift_permits_company_id ON lift_permits (company_id);

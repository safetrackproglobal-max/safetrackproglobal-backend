-- Lift plan templates, lifting competence cards and plan revisions - 2026-12-06.
-- Idempotent; applied automatically at startup (AUTO_MIGRATIONS).
CREATE TABLE IF NOT EXISTS lift_templates (
    id              SERIAL PRIMARY KEY,
    company_id      INTEGER REFERENCES companies(id) ON DELETE CASCADE,
    owner_id        INTEGER REFERENCES users(id) ON DELETE SET NULL,
    name            VARCHAR(160) NOT NULL,
    industry        VARCHAR(30),
    equipment_type  VARCHAR(30) NOT NULL DEFAULT 'mobile_crane',
    lift_method     VARCHAR(12) NOT NULL DEFAULT 'single',
    description     VARCHAR(500),
    data            TEXT,
    created_by      INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_lift_templates_company_id ON lift_templates (company_id);
CREATE TABLE IF NOT EXISTS lift_cards (
    id              SERIAL PRIMARY KEY,
    company_id      INTEGER REFERENCES companies(id) ON DELETE CASCADE,
    owner_id        INTEGER REFERENCES users(id) ON DELETE SET NULL,
    user_id         INTEGER REFERENCES users(id) ON DELETE SET NULL,
    worker_id       INTEGER REFERENCES contractor_workers(id) ON DELETE SET NULL,
    person_name     VARCHAR(120) NOT NULL,
    role            VARCHAR(20) NOT NULL,
    scheme          VARCHAR(80),
    card_no         VARCHAR(80),
    equipment       TEXT,
    expires_on      DATE,
    notes           VARCHAR(300),
    archived        BOOLEAN NOT NULL DEFAULT FALSE,
    created_by      INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_lift_cards_company_id ON lift_cards (company_id);
CREATE TABLE IF NOT EXISTS lift_revisions (
    id              SERIAL PRIMARY KEY,
    company_id      INTEGER REFERENCES companies(id) ON DELETE CASCADE,
    plan_id         INTEGER NOT NULL REFERENCES lift_plans(id) ON DELETE CASCADE,
    rev             VARCHAR(4) NOT NULL,
    reason          VARCHAR(300),
    snapshot        TEXT,
    created_by      INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_lift_revisions_plan_id ON lift_revisions (plan_id);

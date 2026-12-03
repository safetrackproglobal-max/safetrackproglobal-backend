-- Lifting operations (lift plans, drawings, attachments, audit log) - 2026-12-02
-- Idempotent: applied automatically at startup (AUTO_MIGRATIONS) and safe to run again.

CREATE TABLE IF NOT EXISTS lift_plans (
    id               SERIAL PRIMARY KEY,
    company_id       INTEGER REFERENCES companies(id) ON DELETE CASCADE,
    ref              VARCHAR(20)  NOT NULL,
    title            VARCHAR(200) NOT NULL,
    site             VARCHAR(200),
    industry         VARCHAR(30),
    equipment_type   VARCHAR(30)  NOT NULL DEFAULT 'mobile_crane',
    lift_method      VARCHAR(12)  NOT NULL DEFAULT 'single',
    planned_start    TIMESTAMP,
    planned_end      TIMESTAMP,
    status           VARCHAR(16)  NOT NULL DEFAULT 'draft',
    category         VARCHAR(10)  NOT NULL DEFAULT 'routine',
    data             TEXT,
    result           TEXT,
    drawing          TEXT,
    checklist        TEXT,
    briefing         TEXT,
    supervisor_id    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    submitted_at     TIMESTAMP,
    approved_by      INTEGER REFERENCES users(id) ON DELETE SET NULL,
    approved_at      TIMESTAMP,
    approval_note    VARCHAR(1000),
    started_at       TIMESTAMP,
    started_by       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    wind_at_start    DOUBLE PRECISION,
    completed_at     TIMESTAMP,
    outcome          VARCHAR(12),
    completion_note  TEXT,
    near_miss        BOOLEAN NOT NULL DEFAULT FALSE,
    created_by       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at       TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_lift_plans_company_id ON lift_plans (company_id);
CREATE INDEX IF NOT EXISTS ix_lift_plans_created_by ON lift_plans (created_by);
CREATE INDEX IF NOT EXISTS ix_lift_plans_status ON lift_plans (status);

CREATE TABLE IF NOT EXISTS lift_attachments (
    id             SERIAL PRIMARY KEY,
    plan_id        INTEGER NOT NULL REFERENCES lift_plans(id) ON DELETE CASCADE,
    company_id     INTEGER REFERENCES companies(id) ON DELETE CASCADE,
    kind           VARCHAR(16)  NOT NULL DEFAULT 'drawing',
    file_name      VARCHAR(80)  NOT NULL,
    original_name  VARCHAR(200),
    mime           VARCHAR(60)  NOT NULL,
    file_size      INTEGER,
    has_preview    BOOLEAN NOT NULL DEFAULT FALSE,
    uploaded_by    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at     TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_lift_attachments_plan_id ON lift_attachments (plan_id);

CREATE TABLE IF NOT EXISTS lift_log (
    id          SERIAL PRIMARY KEY,
    plan_id     INTEGER NOT NULL REFERENCES lift_plans(id) ON DELETE CASCADE,
    company_id  INTEGER REFERENCES companies(id) ON DELETE CASCADE,
    kind        VARCHAR(16) NOT NULL,
    text        VARCHAR(1000) NOT NULL,
    user_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at  TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_lift_log_plan_id ON lift_log (plan_id);

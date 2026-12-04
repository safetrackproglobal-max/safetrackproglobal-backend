-- Site check issues (2026-12-07): every hazard a photo / video check finds, its fix action and the after-photo proof.
CREATE TABLE IF NOT EXISTS vision_issues (
    id SERIAL PRIMARY KEY,
    company_id INTEGER REFERENCES companies(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    report_id INTEGER NOT NULL REFERENCES vision_reports(id) ON DELETE CASCADE,
    finding_id INTEGER NOT NULL,
    finding_ids TEXT,
    count INTEGER NOT NULL DEFAULT 1,
    key VARCHAR(40) NOT NULL,
    title VARCHAR(200) NOT NULL,
    category VARCHAR(60),
    risk VARCHAR(10),
    score INTEGER,
    level VARCHAR(10),
    location VARCHAR(200),
    status VARCHAR(16) NOT NULL DEFAULT 'open',
    capa_id INTEGER REFERENCES corrective_actions(id) ON DELETE SET NULL,
    after_files TEXT,
    fix_note TEXT,
    override_reason TEXT,
    fixed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    fixed_at TIMESTAMP,
    dismissed_reason VARCHAR(300),
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_vision_issues_company_id ON vision_issues (company_id);
CREATE INDEX IF NOT EXISTS ix_vision_issues_user_id ON vision_issues (user_id);
CREATE INDEX IF NOT EXISTS ix_vision_issues_report_id ON vision_issues (report_id);
CREATE INDEX IF NOT EXISTS ix_vision_issues_capa_id ON vision_issues (capa_id);
CREATE INDEX IF NOT EXISTS ix_vision_issues_status ON vision_issues (company_id, status);

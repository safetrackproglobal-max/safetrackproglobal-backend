-- 2027-01-06 graded practice exams, kept 180 days so the certificate can be made after the plan is paid
CREATE TABLE IF NOT EXISTS exam_kept (
    session_id VARCHAR(100) PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    score DOUBLE PRECISION,
    passed BOOLEAN NOT NULL DEFAULT FALSE,
    certificate_id VARCHAR(100),
    data TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_exam_kept_user_id ON exam_kept (user_id);
CREATE INDEX IF NOT EXISTS ix_exam_kept_created_at ON exam_kept (created_at);

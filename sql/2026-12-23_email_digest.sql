-- E-mail digests (2026-12-23): alert e-mails held for hourly / daily / weekly summaries. Idempotent.
CREATE TABLE IF NOT EXISTS email_digest_items (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    subject VARCHAR(255) NOT NULL,
    body TEXT,
    batch VARCHAR(32),
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_email_digest_items_user_id ON email_digest_items (user_id);
CREATE INDEX IF NOT EXISTS ix_email_digest_items_batch ON email_digest_items (batch);

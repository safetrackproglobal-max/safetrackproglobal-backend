-- Offline incident reports (2026-12-26): a report sent again after a patchy connection is recognised, not doubled.
CREATE TABLE IF NOT EXISTS incident_client_ids (
    client_id VARCHAR(64) PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    incident_id INTEGER NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

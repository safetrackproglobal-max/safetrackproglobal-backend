-- Safety record sharing with clients (2026-11-28)
CREATE TABLE IF NOT EXISTS safety_shares (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	token_hash VARCHAR(64) NOT NULL, 
	client_name VARCHAR(160) NOT NULL, 
	client_email VARCHAR(200), 
	message VARCHAR(1000), 
	modules TEXT NOT NULL, 
	period_days INTEGER NOT NULL, 
	include_gaps BOOLEAN NOT NULL, 
	expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	revoked_at TIMESTAMP WITHOUT TIME ZONE, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	view_count INTEGER NOT NULL, 
	last_viewed_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_safety_shares_company_id ON safety_shares (company_id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_safety_shares_token_hash ON safety_shares (token_hash);
CREATE TABLE IF NOT EXISTS safety_share_views (
	id SERIAL NOT NULL, 
	share_id INTEGER NOT NULL, 
	viewed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	kind VARCHAR(8) NOT NULL, 
	ip_hash VARCHAR(16), 
	agent VARCHAR(160), 
	PRIMARY KEY (id), 
	FOREIGN KEY(share_id) REFERENCES safety_shares (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_safety_share_views_share_id ON safety_share_views (share_id);

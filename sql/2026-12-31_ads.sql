-- Ads (2026-12-31): which ad a visit came from, and demo requests kept on the server.
ALTER TABLE pv_events ADD COLUMN IF NOT EXISTS utm_medium VARCHAR(30);
ALTER TABLE pv_events ADD COLUMN IF NOT EXISTS utm_content VARCHAR(60);
ALTER TABLE pv_events ADD COLUMN IF NOT EXISTS utm_term VARCHAR(80);
CREATE TABLE IF NOT EXISTS demo_requests (
	id SERIAL NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
	name VARCHAR(100) NOT NULL,
	email VARCHAR(254) NOT NULL,
	company VARCHAR(200),
	phone VARCHAR(30),
	country VARCHAR(60),
	industry VARCHAR(60),
	team_size VARCHAR(20),
	topic VARCHAR(60),
	message VARCHAR(2000),
	page VARCHAR(200),
	utm_source VARCHAR(60),
	utm_campaign VARCHAR(60),
	utm_content VARCHAR(60),
	utm_term VARCHAR(80),
	mailed BOOLEAN NOT NULL DEFAULT FALSE,
	status VARCHAR(12) NOT NULL DEFAULT 'new',
	note VARCHAR(1000),
	handled_by INTEGER,
	handled_at TIMESTAMP WITHOUT TIME ZONE,
	PRIMARY KEY (id),
	FOREIGN KEY(handled_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_demo_requests_created_at ON demo_requests (created_at);
CREATE INDEX IF NOT EXISTS ix_demo_requests_email ON demo_requests (email);
CREATE INDEX IF NOT EXISTS ix_demo_requests_status ON demo_requests (status);

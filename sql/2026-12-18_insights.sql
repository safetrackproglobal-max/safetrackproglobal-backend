-- Platform insights (2026-12-18): page events without cookies, lasting IP blocks, user controls, sign-up reminders.
CREATE TABLE IF NOT EXISTS pv_events (
	id SERIAL NOT NULL, 
	day DATE NOT NULL, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	visitor VARCHAR(16) NOT NULL, 
	user_id INTEGER, 
	ev VARCHAR(20) NOT NULL, 
	path VARCHAR(200) NOT NULL, 
	ref VARCHAR(120), 
	country VARCHAR(40), 
	lang VARCHAR(12), 
	device VARCHAR(8), 
	utm_source VARCHAR(60), 
	utm_campaign VARCHAR(60), 
	detail VARCHAR(80), 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_pv_events_visitor ON pv_events (visitor);
CREATE INDEX IF NOT EXISTS ix_pv_events_day ON pv_events (day);
CREATE INDEX IF NOT EXISTS ix_pv_events_user_id ON pv_events (user_id);
CREATE TABLE IF NOT EXISTS sec_ip_blocks (
	id SERIAL NOT NULL, 
	ip VARCHAR(64) NOT NULL, 
	until TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	reason VARCHAR(300), 
	user_id INTEGER, 
	by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	lifted_at TIMESTAMP WITHOUT TIME ZONE, 
	lifted_by INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(lifted_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_sec_ip_blocks_ip ON sec_ip_blocks (ip);
CREATE TABLE IF NOT EXISTS user_controls (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	action VARCHAR(10) NOT NULL, 
	reason VARCHAR(500), 
	ip_block_id INTEGER, 
	by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(ip_block_id) REFERENCES sec_ip_blocks (id) ON DELETE SET NULL, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_user_controls_user_id ON user_controls (user_id);
CREATE TABLE IF NOT EXISTS signup_nudges (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	stage VARCHAR(20) NOT NULL, 
	kind VARCHAR(10) NOT NULL, 
	note VARCHAR(500), 
	by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_signup_nudges_user_id ON signup_nudges (user_id);

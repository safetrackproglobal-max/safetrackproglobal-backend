-- Site sign-in (2026-12-11): gates with a QR code and the sign-in / sign-out log.
CREATE TABLE IF NOT EXISTS site_points (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	site VARCHAR(200), 
	token VARCHAR(32) NOT NULL, 
	active BOOLEAN NOT NULL, 
	rules TEXT, 
	ask_phone BOOLEAN NOT NULL, 
	ask_host BOOLEAN NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	UNIQUE (token), 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_site_points_company_id ON site_points (company_id);
CREATE TABLE IF NOT EXISTS site_visits (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	point_id INTEGER NOT NULL, 
	kind VARCHAR(12) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	org VARCHAR(160), 
	phone VARCHAR(40), 
	host VARCHAR(160), 
	purpose VARCHAR(200), 
	user_id INTEGER, 
	worker_id INTEGER, 
	pass_hash VARCHAR(64), 
	rules_ack BOOLEAN NOT NULL, 
	signed_in_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	signed_out_at TIMESTAMP WITHOUT TIME ZONE, 
	out_by VARCHAR(8), 
	out_user INTEGER, 
	added_by INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(point_id) REFERENCES site_points (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(out_user) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(added_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_site_visits_company_id ON site_visits (company_id);
CREATE INDEX IF NOT EXISTS ix_site_visits_user_id ON site_visits (user_id);
CREATE INDEX IF NOT EXISTS ix_site_visits_pass_hash ON site_visits (pass_hash);
CREATE INDEX IF NOT EXISTS ix_site_visits_signed_in_at ON site_visits (signed_in_at);
CREATE INDEX IF NOT EXISTS ix_site_visits_point_id ON site_visits (point_id);

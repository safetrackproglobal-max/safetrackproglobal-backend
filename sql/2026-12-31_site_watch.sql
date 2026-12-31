-- 2026-12-31 Project sites with live watch: sites, alerts, steps; permits and lift plans can belong to a site
CREATE TABLE IF NOT EXISTS hpp_sites (
	id SERIAL NOT NULL, 
	project_id INTEGER NOT NULL, 
	company_id INTEGER, 
	name VARCHAR(120) NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	shape VARCHAR(8) NOT NULL, 
	geometry TEXT NOT NULL, 
	lat FLOAT NOT NULL, 
	lon FLOAT NOT NULL, 
	country VARCHAR(80), 
	tz VARCHAR(60), 
	watch BOOLEAN NOT NULL, 
	always BOOLEAN NOT NULL, 
	hours_from VARCHAR(5) NOT NULL, 
	hours_to VARCHAR(5) NOT NULL, 
	days VARCHAR(7) NOT NULL, 
	works TEXT, 
	limits TEXT, 
	people TEXT, 
	words VARCHAR(300), 
	status TEXT, 
	slow TEXT, 
	known_heat TEXT, 
	weather_at TIMESTAMP WITHOUT TIME ZONE, 
	checked_at TIMESTAMP WITHOUT TIME ZONE, 
	next_check_at TIMESTAMP WITHOUT TIME ZONE, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES hpp_projects (id) ON DELETE CASCADE, 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_hpp_sites_company_id ON hpp_sites (company_id);
CREATE INDEX IF NOT EXISTS ix_hpp_sites_next_check_at ON hpp_sites (next_check_at);
CREATE INDEX IF NOT EXISTS ix_hpp_sites_project_id ON hpp_sites (project_id);
CREATE TABLE IF NOT EXISTS hpp_site_alerts (
	id SERIAL NOT NULL, 
	site_id INTEGER NOT NULL, 
	project_id INTEGER NOT NULL, 
	company_id INTEGER, 
	key VARCHAR(60) NOT NULL, 
	open_key VARCHAR(80), 
	family VARCHAR(12) NOT NULL, 
	level VARCHAR(6) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	data TEXT NOT NULL, 
	status VARCHAR(8) NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	seen_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	told TEXT, 
	step INTEGER NOT NULL, 
	next_step_at TIMESTAMP WITHOUT TIME ZONE, 
	decision VARCHAR(10), 
	answered_by INTEGER, 
	answered_at TIMESTAMP WITHOUT TIME ZONE, 
	note VARCHAR(500), 
	cleared_at TIMESTAMP WITHOUT TIME ZONE, 
	restarted_by INTEGER, 
	restarted_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(site_id) REFERENCES hpp_sites (id) ON DELETE CASCADE, 
	FOREIGN KEY(project_id) REFERENCES hpp_projects (id) ON DELETE CASCADE, 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	UNIQUE (open_key), 
	FOREIGN KEY(answered_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(restarted_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_hpp_site_alerts_company_id ON hpp_site_alerts (company_id);
CREATE INDEX IF NOT EXISTS ix_hpp_site_alerts_next_step_at ON hpp_site_alerts (next_step_at);
CREATE INDEX IF NOT EXISTS ix_hpp_site_alerts_project_id ON hpp_site_alerts (project_id);
CREATE INDEX IF NOT EXISTS ix_hpp_site_alerts_site_id ON hpp_site_alerts (site_id);
CREATE TABLE IF NOT EXISTS hpp_site_events (
	id SERIAL NOT NULL, 
	alert_id INTEGER NOT NULL, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	user_name VARCHAR(120), 
	what VARCHAR(600) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(alert_id) REFERENCES hpp_site_alerts (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_hpp_site_events_alert_id ON hpp_site_events (alert_id);
ALTER TABLE hpp_links ADD COLUMN IF NOT EXISTS site_id INTEGER REFERENCES hpp_sites (id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS ix_hpp_links_site_id ON hpp_links (site_id);

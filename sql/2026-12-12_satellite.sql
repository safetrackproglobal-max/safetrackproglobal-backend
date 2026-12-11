-- Satellite monitoring (2026-12-12): sites, observations, images, alerts.
CREATE TABLE IF NOT EXISTS sat_sites (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	geometry TEXT NOT NULL, 
	area_ha FLOAT NOT NULL, 
	centroid_lat FLOAT NOT NULL, 
	centroid_lon FLOAT NOT NULL, 
	buffer_m INTEGER NOT NULL, 
	fire_km FLOAT NOT NULL, 
	permitted_ha FLOAT, 
	active BOOLEAN NOT NULL, 
	running_since TIMESTAMP WITHOUT TIME ZONE, 
	last_error VARCHAR(300), 
	last_land_at TIMESTAMP WITHOUT TIME ZONE, 
	last_water_at TIMESTAMP WITHOUT TIME ZONE, 
	last_fire_at TIMESTAMP WITHOUT TIME ZONE, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_sat_sites_company_id ON sat_sites (company_id);
CREATE TABLE IF NOT EXISTS sat_obs (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	site_id INTEGER NOT NULL, 
	kind VARCHAR(12) NOT NULL, 
	period_from DATE NOT NULL, 
	period_to DATE NOT NULL, 
	data TEXT NOT NULL, 
	pu FLOAT NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_sat_obs UNIQUE (site_id, kind, period_from, period_to), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(site_id) REFERENCES sat_sites (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_sat_obs_company_id ON sat_obs (company_id);
CREATE INDEX IF NOT EXISTS ix_sat_obs_site_id ON sat_obs (site_id);
CREATE TABLE IF NOT EXISTS sat_images (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	site_id INTEGER NOT NULL, 
	kind VARCHAR(12) NOT NULL, 
	period_from DATE NOT NULL, 
	period_to DATE NOT NULL, 
	bbox VARCHAR(200) NOT NULL, 
	path VARCHAR(300) NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_sat_image UNIQUE (site_id, kind, period_from, period_to), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(site_id) REFERENCES sat_sites (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_sat_images_site_id ON sat_images (site_id);
CREATE INDEX IF NOT EXISTS ix_sat_images_company_id ON sat_images (company_id);
CREATE TABLE IF NOT EXISTS sat_alerts (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	site_id INTEGER NOT NULL, 
	kind VARCHAR(24) NOT NULL, 
	dedupe_key VARCHAR(160) NOT NULL, 
	level VARCHAR(8) NOT NULL, 
	title VARCHAR(255) NOT NULL, 
	detail TEXT, 
	lat FLOAT, 
	lon FLOAT, 
	observed_at TIMESTAMP WITHOUT TIME ZONE, 
	detected_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	reviewed_by INTEGER, 
	reviewed_at TIMESTAMP WITHOUT TIME ZONE, 
	note VARCHAR(1000), 
	capa_id INTEGER, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_sat_alert UNIQUE (company_id, dedupe_key), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(site_id) REFERENCES sat_sites (id) ON DELETE CASCADE, 
	FOREIGN KEY(reviewed_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_sat_alerts_company_id ON sat_alerts (company_id);
CREATE INDEX IF NOT EXISTS ix_sat_alerts_site_id ON sat_alerts (site_id);
CREATE INDEX IF NOT EXISTS ix_sat_alerts_open ON sat_alerts (company_id, status, detected_at);

-- 2026-12-31 part 3: crew on permits, emergency places, measured wind, alert language
CREATE TABLE IF NOT EXISTS permit_crew (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	permit_id INTEGER NOT NULL, 
	user_id INTEGER, 
	worker_id INTEGER, 
	name VARCHAR(160) NOT NULL, 
	role VARCHAR(20) NOT NULL, 
	added_by INTEGER, 
	added_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	removed_by INTEGER, 
	removed_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(permit_id) REFERENCES work_permits (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(worker_id) REFERENCES contractor_workers (id) ON DELETE SET NULL, 
	FOREIGN KEY(added_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(removed_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_permit_crew_company_id ON permit_crew (company_id);
CREATE INDEX IF NOT EXISTS ix_permit_crew_permit_id ON permit_crew (permit_id);
CREATE INDEX IF NOT EXISTS ix_permit_crew_user_id ON permit_crew (user_id);
CREATE INDEX IF NOT EXISTS ix_permit_crew_worker_id ON permit_crew (worker_id);
CREATE TABLE IF NOT EXISTS hpp_site_places (
	id SERIAL NOT NULL, 
	site_id INTEGER NOT NULL, 
	kind VARCHAR(16) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	lat FLOAT NOT NULL, 
	lon FLOAT NOT NULL, 
	phone VARCHAR(40), 
	address VARCHAR(200), 
	note VARCHAR(300), 
	minutes INTEGER, 
	source VARCHAR(10) NOT NULL, 
	added_by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(site_id) REFERENCES hpp_sites (id) ON DELETE CASCADE, 
	FOREIGN KEY(added_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_hpp_site_places_site_id ON hpp_site_places (site_id);
CREATE TABLE IF NOT EXISTS hpp_site_winds (
	id SERIAL NOT NULL, 
	site_id INTEGER NOT NULL, 
	wind FLOAT, 
	gust FLOAT, 
	height_m FLOAT, 
	place VARCHAR(120), 
	instrument VARCHAR(120), 
	measured_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	by INTEGER, 
	"off" BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(site_id) REFERENCES hpp_sites (id) ON DELETE CASCADE, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_hpp_site_winds_measured_at ON hpp_site_winds (measured_at);
CREATE INDEX IF NOT EXISTS ix_hpp_site_winds_site_id ON hpp_site_winds (site_id);
CREATE TABLE IF NOT EXISTS alert_languages (
	user_id INTEGER NOT NULL, 
	lang VARCHAR(8) NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
ALTER TABLE hpp_sites ADD COLUMN IF NOT EXISTS emergency TEXT;

-- 2027-01-02 activities, photos and costs of a project can belong to a site; each site has its own part of the daily log
ALTER TABLE hpp_activities ADD COLUMN IF NOT EXISTS site_id INTEGER REFERENCES hpp_sites (id) ON DELETE SET NULL;
ALTER TABLE hpp_photos ADD COLUMN IF NOT EXISTS site_id INTEGER REFERENCES hpp_sites (id) ON DELETE SET NULL;
ALTER TABLE hpp_costs ADD COLUMN IF NOT EXISTS site_id INTEGER REFERENCES hpp_sites (id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS ix_hpp_activities_site_id ON hpp_activities (site_id);
CREATE INDEX IF NOT EXISTS ix_hpp_photos_site_id ON hpp_photos (site_id);
CREATE INDEX IF NOT EXISTS ix_hpp_costs_site_id ON hpp_costs (site_id);
ALTER TABLE hpp_sites ADD COLUMN IF NOT EXISTS plan_watch BOOLEAN NOT NULL DEFAULT TRUE;
CREATE TABLE IF NOT EXISTS hpp_site_days (
	id SERIAL NOT NULL, 
	project_id INTEGER NOT NULL, 
	site_id INTEGER NOT NULL, 
	day DATE NOT NULL, 
	workers INTEGER, 
	hours FLOAT, 
	work_done TEXT, 
	problems TEXT, 
	logged_by INTEGER, 
	logged_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_hpp_site_days UNIQUE (site_id, day), 
	FOREIGN KEY(project_id) REFERENCES hpp_projects (id) ON DELETE CASCADE, 
	FOREIGN KEY(site_id) REFERENCES hpp_sites (id) ON DELETE CASCADE, 
	FOREIGN KEY(logged_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_hpp_site_days_project_id ON hpp_site_days (project_id);
CREATE INDEX IF NOT EXISTS ix_hpp_site_days_site_id ON hpp_site_days (site_id);

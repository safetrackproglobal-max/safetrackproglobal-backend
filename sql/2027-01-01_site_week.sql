-- 2027-01-01 weekly look back of a project site
CREATE TABLE IF NOT EXISTS hpp_site_weeks (
	id SERIAL NOT NULL, 
	site_id INTEGER NOT NULL, 
	week DATE NOT NULL, 
	sent BOOLEAN NOT NULL DEFAULT FALSE, 
	note TEXT, 
	note_by VARCHAR(160), 
	note_at TIMESTAMP WITHOUT TIME ZONE, 
	actions TEXT, 
	read_by TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_hpp_site_weeks UNIQUE (site_id, week), 
	FOREIGN KEY(site_id) REFERENCES hpp_sites (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_hpp_site_weeks_site_id ON hpp_site_weeks (site_id);
ALTER TABLE hpp_sites ADD COLUMN IF NOT EXISTS weekly BOOLEAN NOT NULL DEFAULT TRUE;

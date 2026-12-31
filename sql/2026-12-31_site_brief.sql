-- 2026-12-31 part 2: records of a site, morning brief, phone alerts
CREATE TABLE IF NOT EXISTS hpp_site_items (
	id SERIAL NOT NULL, 
	site_id INTEGER NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	ref_id INTEGER NOT NULL, 
	"off" BOOLEAN NOT NULL, 
	added_by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_hpp_site_items UNIQUE (site_id, kind, ref_id), 
	FOREIGN KEY(site_id) REFERENCES hpp_sites (id) ON DELETE CASCADE, 
	FOREIGN KEY(added_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_hpp_site_items_site_id ON hpp_site_items (site_id);
CREATE TABLE IF NOT EXISTS hpp_site_briefs (
	id SERIAL NOT NULL, 
	site_id INTEGER NOT NULL, 
	day DATE NOT NULL, 
	data TEXT, 
	read_by TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_hpp_site_briefs UNIQUE (site_id, day), 
	FOREIGN KEY(site_id) REFERENCES hpp_sites (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_hpp_site_briefs_site_id ON hpp_site_briefs (site_id);
CREATE TABLE IF NOT EXISTS push_devices (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	endpoint VARCHAR(1000) NOT NULL, 
	p256dh VARCHAR(120) NOT NULL, 
	auth VARCHAR(40) NOT NULL, 
	label VARCHAR(80), 
	fails INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	last_ok_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	UNIQUE (endpoint)
);
CREATE INDEX IF NOT EXISTS ix_push_devices_user_id ON push_devices (user_id);
ALTER TABLE hpp_sites ADD COLUMN IF NOT EXISTS brief BOOLEAN NOT NULL DEFAULT TRUE;

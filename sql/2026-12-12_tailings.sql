-- Tailings storage facilities (2026-12-12): GISTM-style register for satellite sites of kind tailings.
CREATE TABLE IF NOT EXISTS sat_tsf (
	site_id INTEGER NOT NULL, 
	company_id INTEGER NOT NULL, 
	consequence VARCHAR(12), 
	raise_method VARCHAR(20), 
	height_m FLOAT, 
	status VARCHAR(14) NOT NULL, 
	eor_name VARCHAR(160), 
	last_dsr DATE, 
	next_dsr_due DATE, 
	pond_alert_pct FLOAT NOT NULL, 
	notes VARCHAR(1000), 
	updated_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (site_id), 
	FOREIGN KEY(site_id) REFERENCES sat_sites (id) ON DELETE CASCADE, 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_sat_tsf_company_id ON sat_tsf (company_id);
ALTER TABLE sat_sites ADD COLUMN IF NOT EXISTS insar BOOLEAN;

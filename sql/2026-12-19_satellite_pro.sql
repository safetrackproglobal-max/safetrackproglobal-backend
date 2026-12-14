-- Satellite pro (2026-12-19): rain / flood forecast settings, InSAR rate + measurement points, protected areas, heat sources (flares), history.
ALTER TABLE sat_sites ADD COLUMN IF NOT EXISTS catchment_ha FLOAT;
ALTER TABLE sat_sites ADD COLUMN IF NOT EXISTS runoff_coef FLOAT;
ALTER TABLE sat_sites ADD COLUMN IF NOT EXISTS storage_m3 FLOAT;
ALTER TABLE sat_sites ADD COLUMN IF NOT EXISTS pump_m3_day FLOAT;
ALTER TABLE sat_sites ADD COLUMN IF NOT EXISTS rain_alert_mm FLOAT;
ALTER TABLE sat_sites ADD COLUMN IF NOT EXISTS insar_rate_mm_yr FLOAT;
ALTER TABLE sat_sites ADD COLUMN IF NOT EXISTS insar_burst VARCHAR(40);
ALTER TABLE sat_sites ADD COLUMN IF NOT EXISTS methane BOOLEAN;
ALTER TABLE sat_sites ADD COLUMN IF NOT EXISTS slick BOOLEAN;
ALTER TABLE sat_sites ADD COLUMN IF NOT EXISTS history_month INTEGER;
ALTER TABLE sat_sites ADD COLUMN IF NOT EXISTS last_flood_at TIMESTAMP WITHOUT TIME ZONE;
ALTER TABLE sat_sites ADD COLUMN IF NOT EXISTS last_zone_at TIMESTAMP WITHOUT TIME ZONE;
ALTER TABLE sat_sites ADD COLUMN IF NOT EXISTS last_emis_at TIMESTAMP WITHOUT TIME ZONE;
ALTER TABLE sat_sites ADD COLUMN IF NOT EXISTS last_history_at TIMESTAMP WITHOUT TIME ZONE;
CREATE TABLE IF NOT EXISTS sat_targets (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	site_id INTEGER NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	lat FLOAT NOT NULL, 
	lon FLOAT NOT NULL, 
	radius_m INTEGER NOT NULL, 
	rate_alert_mm_yr FLOAT, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(site_id) REFERENCES sat_sites (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_sat_targets_company_id ON sat_targets (company_id);
CREATE INDEX IF NOT EXISTS ix_sat_targets_site_id ON sat_targets (site_id);
CREATE TABLE IF NOT EXISTS sat_zones (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	site_id INTEGER NOT NULL, 
	source VARCHAR(10) NOT NULL, 
	osm_id VARCHAR(30), 
	name VARCHAR(160) NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	designation VARCHAR(120), 
	protect_class VARCHAR(10), 
	geometry TEXT NOT NULL, 
	area_ha FLOAT, 
	alert_m INTEGER NOT NULL, 
	distance_m FLOAT, 
	overlap_ha FLOAT, 
	active BOOLEAN NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(site_id) REFERENCES sat_sites (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_sat_zones_site_id ON sat_zones (site_id);
CREATE INDEX IF NOT EXISTS ix_sat_zones_company_id ON sat_zones (company_id);
CREATE TABLE IF NOT EXISTS sat_heat (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	site_id INTEGER NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	lat FLOAT NOT NULL, 
	lon FLOAT NOT NULL, 
	radius_m INTEGER NOT NULL, 
	auto BOOLEAN NOT NULL, 
	first_seen DATE, 
	last_seen DATE, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(site_id) REFERENCES sat_sites (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_sat_heat_company_id ON sat_heat (company_id);
CREATE INDEX IF NOT EXISTS ix_sat_heat_site_id ON sat_heat (site_id);

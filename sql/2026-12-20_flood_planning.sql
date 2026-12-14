-- Flood planning (2026-12-20): forecast pins and their daily forecasts (satellite sites use sat_obs).
CREATE TABLE IF NOT EXISTS flood_places (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	lat FLOAT NOT NULL, 
	lon FLOAT NOT NULL, 
	match_words VARCHAR(300), 
	rain_alert_mm FLOAT, 
	catchment_ha FLOAT, 
	runoff_coef FLOAT, 
	storage_m3 FLOAT, 
	pump_m3_day FLOAT, 
	active BOOLEAN NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_flood_places_company_id ON flood_places (company_id);
CREATE TABLE IF NOT EXISTS flood_forecasts (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	place_id INTEGER NOT NULL, 
	day DATE NOT NULL, 
	level VARCHAR(8), 
	data TEXT NOT NULL, 
	notified VARCHAR(8), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_flood_forecast_day UNIQUE (place_id, day), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(place_id) REFERENCES flood_places (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_flood_forecasts_company_id ON flood_forecasts (company_id);
CREATE INDEX IF NOT EXISTS ix_flood_forecasts_place_id ON flood_forecasts (place_id);

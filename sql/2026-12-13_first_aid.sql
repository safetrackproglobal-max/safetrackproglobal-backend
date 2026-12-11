-- First aid (2026-12-13): site emergency info and needs, treatment log, first-aid requests.
CREATE TABLE IF NOT EXISTS fa_sites (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	hazard VARCHAR(8) NOT NULL, 
	headcount INTEGER NOT NULL, 
	shifts INTEGER NOT NULL, 
	hospital_name VARCHAR(160), 
	hospital_address VARCHAR(300), 
	hospital_phone VARCHAR(40), 
	travel_minutes INTEGER, 
	emergency_number VARCHAR(40), 
	kit_locations VARCHAR(1000), 
	aed_locations VARCHAR(1000), 
	notes VARCHAR(1000), 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_fa_sites_company_id ON fa_sites (company_id);
CREATE TABLE IF NOT EXISTS fa_treatments (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	site VARCHAR(120), 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	patient VARCHAR(160) NOT NULL, 
	injury VARCHAR(10) NOT NULL, 
	body_part VARCHAR(80), 
	what_happened VARCHAR(1000) NOT NULL, 
	treatments TEXT NOT NULL, 
	other_text VARCHAR(500), 
	outcome VARCHAR(12) NOT NULL, 
	check_recordable BOOLEAN NOT NULL, 
	incident_id INTEGER, 
	given_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(incident_id) REFERENCES incidents (id) ON DELETE SET NULL, 
	FOREIGN KEY(given_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_fa_treatments_company_id ON fa_treatments (company_id);
CREATE INDEX IF NOT EXISTS ix_fa_treatments_at ON fa_treatments (at);
CREATE TABLE IF NOT EXISTS fa_requests (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	site VARCHAR(120), 
	location VARCHAR(200) NOT NULL, 
	what VARCHAR(300), 
	by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	resolved_at TIMESTAMP WITHOUT TIME ZONE, 
	resolved_by INTEGER, 
	note VARCHAR(300), 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(resolved_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_fa_requests_at ON fa_requests (at);
CREATE INDEX IF NOT EXISTS ix_fa_requests_company_id ON fa_requests (company_id);

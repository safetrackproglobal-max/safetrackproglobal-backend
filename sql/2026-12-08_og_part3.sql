-- Oil and gas part 3 (2026-12-05): Ready Check linked to permits, process safety events (API RP 754 / IOGP 456 tiers).
CREATE TABLE IF NOT EXISTS og_permit_checks (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	permit_id INTEGER NOT NULL, 
	ready_check_id INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(permit_id) REFERENCES work_permits (id) ON DELETE CASCADE, 
	UNIQUE (ready_check_id), 
	FOREIGN KEY(ready_check_id) REFERENCES ready_checks (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_og_permit_checks_permit_id ON og_permit_checks (permit_id);
CREATE INDEX IF NOT EXISTS ix_og_permit_checks_company_id ON og_permit_checks (company_id);
CREATE TABLE IF NOT EXISTS og_pse_materials (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	tier1_kg FLOAT, 
	tier2_kg FLOAT, 
	basis VARCHAR(300), 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_og_pse_materials_company_id ON og_pse_materials (company_id);
CREATE TABLE IF NOT EXISTS og_pse (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	occurred_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	location VARCHAR(200), 
	equipment_tag VARCHAR(80), 
	material_id INTEGER, 
	material_text VARCHAR(160), 
	released_kg FLOAT, 
	duration_min INTEGER, 
	max_hour_kg FLOAT, 
	injury VARCHAR(12) NOT NULL, 
	community BOOLEAN NOT NULL, 
	fire BOOLEAN NOT NULL, 
	fire_cost FLOAT, 
	description TEXT, 
	immediate_action TEXT, 
	tier INTEGER NOT NULL, 
	tier_reasons TEXT, 
	status VARCHAR(10) NOT NULL, 
	reported_by INTEGER, 
	closed_by INTEGER, 
	closed_at TIMESTAMP WITHOUT TIME ZONE, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(material_id) REFERENCES og_pse_materials (id) ON DELETE SET NULL, 
	FOREIGN KEY(reported_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(closed_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_og_pse_occurred_at ON og_pse (occurred_at);
CREATE INDEX IF NOT EXISTS ix_og_pse_equipment_tag ON og_pse (equipment_tag);
CREATE INDEX IF NOT EXISTS ix_og_pse_company_id ON og_pse (company_id);

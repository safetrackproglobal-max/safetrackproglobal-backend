-- Oil and gas part 4 (2026-12-06): asset integrity - plant register, thickness readings, inspections, deferrals.
CREATE TABLE IF NOT EXISTS og_assets (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	tag VARCHAR(60) NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	unit VARCHAR(120), 
	asset_type VARCHAR(30) NOT NULL, 
	sce BOOLEAN NOT NULL, 
	service VARCHAR(160), 
	material VARCHAR(120), 
	design_pressure_bar FLOAT, 
	design_temp_c FLOAT, 
	nominal_thk_mm FLOAT, 
	min_thk_mm FLOAT, 
	inspect_every_months INTEGER, 
	last_inspected DATE, 
	status VARCHAR(16) NOT NULL, 
	notes TEXT, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_og_assets_company_id ON og_assets (company_id);
CREATE TABLE IF NOT EXISTS og_asset_readings (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	asset_id INTEGER NOT NULL, 
	cml VARCHAR(40) NOT NULL, 
	measured_on DATE NOT NULL, 
	thickness_mm FLOAT NOT NULL, 
	method VARCHAR(40), 
	note VARCHAR(300), 
	recorded_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES og_assets (id) ON DELETE CASCADE, 
	FOREIGN KEY(recorded_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_og_asset_readings_company_id ON og_asset_readings (company_id);
CREATE INDEX IF NOT EXISTS ix_og_asset_readings_asset_id ON og_asset_readings (asset_id);
CREATE TABLE IF NOT EXISTS og_asset_inspections (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	asset_id INTEGER NOT NULL, 
	done_on DATE NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	result VARCHAR(10) NOT NULL, 
	findings TEXT, 
	inspector VARCHAR(120), 
	recorded_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES og_assets (id) ON DELETE CASCADE, 
	FOREIGN KEY(recorded_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_og_asset_inspections_asset_id ON og_asset_inspections (asset_id);
CREATE INDEX IF NOT EXISTS ix_og_asset_inspections_company_id ON og_asset_inspections (company_id);
CREATE TABLE IF NOT EXISTS og_asset_deferrals (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	asset_id INTEGER NOT NULL, 
	reason TEXT NOT NULL, 
	risk TEXT NOT NULL, 
	mitigation TEXT NOT NULL, 
	old_due DATE, 
	new_due DATE NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	requested_by INTEGER, 
	decided_by INTEGER, 
	decided_at TIMESTAMP WITHOUT TIME ZONE, 
	decision_note TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES og_assets (id) ON DELETE CASCADE, 
	FOREIGN KEY(requested_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(decided_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_og_asset_deferrals_company_id ON og_asset_deferrals (company_id);
CREATE INDEX IF NOT EXISTS ix_og_asset_deferrals_asset_id ON og_asset_deferrals (asset_id);

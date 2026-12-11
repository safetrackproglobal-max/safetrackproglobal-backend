-- Oil & gas part 5 (2026-12-14): safety-critical elements and tests, major accident hazards (bow-tie), HAZOP / PHA, LDAR leaks, flaring and venting.
CREATE TABLE IF NOT EXISTS og_sces (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	tag VARCHAR(80) NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	sce_group VARCHAR(12) NOT NULL, 
	location VARCHAR(200), 
	performance_standard VARCHAR(1000) NOT NULL, 
	test_interval_days INTEGER NOT NULL, 
	last_test_at TIMESTAMP WITHOUT TIME ZONE, 
	last_result VARCHAR(4), 
	retired BOOLEAN NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_og_sces_company_id ON og_sces (company_id);
CREATE TABLE IF NOT EXISTS og_sce_tests (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	sce_id INTEGER NOT NULL, 
	tested_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	result VARCHAR(4) NOT NULL, 
	measured VARCHAR(300), 
	note VARCHAR(1000), 
	capa_id INTEGER, 
	by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(sce_id) REFERENCES og_sces (id) ON DELETE CASCADE, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_og_sce_tests_sce_id ON og_sce_tests (sce_id);
CREATE INDEX IF NOT EXISTS ix_og_sce_tests_company_id ON og_sce_tests (company_id);
CREATE TABLE IF NOT EXISTS og_mahs (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	area VARCHAR(200), 
	hazard VARCHAR(300) NOT NULL, 
	top_event VARCHAR(300) NOT NULL, 
	severity INTEGER NOT NULL, 
	created_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_og_mahs_company_id ON og_mahs (company_id);
CREATE TABLE IF NOT EXISTS og_mah_items (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	mah_id INTEGER NOT NULL, 
	side VARCHAR(12) NOT NULL, 
	text VARCHAR(300) NOT NULL, 
	kind VARCHAR(10), 
	sce_ids TEXT, 
	manual_status VARCHAR(10), 
	reviewed_on DATE, 
	position INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(mah_id) REFERENCES og_mahs (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_og_mah_items_company_id ON og_mah_items (company_id);
CREATE INDEX IF NOT EXISTS ix_og_mah_items_mah_id ON og_mah_items (mah_id);
CREATE TABLE IF NOT EXISTS og_hazops (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	method VARCHAR(10) NOT NULL, 
	unit VARCHAR(200), 
	study_date DATE NOT NULL, 
	revalidate_by DATE NOT NULL, 
	leader VARCHAR(160), 
	team VARCHAR(1000), 
	status VARCHAR(10) NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_og_hazops_company_id ON og_hazops (company_id);
CREATE TABLE IF NOT EXISTS og_hazop_rows (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	hazop_id INTEGER NOT NULL, 
	node VARCHAR(200) NOT NULL, 
	deviation VARCHAR(200) NOT NULL, 
	causes VARCHAR(1000), 
	consequences VARCHAR(1000), 
	safeguards VARCHAR(1000), 
	severity INTEGER NOT NULL, 
	likelihood INTEGER NOT NULL, 
	recommendation VARCHAR(1000), 
	mah_item_id INTEGER, 
	capa_id INTEGER, 
	rec_status VARCHAR(10), 
	rec_note VARCHAR(500), 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(hazop_id) REFERENCES og_hazops (id) ON DELETE CASCADE, 
	FOREIGN KEY(mah_item_id) REFERENCES og_mah_items (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_og_hazop_rows_hazop_id ON og_hazop_rows (hazop_id);
CREATE INDEX IF NOT EXISTS ix_og_hazop_rows_company_id ON og_hazop_rows (company_id);
CREATE TABLE IF NOT EXISTS og_ldar_surveys (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	surveyed_on DATE NOT NULL, 
	area VARCHAR(200) NOT NULL, 
	method VARCHAR(6) NOT NULL, 
	components INTEGER NOT NULL, 
	surveyor VARCHAR(160), 
	created_by INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_og_ldar_surveys_company_id ON og_ldar_surveys (company_id);
CREATE TABLE IF NOT EXISTS og_leaks (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	survey_id INTEGER NOT NULL, 
	tag VARCHAR(80) NOT NULL, 
	component VARCHAR(16) NOT NULL, 
	detected_on DATE NOT NULL, 
	reading_ppm FLOAT, 
	rate_kg_h FLOAT, 
	first_attempt_on DATE, 
	repaired_on DATE, 
	verified_on DATE, 
	delay_reason VARCHAR(500), 
	delay_until DATE, 
	note VARCHAR(500), 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(survey_id) REFERENCES og_ldar_surveys (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_og_leaks_company_id ON og_leaks (company_id);
CREATE INDEX IF NOT EXISTS ix_og_leaks_survey_id ON og_leaks (survey_id);
CREATE TABLE IF NOT EXISTS og_flare_logs (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	period DATE NOT NULL, 
	site VARCHAR(160) NOT NULL, 
	kind VARCHAR(6) NOT NULL, 
	volume_sm3 FLOAT NOT NULL, 
	ch4_pct FLOAT NOT NULL, 
	efficiency_pct FLOAT, 
	quant_level INTEGER, 
	basis VARCHAR(300) NOT NULL, 
	ghg_entry_ids TEXT, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_og_flare_logs_company_id ON og_flare_logs (company_id);

-- Construction part 2 (2026-12-13): site diary, openings/edges, rescue plans, permit to dig, traffic, silica, vibration, subcontractor events.
CREATE TABLE IF NOT EXISTS cn_diaries (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	project_id INTEGER, 
	site VARCHAR(120) NOT NULL, 
	day DATE NOT NULL, 
	weather TEXT, 
	workforce TEXT, 
	visitors TEXT, 
	work_done TEXT, 
	delays TEXT, 
	deliveries TEXT, 
	plant TEXT, 
	instructions TEXT, 
	safety TEXT, 
	status VARCHAR(8) NOT NULL, 
	content_hash VARCHAR(64), 
	signed_by INTEGER, 
	signed_by_name VARCHAR(160), 
	signed_at TIMESTAMP WITHOUT TIME ZONE, 
	addenda TEXT, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_cn_diary_day UNIQUE (company_id, site, day), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE SET NULL, 
	FOREIGN KEY(signed_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_diaries_project_id ON cn_diaries (project_id);
CREATE INDEX IF NOT EXISTS ix_cn_diaries_day ON cn_diaries (day);
CREATE INDEX IF NOT EXISTS ix_cn_diaries_company_id ON cn_diaries (company_id);
CREATE TABLE IF NOT EXISTS cn_diary_photos (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	diary_id INTEGER NOT NULL, 
	path VARCHAR(300) NOT NULL, 
	mime VARCHAR(20) NOT NULL, 
	caption VARCHAR(200), 
	sha256 VARCHAR(64) NOT NULL, 
	after_sign BOOLEAN NOT NULL, 
	by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(diary_id) REFERENCES cn_diaries (id) ON DELETE CASCADE, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_diary_photos_company_id ON cn_diary_photos (company_id);
CREATE INDEX IF NOT EXISTS ix_cn_diary_photos_diary_id ON cn_diary_photos (diary_id);
CREATE TABLE IF NOT EXISTS cn_openings (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	project_id INTEGER, 
	ref VARCHAR(40) NOT NULL, 
	location VARCHAR(200) NOT NULL, 
	kind VARCHAR(14) NOT NULL, 
	size VARCHAR(60), 
	protection VARCHAR(10) NOT NULL, 
	status VARCHAR(8) NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	closed_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_openings_company_id ON cn_openings (company_id);
CREATE TABLE IF NOT EXISTS cn_opening_checks (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	opening_id INTEGER NOT NULL, 
	answers TEXT NOT NULL, 
	result VARCHAR(4) NOT NULL, 
	note VARCHAR(500), 
	by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(opening_id) REFERENCES cn_openings (id) ON DELETE CASCADE, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_opening_checks_company_id ON cn_opening_checks (company_id);
CREATE INDEX IF NOT EXISTS ix_cn_opening_checks_opening_id ON cn_opening_checks (opening_id);
CREATE TABLE IF NOT EXISTS cn_rescue_plans (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	title VARCHAR(160) NOT NULL, 
	area VARCHAR(200) NOT NULL, 
	method VARCHAR(10) NOT NULL, 
	equipment VARCHAR(500) NOT NULL, 
	rescuers VARCHAR(500) NOT NULL, 
	target_minutes INTEGER NOT NULL, 
	last_drill DATE, 
	active BOOLEAN NOT NULL, 
	created_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_rescue_plans_company_id ON cn_rescue_plans (company_id);
CREATE TABLE IF NOT EXISTS cn_dig_permits (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	excavation_id INTEGER, 
	project_id INTEGER, 
	ref VARCHAR(40) NOT NULL, 
	location VARCHAR(200) NOT NULL, 
	work VARCHAR(300) NOT NULL, 
	depth_m FLOAT, 
	drawings_checked BOOLEAN NOT NULL, 
	drawings_ref VARCHAR(200), 
	scan_done BOOLEAN NOT NULL, 
	scan_by VARCHAR(160), 
	scan_on DATE, 
	services TEXT, 
	hand_dig_m FLOAT NOT NULL, 
	overhead BOOLEAN NOT NULL, 
	ohl_kv FLOAT, 
	ohl_clear_m FLOAT, 
	ohl_barriers BOOLEAN NOT NULL, 
	status VARCHAR(9) NOT NULL, 
	valid_from TIMESTAMP WITHOUT TIME ZONE, 
	valid_to TIMESTAMP WITHOUT TIME ZONE, 
	receiver VARCHAR(160), 
	issued_by INTEGER, 
	issued_at TIMESTAMP WITHOUT TIME ZONE, 
	closed_at TIMESTAMP WITHOUT TIME ZONE, 
	notes VARCHAR(1000), 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(excavation_id) REFERENCES cn_excavations (id) ON DELETE SET NULL, 
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE SET NULL, 
	FOREIGN KEY(issued_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_dig_permits_excavation_id ON cn_dig_permits (excavation_id);
CREATE INDEX IF NOT EXISTS ix_cn_dig_permits_company_id ON cn_dig_permits (company_id);
CREATE TABLE IF NOT EXISTS cn_traffic_plans (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	site VARCHAR(120) NOT NULL, 
	speed_kmh INTEGER NOT NULL, 
	one_way BOOLEAN NOT NULL, 
	segregated BOOLEAN NOT NULL, 
	reversing VARCHAR(200) NOT NULL, 
	crossings VARCHAR(500), 
	exclusion_zones VARCHAR(1000), 
	deliveries VARCHAR(1000), 
	reviewed_on DATE NOT NULL, 
	active BOOLEAN NOT NULL, 
	created_by INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_traffic_plans_company_id ON cn_traffic_plans (company_id);
CREATE TABLE IF NOT EXISTS cn_traffic_checks (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	plan_id INTEGER NOT NULL, 
	answers TEXT NOT NULL, 
	result VARCHAR(4) NOT NULL, 
	note VARCHAR(500), 
	by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(plan_id) REFERENCES cn_traffic_plans (id) ON DELETE CASCADE, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_traffic_checks_company_id ON cn_traffic_checks (company_id);
CREATE INDEX IF NOT EXISTS ix_cn_traffic_checks_plan_id ON cn_traffic_checks (plan_id);
CREATE TABLE IF NOT EXISTS cn_silica_logs (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	day DATE NOT NULL, 
	worker VARCHAR(160) NOT NULL, 
	user_id INTEGER, 
	worker_id INTEGER, 
	assessment_ref VARCHAR(300), 
	task VARCHAR(6) NOT NULL, 
	control VARCHAR(10), 
	environment VARCHAR(8) NOT NULL, 
	hours FLOAT NOT NULL, 
	respirator_apf INTEGER NOT NULL, 
	note VARCHAR(300), 
	by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(worker_id) REFERENCES contractor_workers (id) ON DELETE SET NULL, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_silica_logs_day ON cn_silica_logs (day);
CREATE INDEX IF NOT EXISTS ix_cn_silica_logs_company_id ON cn_silica_logs (company_id);
CREATE TABLE IF NOT EXISTS cn_vib_uses (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	day DATE NOT NULL, 
	worker VARCHAR(160) NOT NULL, 
	user_id INTEGER, 
	worker_id INTEGER, 
	equipment_id INTEGER NOT NULL, 
	magnitude FLOAT NOT NULL, 
	minutes FLOAT NOT NULL, 
	by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(worker_id) REFERENCES contractor_workers (id) ON DELETE SET NULL, 
	FOREIGN KEY(equipment_id) REFERENCES equipment_items (id) ON DELETE CASCADE, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_vib_uses_company_id ON cn_vib_uses (company_id);
CREATE INDEX IF NOT EXISTS ix_cn_vib_uses_day ON cn_vib_uses (day);
CREATE TABLE IF NOT EXISTS cn_sub_events (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	firm_id INTEGER NOT NULL, 
	kind VARCHAR(14) NOT NULL, 
	day DATE NOT NULL, 
	note VARCHAR(500) NOT NULL, 
	by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(firm_id) REFERENCES contractor_firms (id) ON DELETE CASCADE, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_sub_events_company_id ON cn_sub_events (company_id);
CREATE INDEX IF NOT EXISTS ix_cn_sub_events_firm_id ON cn_sub_events (firm_id);
ALTER TABLE equipment_items ADD COLUMN IF NOT EXISTS vibration_ms2 FLOAT;
ALTER TABLE equipment_items ADD COLUMN IF NOT EXISTS vibration_source VARCHAR(200);

-- Construction part 3 (2026-12-18): heat stress, temporary electrical, site plans and pins, trade activities and clash notes, demolition jobs and asbestos items.
CREATE TABLE IF NOT EXISTS cn_heat_readings (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	site VARCHAR(160) NOT NULL, 
	wbgt FLOAT NOT NULL, 
	temp_c FLOAT, 
	rh FLOAT, 
	note VARCHAR(300), 
	by INTEGER, 
	taken_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_heat_readings_taken_at ON cn_heat_readings (taken_at);
CREATE INDEX IF NOT EXISTS ix_cn_heat_readings_company_id ON cn_heat_readings (company_id);
CREATE TABLE IF NOT EXISTS cn_heat_workers (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	user_id INTEGER, 
	worker_id INTEGER, 
	kind VARCHAR(10) NOT NULL, 
	start_date DATE NOT NULL, 
	site VARCHAR(160), 
	active BOOLEAN NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(worker_id) REFERENCES contractor_workers (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_heat_workers_company_id ON cn_heat_workers (company_id);
CREATE TABLE IF NOT EXISTS cn_heat_checks (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	site VARCHAR(160) NOT NULL, 
	answers TEXT NOT NULL, 
	result VARCHAR(4) NOT NULL, 
	note VARCHAR(500), 
	by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_heat_checks_company_id ON cn_heat_checks (company_id);
CREATE INDEX IF NOT EXISTS ix_cn_heat_checks_at ON cn_heat_checks (at);
CREATE TABLE IF NOT EXISTS cn_elec_items (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	ref VARCHAR(40) NOT NULL, 
	kind VARCHAR(12) NOT NULL, 
	description VARCHAR(200) NOT NULL, 
	location VARCHAR(200), 
	voltage VARCHAR(10), 
	protected_cord BOOLEAN NOT NULL, 
	equipment_id INTEGER, 
	status VARCHAR(8) NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(equipment_id) REFERENCES equipment_items (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_elec_items_company_id ON cn_elec_items (company_id);
CREATE TABLE IF NOT EXISTS cn_elec_tests (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	item_id INTEGER NOT NULL, 
	test_type VARCHAR(12) NOT NULL, 
	result VARCHAR(4) NOT NULL, 
	trip_ms FLOAT, 
	tester VARCHAR(160), 
	colour VARCHAR(20), 
	note VARCHAR(500), 
	by INTEGER, 
	tested_on DATE NOT NULL, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(item_id) REFERENCES cn_elec_items (id) ON DELETE CASCADE, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_elec_tests_company_id ON cn_elec_tests (company_id);
CREATE INDEX IF NOT EXISTS ix_cn_elec_tests_item_id ON cn_elec_tests (item_id);
CREATE TABLE IF NOT EXISTS cn_site_plans (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	project_id INTEGER, 
	name VARCHAR(160) NOT NULL, 
	path VARCHAR(300) NOT NULL, 
	mime VARCHAR(20) NOT NULL, 
	width INTEGER, 
	height INTEGER, 
	active BOOLEAN NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_site_plans_company_id ON cn_site_plans (company_id);
CREATE TABLE IF NOT EXISTS cn_plan_pins (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	plan_id INTEGER NOT NULL, 
	kind VARCHAR(12) NOT NULL, 
	ref_id INTEGER, 
	label VARCHAR(120), 
	x FLOAT NOT NULL, 
	y FLOAT NOT NULL, 
	radius FLOAT, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(plan_id) REFERENCES cn_site_plans (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_plan_pins_company_id ON cn_plan_pins (company_id);
CREATE INDEX IF NOT EXISTS ix_cn_plan_pins_plan_id ON cn_plan_pins (plan_id);
CREATE TABLE IF NOT EXISTS cn_activities (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	project_id INTEGER, 
	title VARCHAR(200) NOT NULL, 
	firm VARCHAR(160), 
	area VARCHAR(80) NOT NULL, 
	level INTEGER NOT NULL, 
	start_date DATE NOT NULL, 
	end_date DATE NOT NULL, 
	flags TEXT NOT NULL, 
	people INTEGER NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_activities_company_id ON cn_activities (company_id);
CREATE INDEX IF NOT EXISTS ix_cn_activities_end_date ON cn_activities (end_date);
CREATE INDEX IF NOT EXISTS ix_cn_activities_start_date ON cn_activities (start_date);
CREATE TABLE IF NOT EXISTS cn_clash_notes (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	a_id INTEGER NOT NULL, 
	b_id INTEGER NOT NULL, 
	how VARCHAR(500) NOT NULL, 
	by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(a_id) REFERENCES cn_activities (id) ON DELETE CASCADE, 
	FOREIGN KEY(b_id) REFERENCES cn_activities (id) ON DELETE CASCADE, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_clash_notes_company_id ON cn_clash_notes (company_id);
CREATE TABLE IF NOT EXISTS cn_demo_jobs (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	project_id INTEGER, 
	ref VARCHAR(40) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	location VARCHAR(200) NOT NULL, 
	structure VARCHAR(300), 
	method VARCHAR(12) NOT NULL, 
	method_statement VARCHAR(200), 
	engineering_survey VARCHAR(300), 
	asbestos_survey VARCHAR(14) NOT NULL, 
	asbestos_survey_ref VARCHAR(200), 
	asbestos_not_required_reason VARCHAR(500), 
	services TEXT NOT NULL, 
	exclusion_m FLOAT, 
	exclusion_how VARCHAR(300), 
	specialist VARCHAR(200), 
	status VARCHAR(10) NOT NULL, 
	started_at TIMESTAMP WITHOUT TIME ZONE, 
	completed_at TIMESTAMP WITHOUT TIME ZONE, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_demo_jobs_company_id ON cn_demo_jobs (company_id);
CREATE TABLE IF NOT EXISTS cn_asbestos_items (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	job_id INTEGER NOT NULL, 
	location VARCHAR(200) NOT NULL, 
	material VARCHAR(200) NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	sample_ref VARCHAR(120), 
	contractor VARCHAR(160), 
	clearance_ref VARCHAR(160), 
	note VARCHAR(500), 
	updated_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(job_id) REFERENCES cn_demo_jobs (id) ON DELETE CASCADE, 
	FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_asbestos_items_job_id ON cn_asbestos_items (job_id);
CREATE INDEX IF NOT EXISTS ix_cn_asbestos_items_company_id ON cn_asbestos_items (company_id);

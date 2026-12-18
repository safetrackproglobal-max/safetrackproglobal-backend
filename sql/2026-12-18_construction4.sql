-- Construction part 4 (2026-12-18): inductions, SWMS, pre-task plans, legal packs, design risks, wellbeing, peer supporters, psychosocial assessments, camps, welfare checks, fire watches.
CREATE TABLE IF NOT EXISTS cn_inductions (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	project_id INTEGER, 
	point_id INTEGER, 
	title VARCHAR(200) NOT NULL, 
	intro TEXT, 
	sections TEXT NOT NULL, 
	video_url VARCHAR(300), 
	rules TEXT NOT NULL, 
	quiz TEXT NOT NULL, 
	pass_mark INTEGER NOT NULL, 
	valid_days INTEGER NOT NULL, 
	require_card BOOLEAN NOT NULL, 
	required_at_gate BOOLEAN NOT NULL, 
	version INTEGER NOT NULL, 
	token VARCHAR(32) NOT NULL, 
	active BOOLEAN NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE SET NULL, 
	FOREIGN KEY(point_id) REFERENCES site_points (id) ON DELETE SET NULL, 
	UNIQUE (token), 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_inductions_company_id ON cn_inductions (company_id);
CREATE TABLE IF NOT EXISTS cn_induction_records (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	induction_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	firm VARCHAR(200), 
	phone VARCHAR(40), 
	language VARCHAR(10), 
	score INTEGER NOT NULL, 
	passed BOOLEAN NOT NULL, 
	card_type VARCHAR(20), 
	card_no VARCHAR(60), 
	card_expiry DATE, 
	worker_id INTEGER, 
	signed_name VARCHAR(160), 
	completed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	valid_until DATE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(induction_id) REFERENCES cn_inductions (id) ON DELETE CASCADE, 
	FOREIGN KEY(worker_id) REFERENCES contractor_workers (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_induction_records_company_id ON cn_induction_records (company_id);
CREATE INDEX IF NOT EXISTS ix_cn_induction_records_completed_at ON cn_induction_records (completed_at);
CREATE INDEX IF NOT EXISTS ix_cn_induction_records_induction_id ON cn_induction_records (induction_id);
CREATE TABLE IF NOT EXISTS cn_swms (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	project_id INTEGER, 
	ref VARCHAR(40) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	firm VARCHAR(200), 
	area VARCHAR(200), 
	hrcw TEXT NOT NULL, 
	steps TEXT NOT NULL, 
	ppe VARCHAR(500), 
	plant VARCHAR(500), 
	permits VARCHAR(300), 
	version INTEGER NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	review_due DATE, 
	token VARCHAR(32) NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE SET NULL, 
	FOREIGN KEY(approved_by) REFERENCES users (id) ON DELETE SET NULL, 
	UNIQUE (token), 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_swms_company_id ON cn_swms (company_id);
CREATE TABLE IF NOT EXISTS cn_swms_signs (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	swms_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	firm VARCHAR(200), 
	language VARCHAR(10), 
	user_id INTEGER, 
	signed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(swms_id) REFERENCES cn_swms (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_swms_signs_company_id ON cn_swms_signs (company_id);
CREATE INDEX IF NOT EXISTS ix_cn_swms_signs_swms_id ON cn_swms_signs (swms_id);
CREATE TABLE IF NOT EXISTS cn_pretasks (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	swms_id INTEGER, 
	day DATE NOT NULL, 
	task VARCHAR(200) NOT NULL, 
	area VARCHAR(200), 
	lead VARCHAR(160) NOT NULL, 
	hazards TEXT NOT NULL, 
	controls TEXT NOT NULL, 
	changes TEXT, 
	attendees TEXT NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(swms_id) REFERENCES cn_swms (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_pretasks_day ON cn_pretasks (day);
CREATE INDEX IF NOT EXISTS ix_cn_pretasks_company_id ON cn_pretasks (company_id);
CREATE TABLE IF NOT EXISTS cn_legal_packs (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	project_id INTEGER, 
	name VARCHAR(200) NOT NULL, 
	country VARCHAR(20) NOT NULL, 
	facts TEXT NOT NULL, 
	items TEXT NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_legal_packs_company_id ON cn_legal_packs (company_id);
CREATE TABLE IF NOT EXISTS cn_design_risks (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	project_id INTEGER, 
	ref VARCHAR(40) NOT NULL, 
	element VARCHAR(200) NOT NULL, 
	discipline VARCHAR(60), 
	phase VARCHAR(14) NOT NULL, 
	hazard VARCHAR(600) NOT NULL, 
	design_action VARCHAR(1000), 
	eliminated BOOLEAN NOT NULL, 
	residual VARCHAR(1000), 
	info_for_contractor VARCHAR(1000), 
	owner VARCHAR(160), 
	status VARCHAR(10) NOT NULL, 
	in_hs_file BOOLEAN NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_design_risks_company_id ON cn_design_risks (company_id);
CREATE TABLE IF NOT EXISTS cn_wellbeing (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	site VARCHAR(160), 
	mood INTEGER NOT NULL, 
	concerns TEXT NOT NULL, 
	wants_contact BOOLEAN NOT NULL, 
	contact VARCHAR(200), 
	day_key VARCHAR(64) NOT NULL, 
	created_on DATE NOT NULL, 
	handled BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_cn_wellbeing_day_key ON cn_wellbeing (day_key);
CREATE INDEX IF NOT EXISTS ix_cn_wellbeing_company_id ON cn_wellbeing (company_id);
CREATE INDEX IF NOT EXISTS ix_cn_wellbeing_created_on ON cn_wellbeing (created_on);
CREATE TABLE IF NOT EXISTS cn_peer_supporters (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	site VARCHAR(160), 
	phone VARCHAR(40), 
	languages VARCHAR(200), 
	trained_on DATE, 
	active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_cn_peer_supporters_company_id ON cn_peer_supporters (company_id);
CREATE TABLE IF NOT EXISTS cn_psycho_assessments (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	area VARCHAR(200) NOT NULL, 
	ratings TEXT NOT NULL, 
	review_due DATE, 
	by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_psycho_assessments_company_id ON cn_psycho_assessments (company_id);
CREATE TABLE IF NOT EXISTS cn_camps (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	location VARCHAR(200), 
	operator VARCHAR(160), 
	capacity INTEGER, 
	active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_cn_camps_company_id ON cn_camps (company_id);
CREATE TABLE IF NOT EXISTS cn_camp_inspections (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	camp_id INTEGER NOT NULL, 
	answers TEXT NOT NULL, 
	rooms TEXT NOT NULL, 
	issues TEXT NOT NULL, 
	result VARCHAR(4) NOT NULL, 
	note VARCHAR(1000), 
	by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(camp_id) REFERENCES cn_camps (id) ON DELETE CASCADE, 
	FOREIGN KEY(by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_camp_inspections_camp_id ON cn_camp_inspections (camp_id);
CREATE INDEX IF NOT EXISTS ix_cn_camp_inspections_company_id ON cn_camp_inspections (company_id);
CREATE TABLE IF NOT EXISTS cn_site_welfare_checks (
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
CREATE INDEX IF NOT EXISTS ix_cn_site_welfare_checks_company_id ON cn_site_welfare_checks (company_id);
CREATE TABLE IF NOT EXISTS cn_fire_watches (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	permit_id INTEGER, 
	location VARCHAR(200) NOT NULL, 
	hot_work_end_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	minutes INTEGER NOT NULL, 
	watcher VARCHAR(160) NOT NULL, 
	status VARCHAR(8) NOT NULL, 
	end_answers TEXT, 
	note VARCHAR(500), 
	closed_by INTEGER, 
	closed_at TIMESTAMP WITHOUT TIME ZONE, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(permit_id) REFERENCES work_permits (id) ON DELETE SET NULL, 
	FOREIGN KEY(closed_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_fire_watches_company_id ON cn_fire_watches (company_id);

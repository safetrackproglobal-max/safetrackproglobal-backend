-- EHS gaps: GHG, legal register, culture surveys, supplier evaluation, emergency plans, form builder, ergonomics (2026-11-30)
CREATE TABLE IF NOT EXISTS ghg_entries (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	site VARCHAR(160), 
	period DATE NOT NULL, 
	scope INTEGER NOT NULL, 
	source_key VARCHAR(40) NOT NULL, 
	description VARCHAR(200) NOT NULL, 
	quantity FLOAT NOT NULL, 
	unit VARCHAR(20) NOT NULL, 
	factor FLOAT NOT NULL, 
	factor_source VARCHAR(200) NOT NULL, 
	co2e_kg FLOAT NOT NULL, 
	notes VARCHAR(500), 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_ghg_entries_period ON ghg_entries (period);
CREATE INDEX IF NOT EXISTS ix_ghg_entries_company_id ON ghg_entries (company_id);
CREATE TABLE IF NOT EXISTS ghg_targets (
	company_id INTEGER NOT NULL, 
	base_year INTEGER NOT NULL, 
	target_year INTEGER NOT NULL, 
	target_pct FLOAT NOT NULL, 
	scopes VARCHAR(10) NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (company_id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS legal_obligations (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	reference VARCHAR(120), 
	jurisdiction VARCHAR(80), 
	category VARCHAR(30) NOT NULL, 
	requirement TEXT NOT NULL, 
	applies_to VARCHAR(200), 
	owner_id INTEGER, 
	review_months INTEGER NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	evidence TEXT, 
	last_evaluated DATE, 
	next_due DATE, 
	capa_id INTEGER, 
	history TEXT NOT NULL, 
	library_key VARCHAR(40), 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_legal_obligations_next_due ON legal_obligations (next_due);
CREATE INDEX IF NOT EXISTS ix_legal_obligations_company_id ON legal_obligations (company_id);
CREATE TABLE IF NOT EXISTS culture_surveys (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	intro TEXT, 
	questions TEXT NOT NULL, 
	groups TEXT NOT NULL, 
	token VARCHAR(32) NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	min_group INTEGER NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_culture_surveys_company_id ON culture_surveys (company_id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_culture_surveys_token ON culture_surveys (token);
CREATE TABLE IF NOT EXISTS culture_responses (
	id SERIAL NOT NULL, 
	survey_id INTEGER NOT NULL, 
	company_id INTEGER NOT NULL, 
	group_name VARCHAR(120), 
	answers TEXT NOT NULL, 
	comment TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(survey_id) REFERENCES culture_surveys (id) ON DELETE CASCADE, 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_culture_responses_company_id ON culture_responses (company_id);
CREATE INDEX IF NOT EXISTS ix_culture_responses_survey_id ON culture_responses (survey_id);
CREATE TABLE IF NOT EXISTS supplier_evals (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	firm_id INTEGER, 
	supplier_name VARCHAR(200) NOT NULL, 
	supplies VARCHAR(200), 
	answers TEXT NOT NULL, 
	stats TEXT NOT NULL, 
	score INTEGER NOT NULL, 
	band VARCHAR(12) NOT NULL, 
	reasons TEXT, 
	conditions TEXT, 
	valid_until DATE NOT NULL, 
	evaluated_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(firm_id) REFERENCES contractor_firms (id) ON DELETE CASCADE, 
	FOREIGN KEY(evaluated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_supplier_evals_firm_id ON supplier_evals (firm_id);
CREATE INDEX IF NOT EXISTS ix_supplier_evals_company_id ON supplier_evals (company_id);
CREATE TABLE IF NOT EXISTS er_plans (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	site VARCHAR(160) NOT NULL, 
	address VARCHAR(300), 
	workers_on_site INTEGER NOT NULL, 
	first_aider_ratio INTEGER NOT NULL, 
	warden_ratio INTEGER NOT NULL, 
	scenarios TEXT NOT NULL, 
	contacts TEXT NOT NULL, 
	assembly_points TEXT NOT NULL, 
	responders TEXT NOT NULL, 
	review_months INTEGER NOT NULL, 
	last_reviewed DATE, 
	drill_months INTEGER NOT NULL, 
	target_evac_min FLOAT NOT NULL, 
	public_token VARCHAR(32) NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_er_plans_company_id ON er_plans (company_id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_er_plans_public_token ON er_plans (public_token);
CREATE TABLE IF NOT EXISTS er_drills (
	id SERIAL NOT NULL, 
	plan_id INTEGER NOT NULL, 
	company_id INTEGER NOT NULL, 
	held_on DATE NOT NULL, 
	scenario VARCHAR(60) NOT NULL, 
	evac_minutes FLOAT, 
	people_present INTEGER, 
	people_accounted INTEGER, 
	issues TEXT, 
	capa_id INTEGER, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(plan_id) REFERENCES er_plans (id) ON DELETE CASCADE, 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_er_drills_company_id ON er_drills (company_id);
CREATE INDEX IF NOT EXISTS ix_er_drills_plan_id ON er_drills (plan_id);
CREATE TABLE IF NOT EXISTS custom_forms (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	description TEXT, 
	fields TEXT NOT NULL, 
	owner_id INTEGER, 
	status VARCHAR(10) NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_custom_forms_company_id ON custom_forms (company_id);
CREATE TABLE IF NOT EXISTS form_submissions (
	id SERIAL NOT NULL, 
	form_id INTEGER NOT NULL, 
	company_id INTEGER NOT NULL, 
	answers TEXT NOT NULL, 
	hits TEXT NOT NULL, 
	capa_id INTEGER, 
	submitted_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(form_id) REFERENCES custom_forms (id) ON DELETE CASCADE, 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(submitted_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_form_submissions_company_id ON form_submissions (company_id);
CREATE INDEX IF NOT EXISTS ix_form_submissions_form_id ON form_submissions (form_id);
CREATE INDEX IF NOT EXISTS ix_form_submissions_created_at ON form_submissions (created_at);
CREATE TABLE IF NOT EXISTS ergo_assessments (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	method VARCHAR(6) NOT NULL, 
	task VARCHAR(200) NOT NULL, 
	location VARCHAR(160), 
	inputs TEXT NOT NULL, 
	score INTEGER NOT NULL, 
	level VARCHAR(12) NOT NULL, 
	previous_id INTEGER, 
	notes TEXT, 
	capa_id INTEGER, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_ergo_assessments_company_id ON ergo_assessments (company_id);

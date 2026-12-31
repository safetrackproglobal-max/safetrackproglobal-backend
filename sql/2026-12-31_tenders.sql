-- 2026-12-31 Tender helper: questionnaires, questions with answers, company facts
CREATE TABLE IF NOT EXISTS tenders (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	client VARCHAR(200), 
	due_date DATE, 
	language VARCHAR(20) NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	filename VARCHAR(200), 
	text TEXT, 
	job VARCHAR(32), 
	job_status VARCHAR(12), 
	job_step VARCHAR(200), 
	job_error VARCHAR(500), 
	job_beat TIMESTAMP WITHOUT TIME ZONE, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_tenders_company_id ON tenders (company_id);
CREATE TABLE IF NOT EXISTS tender_questions (
	id SERIAL NOT NULL, 
	tender_id INTEGER NOT NULL, 
	position INTEGER NOT NULL, 
	ref VARCHAR(30), 
	section VARCHAR(200), 
	question TEXT NOT NULL, 
	kind VARCHAR(12) NOT NULL, 
	answer TEXT, 
	state VARCHAR(8) NOT NULL, 
	missing VARCHAR(600), 
	warning VARCHAR(600), 
	sources TEXT, 
	attach TEXT, 
	confirmed_by INTEGER, 
	confirmed_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(tender_id) REFERENCES tenders (id) ON DELETE CASCADE, 
	FOREIGN KEY(confirmed_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_tender_questions_tender_id ON tender_questions (tender_id);
CREATE TABLE IF NOT EXISTS tender_facts (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	text TEXT NOT NULL, 
	valid_until DATE, 
	updated_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_tender_facts_company_id ON tender_facts (company_id);

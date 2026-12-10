-- Competence matrix (2026-12-10): competence records, company competence types, job role requirements.
CREATE TABLE IF NOT EXISTS cm_records (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	user_id INTEGER, 
	worker_id INTEGER, 
	type_key VARCHAR(40) NOT NULL, 
	number VARCHAR(100), 
	provider VARCHAR(160), 
	issued_on DATE, 
	expires_on DATE, 
	file_name VARCHAR(60), 
	file_mime VARCHAR(40), 
	notes VARCHAR(300), 
	verified_by INTEGER, 
	verified_at TIMESTAMP WITHOUT TIME ZONE, 
	notified_stage INTEGER NOT NULL, 
	archived BOOLEAN NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(worker_id) REFERENCES contractor_workers (id) ON DELETE CASCADE, 
	FOREIGN KEY(verified_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cm_records_company_id ON cm_records (company_id);
CREATE INDEX IF NOT EXISTS ix_cm_records_worker_id ON cm_records (worker_id);
CREATE INDEX IF NOT EXISTS ix_cm_records_user_id ON cm_records (user_id);
CREATE TABLE IF NOT EXISTS cm_types (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	grp VARCHAR(60), 
	archived BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_cm_types_company_id ON cm_types (company_id);
CREATE TABLE IF NOT EXISTS cm_roles (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	role VARCHAR(120) NOT NULL, 
	types TEXT NOT NULL, 
	updated_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cm_roles_company_id ON cm_roles (company_id);

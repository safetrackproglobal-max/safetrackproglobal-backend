-- Construction document control (2026-12-27): drawing register + revisions, transmittals + recipients, RFIs + files.
CREATE TABLE IF NOT EXISTS cn_dc_docs (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	project_id INTEGER, 
	number VARCHAR(80) NOT NULL, 
	title VARCHAR(240) NOT NULL, 
	discipline VARCHAR(24) NOT NULL, 
	doc_type VARCHAR(24) NOT NULL, 
	originator VARCHAR(160), 
	area VARCHAR(160), 
	current_rev_id INTEGER, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_cn_dc_doc_number UNIQUE (company_id, number), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_dc_docs_company_id ON cn_dc_docs (company_id);
CREATE INDEX IF NOT EXISTS ix_cn_dc_docs_project_id ON cn_dc_docs (project_id);
CREATE TABLE IF NOT EXISTS cn_dc_revs (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	doc_id INTEGER NOT NULL, 
	rev VARCHAR(12) NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	suitability VARCHAR(8), 
	description VARCHAR(500), 
	path VARCHAR(300), 
	filename VARCHAR(200), 
	size INTEGER, 
	sha256 VARCHAR(64), 
	uploaded_by INTEGER, 
	uploaded_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	superseded_at TIMESTAMP WITHOUT TIME ZONE, 
	superseded_by INTEGER, 
	review_code VARCHAR(2), 
	review_comment TEXT, 
	reviewed_by INTEGER, 
	reviewed_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_cn_dc_rev UNIQUE (doc_id, rev), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(doc_id) REFERENCES cn_dc_docs (id) ON DELETE CASCADE, 
	FOREIGN KEY(uploaded_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(reviewed_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_dc_revs_doc_id ON cn_dc_revs (doc_id);
CREATE INDEX IF NOT EXISTS ix_cn_dc_revs_company_id ON cn_dc_revs (company_id);
CREATE TABLE IF NOT EXISTS cn_dc_transmittals (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	project_id INTEGER, 
	number VARCHAR(24) NOT NULL, 
	subject VARCHAR(240) NOT NULL, 
	purpose VARCHAR(16) NOT NULL, 
	message TEXT, 
	respond_by DATE, 
	sent_by INTEGER, 
	sent_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE SET NULL, 
	FOREIGN KEY(sent_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_dc_transmittals_company_id ON cn_dc_transmittals (company_id);
CREATE INDEX IF NOT EXISTS ix_cn_dc_transmittals_project_id ON cn_dc_transmittals (project_id);
CREATE TABLE IF NOT EXISTS cn_dc_tr_items (
	id SERIAL NOT NULL, 
	transmittal_id INTEGER NOT NULL, 
	doc_id INTEGER NOT NULL, 
	rev_id INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(transmittal_id) REFERENCES cn_dc_transmittals (id) ON DELETE CASCADE, 
	FOREIGN KEY(doc_id) REFERENCES cn_dc_docs (id) ON DELETE CASCADE, 
	FOREIGN KEY(rev_id) REFERENCES cn_dc_revs (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_cn_dc_tr_items_doc_id ON cn_dc_tr_items (doc_id);
CREATE INDEX IF NOT EXISTS ix_cn_dc_tr_items_rev_id ON cn_dc_tr_items (rev_id);
CREATE INDEX IF NOT EXISTS ix_cn_dc_tr_items_transmittal_id ON cn_dc_tr_items (transmittal_id);
CREATE TABLE IF NOT EXISTS cn_dc_tr_recipients (
	id SERIAL NOT NULL, 
	transmittal_id INTEGER NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	email VARCHAR(200), 
	firm VARCHAR(160), 
	token VARCHAR(40) NOT NULL, 
	opened_at TIMESTAMP WITHOUT TIME ZONE, 
	ack_at TIMESTAMP WITHOUT TIME ZONE, 
	ack_name VARCHAR(160), 
	ack_note VARCHAR(500), 
	emailed BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(transmittal_id) REFERENCES cn_dc_transmittals (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_cn_dc_tr_recipients_transmittal_id ON cn_dc_tr_recipients (transmittal_id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_cn_dc_tr_recipients_token ON cn_dc_tr_recipients (token);
CREATE TABLE IF NOT EXISTS cn_dc_rfis (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	project_id INTEGER, 
	number VARCHAR(24) NOT NULL, 
	subject VARCHAR(240) NOT NULL, 
	question TEXT NOT NULL, 
	proposal TEXT, 
	discipline VARCHAR(24) NOT NULL, 
	location VARCHAR(160), 
	doc_ids TEXT, 
	priority VARCHAR(8) NOT NULL, 
	required_by DATE, 
	to_name VARCHAR(160), 
	to_email VARCHAR(200), 
	to_firm VARCHAR(160), 
	token VARCHAR(40) NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	answer TEXT, 
	answered_by_name VARCHAR(160), 
	answered_at TIMESTAMP WITHOUT TIME ZONE, 
	answered_via VARCHAR(8), 
	cost_impact VARCHAR(10), 
	time_impact VARCHAR(10), 
	needs_revision BOOLEAN NOT NULL, 
	close_note VARCHAR(500), 
	closed_by INTEGER, 
	closed_at TIMESTAMP WITHOUT TIME ZONE, 
	raised_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	emailed BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE SET NULL, 
	FOREIGN KEY(closed_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(raised_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_cn_dc_rfis_company_id ON cn_dc_rfis (company_id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_cn_dc_rfis_token ON cn_dc_rfis (token);
CREATE INDEX IF NOT EXISTS ix_cn_dc_rfis_status ON cn_dc_rfis (status);
CREATE INDEX IF NOT EXISTS ix_cn_dc_rfis_project_id ON cn_dc_rfis (project_id);
CREATE TABLE IF NOT EXISTS cn_dc_files (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	rfi_id INTEGER NOT NULL, 
	side VARCHAR(8) NOT NULL, 
	path VARCHAR(300) NOT NULL, 
	filename VARCHAR(200) NOT NULL, 
	size INTEGER, 
	sha256 VARCHAR(64), 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(rfi_id) REFERENCES cn_dc_rfis (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_cn_dc_files_rfi_id ON cn_dc_files (rfi_id);
CREATE INDEX IF NOT EXISTS ix_cn_dc_files_company_id ON cn_dc_files (company_id);

-- 2026-12-28 ESG part 7: explanations, narratives, reconciliation, metric owners, sign-offs, extra columns
CREATE TABLE IF NOT EXISTS esg_explanations (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	year INTEGER NOT NULL, 
	label VARCHAR(200) NOT NULL, 
	text VARCHAR(2000) NOT NULL, 
	updated_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_esg_explanation UNIQUE (company_id, year, label), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_explanations_company_id ON esg_explanations (company_id);
CREATE TABLE IF NOT EXISTS esg_narratives (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	year INTEGER NOT NULL, 
	sections TEXT NOT NULL, 
	origin VARCHAR(10) NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	approved_by INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	updated_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_esg_narrative UNIQUE (company_id, year), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(approved_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_narratives_company_id ON esg_narratives (company_id);
CREATE TABLE IF NOT EXISTS esg_recon_controls (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	year INTEGER NOT NULL, 
	key VARCHAR(60) NOT NULL, 
	value FLOAT NOT NULL, 
	source VARCHAR(300) NOT NULL, 
	explanation VARCHAR(1000), 
	updated_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_esg_recon UNIQUE (company_id, year, key), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_recon_controls_company_id ON esg_recon_controls (company_id);
CREATE TABLE IF NOT EXISTS esg_metric_owners (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	metric_key VARCHAR(40) NOT NULL, 
	owner_id INTEGER NOT NULL, 
	notified_period VARCHAR(7), 
	PRIMARY KEY (id), 
	CONSTRAINT uq_esg_metric_owner UNIQUE (company_id, metric_key), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_esg_metric_owners_company_id ON esg_metric_owners (company_id);
CREATE TABLE IF NOT EXISTS esg_signoffs (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	year INTEGER NOT NULL, 
	section VARCHAR(4) NOT NULL, 
	note VARCHAR(500), 
	signed_by INTEGER, 
	signed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_esg_signoff UNIQUE (company_id, year, section), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(signed_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_signoffs_company_id ON esg_signoffs (company_id);
ALTER TABLE esg_data_entries ADD COLUMN IF NOT EXISTS evidence_file VARCHAR(80);
ALTER TABLE esg_data_entries ADD COLUMN IF NOT EXISTS evidence_mime VARCHAR(40);
ALTER TABLE esg_material_topics ADD COLUMN IF NOT EXISTS stakeholder_score INTEGER;
ALTER TABLE esg_material_topics ADD COLUMN IF NOT EXISTS assessed_on DATE;
ALTER TABLE esg_material_topics ADD COLUMN IF NOT EXISTS assessor VARCHAR(160);
ALTER TABLE esg_material_topics ADD COLUMN IF NOT EXISTS threshold_used FLOAT;
ALTER TABLE esg_disclosure_status ADD COLUMN IF NOT EXISTS due_date DATE;
ALTER TABLE esg_disclosure_status ADD COLUMN IF NOT EXISTS draft_text TEXT;
ALTER TABLE esg_scenarios ADD COLUMN IF NOT EXISTS pub_year INTEGER;

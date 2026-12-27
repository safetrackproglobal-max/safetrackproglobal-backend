-- 2026-12-27 ESG value chain: Scope 3 categories, screening, supplier data requests
ALTER TABLE ghg_entries ADD COLUMN IF NOT EXISTS s3_category INTEGER;
ALTER TABLE ghg_entries ADD COLUMN IF NOT EXISTS s3_method VARCHAR(20);
ALTER TABLE ghg_entries ADD COLUMN IF NOT EXISTS data_quality INTEGER;
CREATE TABLE IF NOT EXISTS esg_s3_screen (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	year INTEGER NOT NULL, 
	category INTEGER NOT NULL, 
	relevant VARCHAR(8) NOT NULL, 
	reason VARCHAR(1000), 
	method VARCHAR(20), 
	data_quality INTEGER, 
	updated_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_esg_s3_screen UNIQUE (company_id, year, category), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_s3_screen_company_id ON esg_s3_screen (company_id);
CREATE TABLE IF NOT EXISTS esg_supplier_requests (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	supplier_name VARCHAR(200) NOT NULL, 
	contact_email VARCHAR(200) NOT NULL, 
	year INTEGER NOT NULL, 
	message VARCHAR(1000), 
	token VARCHAR(64) NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	sent_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	opened_at TIMESTAMP WITHOUT TIME ZONE, 
	answered_at TIMESTAMP WITHOUT TIME ZONE, 
	answer TEXT, 
	decided_by INTEGER, 
	decided_at TIMESTAMP WITHOUT TIME ZONE, 
	decision_note VARCHAR(500), 
	ghg_entry_id INTEGER, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(decided_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_esg_supplier_requests_token ON esg_supplier_requests (token);
CREATE INDEX IF NOT EXISTS ix_esg_supplier_requests_company_id ON esg_supplier_requests (company_id);

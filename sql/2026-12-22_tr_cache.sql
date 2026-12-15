-- Translation cache (2026-12-22): machine translations (company_id NULL) and company-approved wording for public SDS pages.
CREATE TABLE IF NOT EXISTS tr_cache (
	id SERIAL NOT NULL, 
	company_id INTEGER, 
	lang VARCHAR(8) NOT NULL, 
	sha VARCHAR(64) NOT NULL, 
	src TEXT NOT NULL, 
	out TEXT NOT NULL, 
	verified BOOLEAN NOT NULL, 
	verified_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(verified_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_tr_cache_company_id ON tr_cache (company_id);
CREATE INDEX IF NOT EXISTS ix_tr_cache_sha ON tr_cache (sha);

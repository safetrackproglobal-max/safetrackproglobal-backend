-- 2026-12-28 ESG pro: ESRS disclosure status, Scope 2 instruments, year base, auditor links + findings, public pages, scenarios
CREATE TABLE IF NOT EXISTS esg_disclosure_status (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	year INTEGER NOT NULL, 
	dr VARCHAR(8) NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	note VARCHAR(1000), 
	owner_id INTEGER, 
	updated_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_esg_dr UNIQUE (company_id, year, dr), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_disclosure_status_company_id ON esg_disclosure_status (company_id);
CREATE TABLE IF NOT EXISTS esg_scope2_instruments (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	year INTEGER NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	site VARCHAR(160), 
	supplier VARCHAR(200), 
	mwh FLOAT NOT NULL, 
	factor_kg_kwh FLOAT NOT NULL, 
	vintage_year INTEGER, 
	reference VARCHAR(200), 
	evidence VARCHAR(300), 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_scope2_instruments_company_id ON esg_scope2_instruments (company_id);
CREATE TABLE IF NOT EXISTS esg_year_base (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	year INTEGER NOT NULL, 
	revenue FLOAT, 
	ebitda FLOAT, 
	currency VARCHAR(3), 
	production FLOAT, 
	production_unit VARCHAR(30), 
	residual_mix_kg_kwh FLOAT, 
	residual_mix_source VARCHAR(200), 
	updated_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_esg_year_base UNIQUE (company_id, year), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_year_base_company_id ON esg_year_base (company_id);
CREATE TABLE IF NOT EXISTS esg_auditor_links (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	report_id INTEGER NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	email VARCHAR(200) NOT NULL, 
	firm VARCHAR(200), 
	token VARCHAR(64) NOT NULL, 
	show_records BOOLEAN NOT NULL, 
	expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	revoked_at TIMESTAMP WITHOUT TIME ZONE, 
	last_opened_at TIMESTAMP WITHOUT TIME ZONE, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(report_id) REFERENCES esg_reports (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_auditor_links_company_id ON esg_auditor_links (company_id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_esg_auditor_links_token ON esg_auditor_links (token);
CREATE TABLE IF NOT EXISTS esg_audit_findings (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	link_id INTEGER NOT NULL, 
	metric VARCHAR(200), 
	kind VARCHAR(12) NOT NULL, 
	text TEXT NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	answer TEXT, 
	answered_by INTEGER, 
	answered_at TIMESTAMP WITHOUT TIME ZONE, 
	closed_at TIMESTAMP WITHOUT TIME ZONE, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(link_id) REFERENCES esg_auditor_links (id) ON DELETE CASCADE, 
	FOREIGN KEY(answered_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_audit_findings_company_id ON esg_audit_findings (company_id);
CREATE INDEX IF NOT EXISTS ix_esg_audit_findings_link_id ON esg_audit_findings (link_id);
CREATE TABLE IF NOT EXISTS esg_public_pages (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	report_id INTEGER NOT NULL, 
	token VARCHAR(64) NOT NULL, 
	intro VARCHAR(1000), 
	active BOOLEAN NOT NULL, 
	views INTEGER NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(report_id) REFERENCES esg_reports (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_public_pages_company_id ON esg_public_pages (company_id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_esg_public_pages_token ON esg_public_pages (token);
CREATE TABLE IF NOT EXISTS esg_scenarios (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	source VARCHAR(300) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	prices TEXT NOT NULL, 
	scopes VARCHAR(3) NOT NULL, 
	free_pct FLOAT NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_scenarios_company_id ON esg_scenarios (company_id);

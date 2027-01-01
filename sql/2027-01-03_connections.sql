-- 2027-01-03 connections to other systems: chat channels, HR / ERP lists, work orders, badge readers
CREATE TABLE IF NOT EXISTS company_connections (
	id SERIAL NOT NULL,
	company_id INTEGER NOT NULL,
	kind VARCHAR(10) NOT NULL,
	name VARCHAR(120) NOT NULL,
	config TEXT NOT NULL DEFAULT '{}',
	secret_enc TEXT,
	token_hash VARCHAR(64),
	active BOOLEAN NOT NULL DEFAULT TRUE,
	cursor INTEGER NOT NULL DEFAULT 0,
	failure_count INTEGER NOT NULL DEFAULT 0,
	problem VARCHAR(300),
	next_run_at TIMESTAMP WITHOUT TIME ZONE,
	last_run_at TIMESTAMP WITHOUT TIME ZONE,
	last_ok_at TIMESTAMP WITHOUT TIME ZONE,
	last_result TEXT,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
	PRIMARY KEY (id),
	UNIQUE (token_hash),
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE,
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_company_connections_company_id ON company_connections (company_id);
CREATE INDEX IF NOT EXISTS ix_company_connections_next_run_at ON company_connections (next_run_at);
CREATE TABLE IF NOT EXISTS company_connection_items (
	id SERIAL NOT NULL,
	connection_id INTEGER NOT NULL,
	kind VARCHAR(8) NOT NULL,
	ext_id VARCHAR(200) NOT NULL,
	local_id INTEGER,
	remote_id VARCHAR(200),
	remote_state VARCHAR(80),
	hash VARCHAR(64),
	title VARCHAR(200),
	payload TEXT,
	state VARCHAR(10) NOT NULL DEFAULT 'ok',
	attempts INTEGER NOT NULL DEFAULT 0,
	next_attempt_at TIMESTAMP WITHOUT TIME ZONE,
	error VARCHAR(300),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
	PRIMARY KEY (id),
	CONSTRAINT uq_company_connection_items UNIQUE (connection_id, kind, ext_id),
	FOREIGN KEY(connection_id) REFERENCES company_connections (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_company_connection_items_connection_id ON company_connection_items (connection_id);
CREATE INDEX IF NOT EXISTS ix_company_connection_items_created_at ON company_connection_items (created_at);
CREATE INDEX IF NOT EXISTS ix_company_connection_items_due ON company_connection_items (state, next_attempt_at);

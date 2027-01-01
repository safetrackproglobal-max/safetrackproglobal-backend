-- 2027-01-04 registers with built-in checks (maritime, aviation, PPE, recalls, hand hygiene, scheduled reports)
CREATE TABLE IF NOT EXISTS op_records (
	id SERIAL NOT NULL,
	company_id INTEGER NOT NULL,
	register VARCHAR(16) NOT NULL,
	title VARCHAR(200) NOT NULL,
	day DATE,
	data TEXT NOT NULL,
	told VARCHAR(8),
	version INTEGER NOT NULL DEFAULT 1,
	created_by INTEGER,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
	updated_by INTEGER,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
	PRIMARY KEY (id),
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE,
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL,
	FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_op_records_company_register ON op_records (company_id, register, day);


-- law updates: public texts (shared), what each company follows, and what it decided
CREATE TABLE IF NOT EXISTS law_updates (
	id SERIAL NOT NULL,
	source VARCHAR(12) NOT NULL,
	ext_id VARCHAR(60) NOT NULL,
	title VARCHAR(400) NOT NULL,
	kind VARCHAR(10) NOT NULL DEFAULT 'final',
	reference VARCHAR(120),
	summary TEXT,
	url VARCHAR(500) NOT NULL,
	topics VARCHAR(120) NOT NULL DEFAULT '',
	published DATE NOT NULL,
	effective DATE,
	comment_by DATE,
	found_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
	PRIMARY KEY (id),
	CONSTRAINT uq_law_updates_source_ext UNIQUE (source, ext_id)
);
CREATE INDEX IF NOT EXISTS ix_law_updates_published ON law_updates (published);
CREATE TABLE IF NOT EXISTS law_watch (
	company_id INTEGER NOT NULL,
	prefs TEXT NOT NULL DEFAULT '{}',
	told_id INTEGER NOT NULL DEFAULT 0,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
	PRIMARY KEY (company_id),
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS law_marks (
	company_id INTEGER NOT NULL,
	update_id INTEGER NOT NULL,
	applies BOOLEAN NOT NULL,
	obligation_id INTEGER,
	by_id INTEGER,
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
	PRIMARY KEY (company_id, update_id),
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE,
	FOREIGN KEY(update_id) REFERENCES law_updates (id) ON DELETE CASCADE,
	FOREIGN KEY(by_id) REFERENCES users (id) ON DELETE SET NULL
);

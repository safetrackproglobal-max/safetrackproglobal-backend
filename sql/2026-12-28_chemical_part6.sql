-- 2026-12-28 chemical part 6: stocktakes, store limits, exposure monitoring plan, substitution reviews, reorder link, supplier e-mail
CREATE TABLE IF NOT EXISTS chem_stocktakes (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	location VARCHAR(160), 
	status VARCHAR(8) NOT NULL, 
	started_by INTEGER, 
	started_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	closed_by INTEGER, 
	closed_at TIMESTAMP WITHOUT TIME ZONE, 
	summary TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(started_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(closed_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_chem_stocktakes_company_id ON chem_stocktakes (company_id);
CREATE TABLE IF NOT EXISTS chem_stocktake_lines (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	stocktake_id INTEGER NOT NULL, 
	item_id INTEGER NOT NULL, 
	expected BOOLEAN NOT NULL, 
	expected_location VARCHAR(160), 
	expected_qty FLOAT, 
	found BOOLEAN NOT NULL, 
	counted_qty FLOAT, 
	via VARCHAR(6), 
	by_user INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_chem_stocktake_line UNIQUE (stocktake_id, item_id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(stocktake_id) REFERENCES chem_stocktakes (id) ON DELETE CASCADE, 
	FOREIGN KEY(item_id) REFERENCES chem_items (id) ON DELETE CASCADE, 
	FOREIGN KEY(by_user) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_chem_stocktake_lines_company_id ON chem_stocktake_lines (company_id);
CREATE INDEX IF NOT EXISTS ix_chem_stocktake_lines_stocktake_id ON chem_stocktake_lines (stocktake_id);
CREATE INDEX IF NOT EXISTS ix_chem_stocktake_lines_item_id ON chem_stocktake_lines (item_id);
CREATE TABLE IF NOT EXISTS chem_store_limits (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	location VARCHAR(160) NOT NULL, 
	family VARCHAR(40) NOT NULL, 
	dim VARCHAR(6) NOT NULL, 
	max_amount FLOAT NOT NULL, 
	source VARCHAR(300), 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_chem_store_limits_company_id ON chem_store_limits (company_id);
CREATE TABLE IF NOT EXISTS chem_exposure_plans (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	seg VARCHAR(120) NOT NULL, 
	substance VARCHAR(200) NOT NULL, 
	cas VARCHAR(40), 
	item_id INTEGER, 
	kind VARCHAR(4) NOT NULL, 
	interval_months INTEGER NOT NULL, 
	first_due DATE, 
	owner_id INTEGER, 
	method VARCHAR(500), 
	active BOOLEAN NOT NULL, 
	notified_on DATE, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(item_id) REFERENCES chem_items (id) ON DELETE SET NULL, 
	FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_chem_exposure_plans_company_id ON chem_exposure_plans (company_id);
CREATE TABLE IF NOT EXISTS chem_substitutions (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	item_id INTEGER, 
	name VARCHAR(200) NOT NULL, 
	hazards VARCHAR(400), 
	reason VARCHAR(1000), 
	alternatives TEXT, 
	decision VARCHAR(12) NOT NULL, 
	decision_note VARCHAR(2000), 
	status VARCHAR(8) NOT NULL, 
	review_due DATE, 
	owner_id INTEGER, 
	new_item_id INTEGER, 
	decided_by INTEGER, 
	decided_at TIMESTAMP WITHOUT TIME ZONE, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(item_id) REFERENCES chem_items (id) ON DELETE SET NULL, 
	FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(new_item_id) REFERENCES chem_items (id) ON DELETE SET NULL, 
	FOREIGN KEY(decided_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_chem_substitutions_company_id ON chem_substitutions (company_id);
CREATE INDEX IF NOT EXISTS ix_chem_substitutions_item_id ON chem_substitutions (item_id);
ALTER TABLE chem_requests ADD COLUMN IF NOT EXISTS reorder_of INTEGER REFERENCES chem_items (id) ON DELETE SET NULL;
ALTER TABLE sds_register ADD COLUMN IF NOT EXISTS supplier_email VARCHAR(200);

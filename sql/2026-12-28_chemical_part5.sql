-- 2026-12-28 chemical part 5: container label token + usage log
CREATE TABLE IF NOT EXISTS chem_movements (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	item_id INTEGER NOT NULL, 
	kind VARCHAR(10) NOT NULL, 
	amount FLOAT, 
	unit VARCHAR(12), 
	qty_before FLOAT, 
	qty_after FLOAT, 
	from_location VARCHAR(160), 
	to_location VARCHAR(160), 
	note VARCHAR(500), 
	via VARCHAR(6) NOT NULL, 
	by_user INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(item_id) REFERENCES chem_items (id) ON DELETE CASCADE, 
	FOREIGN KEY(by_user) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_chem_movements_at ON chem_movements (at);
CREATE INDEX IF NOT EXISTS ix_chem_movements_company_id ON chem_movements (company_id);
CREATE INDEX IF NOT EXISTS ix_chem_movements_item_id ON chem_movements (item_id);
ALTER TABLE chem_items ADD COLUMN IF NOT EXISTS label_token VARCHAR(32);
CREATE UNIQUE INDEX IF NOT EXISTS ix_chem_items_label_token ON chem_items (label_token);

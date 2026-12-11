-- SIF potential review (2026-12-11): one energy-based review per incident.
CREATE TABLE IF NOT EXISTS sif_reviews (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	incident_id INTEGER NOT NULL, 
	energy_level VARCHAR(8) NOT NULL, 
	energy_types TEXT, 
	high_key VARCHAR(32), 
	joules FLOAT, 
	serious BOOLEAN NOT NULL, 
	serious_basis VARCHAR(300), 
	direct_control VARCHAR(8), 
	control_notes TEXT, 
	missing_control VARCHAR(300), 
	classification VARCHAR(10) NOT NULL, 
	capa_id INTEGER, 
	reviewed_by INTEGER, 
	reviewed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	UNIQUE (incident_id), 
	FOREIGN KEY(incident_id) REFERENCES incidents (id) ON DELETE CASCADE, 
	FOREIGN KEY(reviewed_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_sif_reviews_company_id ON sif_reviews (company_id);
CREATE INDEX IF NOT EXISTS ix_sif_reviews_classification ON sif_reviews (classification);

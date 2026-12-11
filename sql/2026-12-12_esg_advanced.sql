-- Advanced ESG (2026-12-12): report versions + approvals, hash-chained change log, extra ESG data, double materiality,
-- decarbonisation projects, settings, climate projection cache.
CREATE TABLE IF NOT EXISTS esg_settings (
	company_id INTEGER NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	discount_rate FLOAT NOT NULL, 
	bau_growth_pct FLOAT NOT NULL, 
	materiality_threshold FLOAT NOT NULL, 
	carbon_prices TEXT, 
	carbon_price_source VARCHAR(300), 
	carbon_scopes VARCHAR(3) NOT NULL, 
	carbon_liable_pct FLOAT NOT NULL, 
	sasb_industry VARCHAR(20), 
	climate_sites TEXT, 
	updated_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (company_id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS esg_reports (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	year INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	reason VARCHAR(500), 
	snapshot TEXT, 
	snapshot_hash VARCHAR(64), 
	prev_hash VARCHAR(64), 
	record_hash VARCHAR(64), 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	submitted_by INTEGER, 
	submitted_at TIMESTAMP WITHOUT TIME ZONE, 
	approved_by INTEGER, 
	approved_by_name VARCHAR(160), 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	approval_note VARCHAR(1000), 
	self_approved BOOLEAN NOT NULL, 
	published_by INTEGER, 
	published_at TIMESTAMP WITHOUT TIME ZONE, 
	review_comment VARCHAR(1000), 
	PRIMARY KEY (id), 
	CONSTRAINT uq_esg_report_version UNIQUE (company_id, year, version), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(submitted_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(approved_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(published_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_reports_company_id ON esg_reports (company_id);
CREATE TABLE IF NOT EXISTS esg_audit_log (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	user_id INTEGER, 
	user_name VARCHAR(160), 
	entity VARCHAR(30) NOT NULL, 
	entity_id VARCHAR(40), 
	action VARCHAR(20) NOT NULL, 
	summary VARCHAR(300), 
	before TEXT, 
	after TEXT, 
	prev_hash VARCHAR(64), 
	hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_audit_log_company_id ON esg_audit_log (company_id);
CREATE TABLE IF NOT EXISTS esg_data_entries (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	metric_key VARCHAR(40) NOT NULL, 
	period DATE NOT NULL, 
	site VARCHAR(160), 
	value FLOAT NOT NULL, 
	evidence VARCHAR(300) NOT NULL, 
	notes VARCHAR(500), 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_data_entries_company_id ON esg_data_entries (company_id);
CREATE INDEX IF NOT EXISTS ix_esg_data_entries_period ON esg_data_entries (period);
CREATE TABLE IF NOT EXISTS esg_material_topics (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	year INTEGER NOT NULL, 
	topic VARCHAR(4) NOT NULL, 
	impact_type VARCHAR(10) NOT NULL, 
	impact_sign VARCHAR(10) NOT NULL, 
	scale INTEGER, 
	scope INTEGER, 
	irremediable INTEGER, 
	likelihood INTEGER, 
	fin_magnitude INTEGER, 
	fin_likelihood INTEGER, 
	impacts TEXT, 
	risks TEXT, 
	opportunities TEXT, 
	rationale TEXT, 
	updated_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_esg_topic_year UNIQUE (company_id, year, topic), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_material_topics_company_id ON esg_material_topics (company_id);
CREATE TABLE IF NOT EXISTS esg_projects (
	id SERIAL NOT NULL, 
	company_id INTEGER NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	category VARCHAR(20) NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	source_key VARCHAR(240), 
	reduction_pct FLOAT, 
	fixed_t FLOAT, 
	fixed_scope INTEGER, 
	capex FLOAT NOT NULL, 
	opex_change FLOAT NOT NULL, 
	start_year INTEGER NOT NULL, 
	life_years INTEGER NOT NULL, 
	owner_id INTEGER, 
	notes VARCHAR(1000), 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_esg_projects_company_id ON esg_projects (company_id);
CREATE TABLE IF NOT EXISTS esg_climate_cache (
	key VARCHAR(40) NOT NULL, 
	data TEXT NOT NULL, 
	fetched_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (key)
);
CREATE INDEX IF NOT EXISTS ix_esg_reports_year ON esg_reports (company_id, year);
CREATE INDEX IF NOT EXISTS ix_esg_data_metric ON esg_data_entries (company_id, metric_key, period);
-- The change log is append-only: no UPDATE; DELETE only when the company itself is being deleted (cascade).
CREATE OR REPLACE FUNCTION esg_audit_log_guard() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'UPDATE' THEN
    -- only allowed change: user_id set to NULL when the user is deleted (the name and the hash stay)
    IF NEW.user_id IS NULL AND (NEW.id, NEW.company_id, NEW.at, NEW.user_name, NEW.entity, NEW.entity_id, NEW.action, NEW.summary,
        NEW.before, NEW.after, NEW.prev_hash, NEW.hash) IS NOT DISTINCT FROM (OLD.id, OLD.company_id, OLD.at, OLD.user_name, OLD.entity,
        OLD.entity_id, OLD.action, OLD.summary, OLD.before, OLD.after, OLD.prev_hash, OLD.hash) THEN
      RETURN NEW;
    END IF;
    RAISE EXCEPTION 'esg_audit_log is append-only';
  END IF;
  IF EXISTS (SELECT 1 FROM companies WHERE id = OLD.company_id) THEN
    RAISE EXCEPTION 'esg_audit_log is append-only';
  END IF;
  RETURN OLD;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS esg_audit_log_guard_trg ON esg_audit_log;
CREATE TRIGGER esg_audit_log_guard_trg BEFORE UPDATE OR DELETE ON esg_audit_log FOR EACH ROW EXECUTE FUNCTION esg_audit_log_guard();
-- A published ESG report version cannot be changed or deleted (except when the company is deleted).
CREATE OR REPLACE FUNCTION esg_report_guard() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'UPDATE' AND OLD.status = 'published' THEN
    -- only allowed change: a user id set to NULL when that user is deleted
    IF (NEW.id, NEW.company_id, NEW.year, NEW.version, NEW.status, NEW.reason, NEW.snapshot, NEW.snapshot_hash, NEW.prev_hash, NEW.record_hash,
        NEW.created_at, NEW.submitted_at, NEW.approved_by_name, NEW.approved_at, NEW.approval_note, NEW.self_approved, NEW.published_at, NEW.review_comment)
        IS DISTINCT FROM (OLD.id, OLD.company_id, OLD.year, OLD.version, OLD.status, OLD.reason, OLD.snapshot, OLD.snapshot_hash, OLD.prev_hash,
        OLD.record_hash, OLD.created_at, OLD.submitted_at, OLD.approved_by_name, OLD.approved_at, OLD.approval_note, OLD.self_approved,
        OLD.published_at, OLD.review_comment)
       OR (NEW.created_by IS NOT NULL AND NEW.created_by IS DISTINCT FROM OLD.created_by)
       OR (NEW.submitted_by IS NOT NULL AND NEW.submitted_by IS DISTINCT FROM OLD.submitted_by)
       OR (NEW.approved_by IS NOT NULL AND NEW.approved_by IS DISTINCT FROM OLD.approved_by)
       OR (NEW.published_by IS NOT NULL AND NEW.published_by IS DISTINCT FROM OLD.published_by) THEN
      RAISE EXCEPTION 'published ESG report versions are locked';
    END IF;
    RETURN NEW;
  END IF;
  IF TG_OP = 'UPDATE' AND OLD.status IN ('in_review', 'approved') AND NEW.status <> 'draft'
     AND (NEW.snapshot IS DISTINCT FROM OLD.snapshot OR NEW.snapshot_hash IS DISTINCT FROM OLD.snapshot_hash) THEN
    RAISE EXCEPTION 'frozen ESG figures cannot be changed';
  END IF;
  IF TG_OP = 'DELETE' AND OLD.status <> 'draft' AND EXISTS (SELECT 1 FROM companies WHERE id = OLD.company_id) THEN
    RAISE EXCEPTION 'only draft ESG report versions can be deleted';
  END IF;
  IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS esg_report_guard_trg ON esg_reports;
CREATE TRIGGER esg_report_guard_trg BEFORE UPDATE OR DELETE ON esg_reports FOR EACH ROW EXECUTE FUNCTION esg_report_guard();

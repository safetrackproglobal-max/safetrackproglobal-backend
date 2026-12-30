-- 2026-12-30 HSE project planner: projects, scope files, documents, questions, use of the AI, running projects
CREATE TABLE IF NOT EXISTS hpp_projects (
	id SERIAL NOT NULL, 
	company_id INTEGER, 
	user_id INTEGER NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	client VARCHAR(200), 
	location VARCHAR(200), 
	country VARCHAR(80), 
	industry VARCHAR(80), 
	project_type VARCHAR(200), 
	start_date DATE, 
	end_date DATE, 
	workforce INTEGER, 
	standards VARCHAR(500), 
	language VARCHAR(40) NOT NULL, 
	scope_text TEXT, 
	currency VARCHAR(10), 
	spare_percent INTEGER NOT NULL, 
	archived BOOLEAN NOT NULL, 
	use_company BOOLEAN NOT NULL, 
	keep_in_dm BOOLEAN NOT NULL, 
	plan TEXT, 
	plan_prev TEXT, 
	plan_model VARCHAR(80), 
	plan_at TIMESTAMP WITHOUT TIME ZONE, 
	plan_reviewed_by INTEGER, 
	plan_reviewed_at TIMESTAMP WITHOUT TIME ZONE, 
	progress TEXT, 
	started_on DATE, 
	finished_on DATE, 
	work_days VARCHAR(7), 
	job VARCHAR(32), 
	job_status VARCHAR(12), 
	job_step VARCHAR(200), 
	job_error VARCHAR(500), 
	job_beat TIMESTAMP WITHOUT TIME ZONE, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(plan_reviewed_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_hpp_projects_company_id ON hpp_projects (company_id);
CREATE INDEX IF NOT EXISTS ix_hpp_projects_user_id ON hpp_projects (user_id);
CREATE TABLE IF NOT EXISTS hpp_files (
	id SERIAL NOT NULL, 
	project_id INTEGER NOT NULL, 
	filename VARCHAR(200) NOT NULL, 
	stored VARCHAR(60) NOT NULL, 
	size INTEGER NOT NULL, 
	pages INTEGER, 
	mode VARCHAR(10) NOT NULL, 
	text TEXT, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES hpp_projects (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_hpp_files_project_id ON hpp_files (project_id);
CREATE TABLE IF NOT EXISTS hpp_docs (
	id SERIAL NOT NULL, 
	project_id INTEGER NOT NULL, 
	kind VARCHAR(40) NOT NULL, 
	fmt VARCHAR(8) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	instructions TEXT, 
	content TEXT, 
	version INTEGER NOT NULL, 
	versions TEXT, 
	model VARCHAR(80), 
	dm_id INTEGER, 
	reviewed_by INTEGER, 
	reviewed_at TIMESTAMP WITHOUT TIME ZONE, 
	job VARCHAR(32), 
	job_status VARCHAR(12), 
	job_step VARCHAR(200), 
	job_error VARCHAR(500), 
	job_beat TIMESTAMP WITHOUT TIME ZONE, 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES hpp_projects (id) ON DELETE CASCADE, 
	FOREIGN KEY(reviewed_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_hpp_docs_project_id ON hpp_docs (project_id);
CREATE TABLE IF NOT EXISTS hpp_messages (
	id SERIAL NOT NULL, 
	project_id INTEGER NOT NULL, 
	user_id INTEGER, 
	question TEXT NOT NULL, 
	answer TEXT, 
	model VARCHAR(80), 
	job VARCHAR(32), 
	job_status VARCHAR(12), 
	job_step VARCHAR(200), 
	job_error VARCHAR(500), 
	job_beat TIMESTAMP WITHOUT TIME ZONE, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES hpp_projects (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_hpp_messages_project_id ON hpp_messages (project_id);
CREATE TABLE IF NOT EXISTS hpp_usage (
	id SERIAL NOT NULL, 
	job VARCHAR(32) NOT NULL, 
	company_id INTEGER, 
	user_id INTEGER, 
	kind VARCHAR(12) NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	model VARCHAR(80), 
	tokens INTEGER NOT NULL, 
	cost FLOAT NOT NULL, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (job), 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_hpp_usage_at ON hpp_usage (at);
CREATE INDEX IF NOT EXISTS ix_hpp_usage_company_id ON hpp_usage (company_id);
CREATE INDEX IF NOT EXISTS ix_hpp_usage_user_id ON hpp_usage (user_id);
CREATE TABLE IF NOT EXISTS hpp_activities (
	id SERIAL NOT NULL, 
	project_id INTEGER NOT NULL, 
	phase VARCHAR(600) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	start DATE NOT NULL, 
	"end" DATE NOT NULL, 
	percent INTEGER NOT NULL, 
	blocked BOOLEAN NOT NULL, 
	owner VARCHAR(120), 
	note VARCHAR(1000), 
	done_on DATE, 
	removed BOOLEAN NOT NULL, 
	updated_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES hpp_projects (id) ON DELETE CASCADE, 
	FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_hpp_activities_project_id ON hpp_activities (project_id);
CREATE TABLE IF NOT EXISTS hpp_progress (
	id SERIAL NOT NULL, 
	project_id INTEGER NOT NULL, 
	day DATE NOT NULL, 
	percent FLOAT NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_hpp_progress UNIQUE (project_id, day), 
	FOREIGN KEY(project_id) REFERENCES hpp_projects (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_hpp_progress_project_id ON hpp_progress (project_id);
CREATE TABLE IF NOT EXISTS hpp_days (
	id SERIAL NOT NULL, 
	project_id INTEGER NOT NULL, 
	day DATE NOT NULL, 
	logged_at TIMESTAMP WITHOUT TIME ZONE, 
	logged_by INTEGER, 
	workers INTEGER, 
	hours FLOAT, 
	weather VARCHAR(200), 
	work_done TEXT, 
	problems TEXT, 
	inspections INTEGER, 
	observations INTEGER, 
	near_misses INTEGER, 
	first_aid INTEGER, 
	medical INTEGER, 
	lost_time INTEGER, 
	talk_id INTEGER, 
	moment TEXT, 
	job VARCHAR(32), 
	job_status VARCHAR(12), 
	job_step VARCHAR(200), 
	job_error VARCHAR(500), 
	job_beat TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_hpp_days UNIQUE (project_id, day), 
	FOREIGN KEY(project_id) REFERENCES hpp_projects (id) ON DELETE CASCADE, 
	FOREIGN KEY(logged_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(talk_id) REFERENCES toolbox_talks (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_hpp_days_project_id ON hpp_days (project_id);
CREATE TABLE IF NOT EXISTS hpp_links (
	id SERIAL NOT NULL, 
	project_id INTEGER NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	ref_id INTEGER NOT NULL, 
	added_by INTEGER, 
	at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_hpp_links UNIQUE (project_id, kind, ref_id), 
	FOREIGN KEY(project_id) REFERENCES hpp_projects (id) ON DELETE CASCADE, 
	FOREIGN KEY(added_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_hpp_links_project_id ON hpp_links (project_id);

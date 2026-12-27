-- 2026-12-27 help centre "Was this helpful?" feedback
CREATE TABLE IF NOT EXISTS help_feedback (
	id SERIAL NOT NULL, 
	article VARCHAR(80) NOT NULL, 
	helpful BOOLEAN NOT NULL, 
	comment VARCHAR(500), 
	page VARCHAR(20), 
	ip_hash VARCHAR(64), 
	user_id INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);
CREATE INDEX IF NOT EXISTS ix_help_feedback_ip_hash ON help_feedback (ip_hash);
CREATE INDEX IF NOT EXISTS ix_help_feedback_created_at ON help_feedback (created_at);
CREATE INDEX IF NOT EXISTS ix_help_feedback_article ON help_feedback (article);

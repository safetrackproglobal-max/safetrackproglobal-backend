-- Sign-in guard (2026-12-18): per-account sign-in limit that works whatever IP or VPN is used.
CREATE TABLE IF NOT EXISTS login_guards (
	id SERIAL NOT NULL, 
	email_key VARCHAR(64) NOT NULL, 
	email_hint VARCHAR(160), 
	user_id INTEGER, 
	fails INTEGER NOT NULL, 
	total_fails INTEGER NOT NULL, 
	window_start TIMESTAMP WITHOUT TIME ZONE, 
	last_fail_at TIMESTAMP WITHOUT TIME ZONE, 
	locked_until TIMESTAMP WITHOUT TIME ZONE, 
	lock_count INTEGER NOT NULL, 
	last_lock_at TIMESTAMP WITHOUT TIME ZONE, 
	pw_fp VARCHAR(16), 
	warned_at TIMESTAMP WITHOUT TIME ZONE, 
	recent JSON, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (email_key), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_login_guards_user_id ON login_guards (user_id);
CREATE INDEX IF NOT EXISTS ix_login_guards_locked_until ON login_guards (locked_until);
CREATE INDEX IF NOT EXISTS ix_login_guards_last_fail_at ON login_guards (last_fail_at);

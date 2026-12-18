-- Sign-in signals (2026-12-18): known devices, known networks, e-mail sign-in codes for admins on new VPN networks.
CREATE TABLE IF NOT EXISTS known_devices (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	device_key VARCHAR(64) NOT NULL, 
	label VARCHAR(120), 
	first_seen TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	last_seen TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	last_ip VARCHAR(64), 
	last_country VARCHAR(60), 
	sign_ins INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_known_device UNIQUE (user_id, device_key), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_known_devices_user_id ON known_devices (user_id);
CREATE TABLE IF NOT EXISTS known_networks (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	asn INTEGER NOT NULL, 
	org VARCHAR(120), 
	kind VARCHAR(10), 
	source VARCHAR(20) NOT NULL, 
	first_seen TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	last_seen TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_known_network UNIQUE (user_id, asn), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_known_networks_user_id ON known_networks (user_id);
CREATE TABLE IF NOT EXISTS signin_challenges (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	code_hash VARCHAR(64) NOT NULL, 
	ip VARCHAR(64), 
	asn INTEGER, 
	org VARCHAR(120), 
	country VARCHAR(60), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	attempts INTEGER NOT NULL, 
	used_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_signin_challenges_user_id ON signin_challenges (user_id);
CREATE INDEX IF NOT EXISTS ix_signin_challenges_created_at ON signin_challenges (created_at);

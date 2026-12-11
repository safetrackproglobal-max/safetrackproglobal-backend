-- Promo codes (2026-12-15): discount codes set by the platform team and their uses (one per payment).
CREATE TABLE IF NOT EXISTS promo_codes (
	id SERIAL NOT NULL, 
	code VARCHAR(32) NOT NULL, 
	percent_off INTEGER NOT NULL, 
	plans VARCHAR(60) NOT NULL, 
	durations VARCHAR(40) NOT NULL, 
	starts_at TIMESTAMP WITHOUT TIME ZONE, 
	expires_at TIMESTAMP WITHOUT TIME ZONE, 
	max_uses INTEGER, 
	used_count INTEGER NOT NULL, 
	active BOOLEAN NOT NULL, 
	note VARCHAR(300), 
	created_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_promo_codes_code ON promo_codes (code);
CREATE TABLE IF NOT EXISTS promo_redemptions (
	id SERIAL NOT NULL, 
	promo_id INTEGER NOT NULL, 
	payment_id INTEGER NOT NULL, 
	user_id INTEGER, 
	company_id INTEGER, 
	percent_off INTEGER NOT NULL, 
	list_amount FLOAT, 
	paid_amount FLOAT, 
	currency VARCHAR(8), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(promo_id) REFERENCES promo_codes (id) ON DELETE CASCADE, 
	UNIQUE (payment_id)
);
CREATE INDEX IF NOT EXISTS ix_promo_redemptions_company_id ON promo_redemptions (company_id);
CREATE INDEX IF NOT EXISTS ix_promo_redemptions_user_id ON promo_redemptions (user_id);
CREATE INDEX IF NOT EXISTS ix_promo_redemptions_promo_id ON promo_redemptions (promo_id);

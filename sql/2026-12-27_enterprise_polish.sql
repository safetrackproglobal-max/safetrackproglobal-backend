-- 2026-12-27 enterprise settings polish: sign-in method per session, SSO address per company, API key reason/rotation
ALTER TABLE user_sessions ADD COLUMN IF NOT EXISTS sign_in_method VARCHAR(20);
ALTER TABLE company_sso ADD COLUMN IF NOT EXISTS sp_base VARCHAR(200);
ALTER TABLE company_api_keys ADD COLUMN IF NOT EXISTS reason VARCHAR(200);
ALTER TABLE company_api_keys ADD COLUMN IF NOT EXISTS rotated_at TIMESTAMP;

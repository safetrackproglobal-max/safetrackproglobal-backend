-- Company single sign-on (SAML / OIDC) and SCIM provisioning (2026-12-26).
CREATE TABLE IF NOT EXISTS company_sso (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL UNIQUE REFERENCES companies(id) ON DELETE CASCADE,
    protocol VARCHAR(10) NOT NULL DEFAULT 'saml',
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    enforced BOOLEAN NOT NULL DEFAULT FALSE,
    jit BOOLEAN NOT NULL DEFAULT TRUE,
    allow_idp_initiated BOOLEAN NOT NULL DEFAULT FALSE,
    default_role VARCHAR(80),
    saml_idp_entity_id VARCHAR(500),
    saml_sso_url VARCHAR(1000),
    saml_certs TEXT,
    oidc_issuer VARCHAR(500),
    oidc_client_id VARCHAR(255),
    oidc_client_secret_enc TEXT,
    oidc_discovery TEXT,
    last_login_at TIMESTAMP,
    last_error VARCHAR(300),
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS company_domains (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    domain VARCHAR(253) NOT NULL UNIQUE,
    verified_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_company_domains_company ON company_domains (company_id);
CREATE TABLE IF NOT EXISTS sso_replay (
    key VARCHAR(160) PRIMARY KEY,
    company_id INTEGER,
    expires_at TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS enterprise_links (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    sso_subject VARCHAR(255),
    scim_external_id VARCHAR(255),
    scim_user_name VARCHAR(255),
    source VARCHAR(10) NOT NULL DEFAULT 'sso',
    last_sso_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_enterprise_links_subject UNIQUE (company_id, sso_subject)
);
CREATE TABLE IF NOT EXISTS scim_tokens (
    id SERIAL PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    token_hash VARCHAR(64) NOT NULL UNIQUE,
    label VARCHAR(80),
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    last_used_at TIMESTAMP,
    revoked_at TIMESTAMP
);

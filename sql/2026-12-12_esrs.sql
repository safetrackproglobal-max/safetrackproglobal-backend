-- ESRS Inline XBRL (2026-12-12): company LEI and the ESRS taxonomy version used for the export.
ALTER TABLE esg_settings ADD COLUMN IF NOT EXISTS lei VARCHAR(20);
ALTER TABLE esg_settings ADD COLUMN IF NOT EXISTS esrs_taxonomy VARCHAR(30);

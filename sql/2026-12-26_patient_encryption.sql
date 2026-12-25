-- Patient details encrypted at rest (2026-12-26): the columns hold Fernet tokens, so they become TEXT.
-- The app encrypts existing plain values at start-up (_hosp_patient_backfill); plain values stay readable until then.
ALTER TABLE patients ALTER COLUMN first_name TYPE TEXT;
ALTER TABLE patients ALTER COLUMN last_name TYPE TEXT;
ALTER TABLE patients ALTER COLUMN dob TYPE TEXT USING dob::text;
ALTER TABLE patients ALTER COLUMN phone TYPE TEXT;
ALTER TABLE patients ALTER COLUMN email TYPE TEXT;
ALTER TABLE patients ALTER COLUMN address TYPE TEXT;
ALTER TABLE patients ALTER COLUMN emergency_contact TYPE TEXT;
ALTER TABLE patients ALTER COLUMN emergency_phone TYPE TEXT;
ALTER TABLE patients ALTER COLUMN diagnosis TYPE TEXT;
ALTER TABLE patients ALTER COLUMN diagnoses TYPE TEXT USING diagnoses::text;
ALTER TABLE patients ALTER COLUMN medical_history TYPE TEXT;
ALTER TABLE patients ALTER COLUMN allergies TYPE TEXT USING allergies::text;
ALTER TABLE patients ALTER COLUMN medications TYPE TEXT USING medications::text;
ALTER TABLE patients ALTER COLUMN current_medications TYPE TEXT USING current_medications::text;

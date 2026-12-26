-- (The SQLAlchemy models keep their declared ForeignKey for relationships; only the database constraint changes.)
-- Infection control protocols, emergencies and emergency plans pointed at hospital_departments, but hospital screens create
-- departments in "departments". Postgres refused every new infection protocol. Re-point the links (NOT VALID: old rows are
-- not re-checked; new rows must reference departments).
DO $$
DECLARE r RECORD;
BEGIN
    FOR r IN SELECT tc.table_name, tc.constraint_name
             FROM information_schema.table_constraints tc
             JOIN information_schema.key_column_usage kcu ON kcu.constraint_name = tc.constraint_name AND kcu.table_name = tc.table_name
             JOIN information_schema.constraint_column_usage ccu ON ccu.constraint_name = tc.constraint_name
             WHERE tc.constraint_type = 'FOREIGN KEY' AND kcu.column_name = 'department_id' AND ccu.table_name = 'hospital_departments'
               AND tc.table_name IN ('infection_control_protocols', 'emergencies', 'emergency_preparedness')
    LOOP
        EXECUTE 'ALTER TABLE ' || quote_ident(r.table_name) || ' DROP CONSTRAINT ' || quote_ident(r.constraint_name);
    END LOOP;
END $$;
DO $$
BEGIN
    IF to_regclass('infection_control_protocols') IS NOT NULL AND NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'icp_department_fk') THEN
        ALTER TABLE infection_control_protocols ADD CONSTRAINT icp_department_fk FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE CASCADE NOT VALID;
    END IF;
    IF to_regclass('emergencies') IS NOT NULL AND NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'emergencies_department_fk') THEN
        ALTER TABLE emergencies ADD CONSTRAINT emergencies_department_fk FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE SET NULL NOT VALID;
    END IF;
    IF to_regclass('emergency_preparedness') IS NOT NULL AND NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'emergency_preparedness_department_fk') THEN
        ALTER TABLE emergency_preparedness ADD CONSTRAINT emergency_preparedness_department_fk FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE SET NULL NOT VALID;
    END IF;
END $$;

-- 2027-01-05 sites of a project template that are not on the map yet
ALTER TABLE hpp_projects ADD COLUMN IF NOT EXISTS site_ideas TEXT;

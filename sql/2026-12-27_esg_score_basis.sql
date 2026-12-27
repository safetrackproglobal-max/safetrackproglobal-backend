-- 2026-12-27 materiality: where each topic's scores come from
ALTER TABLE esg_material_topics ADD COLUMN IF NOT EXISTS score_basis VARCHAR(12);

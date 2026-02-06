-- Migración: color → color_label

-- 1. Renombrar columna
ALTER TABLE highlights RENAME COLUMN color TO color_label;

-- 2. Actualizar índice
DROP INDEX IF EXISTS idx_highlights_color;
CREATE INDEX idx_highlights_color_label ON highlights(color_label);

-- 3. Permitir NULL (para que usuario defina el label)
ALTER TABLE highlights ALTER COLUMN color_label DROP NOT NULL;

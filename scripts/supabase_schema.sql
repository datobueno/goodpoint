-- Supabase Schema for highlights-clean
-- Execute this in: https://supabase.com/dashboard/project/ekvavbrelpdtxjdggnge/sql/new

-- 1. Create sources table
CREATE TABLE IF NOT EXISTS sources (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hash text UNIQUE NOT NULL,
  filename text NOT NULL,
  upload_date timestamptz DEFAULT now(),
  content_cache jsonb,
  created_at timestamptz DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_sources_hash ON sources(hash);

-- 2. Create highlights table  
CREATE TABLE IF NOT EXISTS highlights (
  id text PRIMARY KEY,
  highlighted_text text NOT NULL,
  embedded_text text,
  color text NOT NULL,
  color_hex text,
  source_hash text,
  page int,
  line_start int,
  line_end int,
  position_confidence text,
  is_paragraph_start boolean DEFAULT false,
  upload_date timestamptz,
  created_at timestamptz DEFAULT now(),
  cluster_id text,
  paragraph int,
  highlight_parts jsonb
);

CREATE INDEX IF NOT EXISTS idx_highlights_source ON highlights(source_hash);
CREATE INDEX IF NOT EXISTS idx_highlights_color ON highlights(color);

-- 3. Enable Row Level Security
ALTER TABLE sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE highlights ENABLE ROW LEVEL SECURITY;

-- 4. Create policies for public read access
CREATE POLICY IF NOT EXISTS "Enable read for all users" ON sources
  FOR SELECT USING (true);

CREATE POLICY IF NOT EXISTS "Enable read for all users" ON highlights
  FOR SELECT USING (true);
  
-- 5. Create policies for service role insert
CREATE POLICY IF NOT EXISTS "Enable insert for service role" ON sources
  FOR INSERT WITH CHECK (true);

CREATE POLICY IF NOT EXISTS "Enable insert for service role" ON highlights
  FOR INSERT WITH CHECK (true);

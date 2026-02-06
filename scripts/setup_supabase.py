"""
Setup Supabase database schema
"""
import os
from supabase import create_client, Client
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
    raise ValueError("Missing SUPABASE_URL or SUPABASE_SERVICE_KEY in .env")

# Create Supabase client
supabase: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)

# SQL para crear las tablas
CREATE_SOURCES_TABLE = """
CREATE TABLE IF NOT EXISTS sources (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  hash text UNIQUE NOT NULL,
  filename text NOT NULL,
  upload_date timestamptz DEFAULT now(),
  content_cache jsonb,
  created_at timestamptz DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_sources_hash ON sources(hash);
"""

CREATE_HIGHLIGHTS_TABLE = """
CREATE TABLE IF NOT EXISTS highlights (
  id text PRIMARY KEY,
  highlighted_text text NOT NULL,
  embedded_text text,  color text NOT NULL,
  color_hex text,
  source_hash text,
  page int,
  line_start int,
  line_end int,
  position_confidence text,
  is_paragraph_start boolean DEFAULT false,
  upload_date timestamptz,
  created_at timestamptz DEFAULT now(),
  
  -- Campos opcionales
  cluster_id text,
  paragraph int,
  highlight_parts jsonb
);

CREATE INDEX IF NOT EXISTS idx_highlights_source ON highlights(source_hash);
CREATE INDEX IF NOT EXISTS idx_highlights_color ON highlights(color);
"""

def setup_database():
    """Create tables in Supabase"""
    print("[Setup] SQL para ejecutar en Supabase...")
    
    sql = f"""
-- 1. Crear tabla sources
{CREATE_SOURCES_TABLE}

-- 2. Crear tabla highlights  
{CREATE_HIGHLIGHTS_TABLE}

-- 3. Habilitar Row Level Security (RLS)
ALTER TABLE sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE highlights ENABLE ROW LEVEL SECURITY;

-- 4. Crear políticas públicas de lectura
CREATE POLICY "Enable read access for all users" ON sources
  FOR SELECT USING (true);

CREATE POLICY "Enable read access for all users" ON highlights
  FOR SELECT USING (true);
  
-- 5. Permitir inserts con service_key
CREATE POLICY "Enable insert for service role" ON sources
  FOR INSERT WITH CHECK (true);

CREATE POLICY "Enable insert for service role" ON highlights
  FOR INSERT WITH CHECK (true);
"""
    
    print("="*70)
    print(sql)
    print("="*70)
    print(f"\n✅ Ejecuta el SQL de arriba en:")
    print(f"   {SUPABASE_URL.replace('https://', 'https://supabase.com/dashboard/project/')}/sql/new")

if __name__ == "__main__":
    setup_database()

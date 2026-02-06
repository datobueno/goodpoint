"""
Execute SQL directly in Supabase via REST API
"""
import os
import requests
from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

SQL_COMMANDS = [
    # 1. Create sources table
    """
    CREATE TABLE IF NOT EXISTS sources (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      hash text UNIQUE NOT NULL,
      filename text NOT NULL,
      upload_date timestamptz DEFAULT now(),
      content_cache jsonb,
      created_at timestamptz DEFAULT now()
    );
    """,
    """CREATE INDEX IF NOT EXISTS idx_sources_hash ON sources(hash);""",
    
    # 2. Create highlights table
    """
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

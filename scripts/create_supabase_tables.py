#!/usr/bin/env python3
"""Execute SQL in Supabase to create tables"""
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from supabase import create_client
from dotenv import load_dotenv

# Load env
load_dotenv()
url = os.getenv('SUPABASE_URL')
key = os.getenv('SUPABASE_SERVICE_KEY')

if not url or not key:
    print("❌ Missing SUPABASE_URL or SUPABASE_SERVICE_KEY")
    sys.exit(1)

print(f"[Supabase] Connecting to {url}")
supabase = create_client(url, key)

# SQL commands to execute
sqls = [
    # Create sources table
    """
    CREATE TABLE IF NOT EXISTS sources (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      hash text UNIQUE NOT NULL,
      filename text NOT NULL,
      upload_date timestamptz DEFAULT now(),
      content_cache jsonb,
      created_at timestamptz DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_sources_hash ON sources(hash)",
    
    # Create highlights table  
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
      position_confidence text,
      is_paragraph_start boolean DEFAULT false,
      upload_date timestamptz,
      created_at timestamptz DEFAULT now(),
      cluster_id text,
      paragraph int,
      highlight_parts jsonb
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_highlights_source ON highlights(source_hash)",
    "CREATE INDEX IF NOT EXISTS idx_highlights_color ON highlights(color)",
]

print("[Supabase] Executing SQL via RPC...")

# Supabase Python client doesn't support raw SQL execution
# We need to use PostgreSQL functions or HTTP API
# For now, let's use the pg_query RPC function

try:
    # Try using rpc to execute SQL
    for i, sql in enumerate(sqls, 1):
        print(f"  [{i}/{len(sqls)}] {sql[:50]}...")
        # Supabase uses rpc for custom functions
        # We'll need to use HTTP API instead
        
    print("\n⚠️  Supabase Python client no soporta SQL directo")
    print("   Usa el SQL Editor en el dashboard:")
    print(f"   https://supabase.com/dashboard/project/{url.split('//')[1].split('.')[0]}/sql/new")
    
except Exception as e:
    print(f"❌ Error: {e}")

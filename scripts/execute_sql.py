import os
import psycopg2
from dotenv import load_dotenv
from pathlib import Path

load_dotenv()
PROJECT_ROOT = Path(__file__).resolve().parents[1]

url = os.getenv('SUPABASE_URL')
password = os.getenv('DATABASE_PASSWORD')

# Supabase pooler connection format
# User: postgres.[project-ref]
# Host: aws-0-[region].pooler.supabase.com
# Port: 5432 (Transaction mode) or 6543 (Session mode)
project_ref = url.split('//')[1].split('.')[0]
user = f"postgres.{project_ref}"
host = "aws-0-us-west-1.pooler.supabase.com"
conn_string = f"postgresql://{user}:{password}@{host}:5432/postgres"

print(f"[SQL] Conectando a Supabase PostgreSQL...")

with open(PROJECT_ROOT / 'scripts' / 'supabase_schema.sql', 'r') as f:
    sql = f.read()

try:
    conn = psycopg2.connect(conn_string)
    cur = conn.cursor()
    
    print("[SQL] Ejecutando schema...")
    cur.execute(sql)
    conn.commit()
    
    print("✅ Tablas creadas exitosamente!")
    
    cur.close()
    conn.close()
    
except Exception as e:
    print(f"❌ Error: {e}")

import os
import requests
from dotenv import load_dotenv

load_dotenv()
url = os.getenv('SUPABASE_URL')
key = os.getenv('SUPABASE_SERVICE_KEY')

# Execute via Supabase REST API with raw SQL
headers = {
    'apikey': key,
    'Authorization': f'Bearer {key}',
    'Content-Type': 'application/json'
}

# Step 1: Check if tables exist
print("[1/2] Verificando si las tablas existen...")
response = requests.get(f'{url}/rest/v1/sources?limit=1', headers=headers)
print(f"  sources: {'✓ existe' if response.status_code == 200 else '✗ no existe'}")

response = requests.get(f'{url}/rest/v1/highlights?limit=1', headers=headers)  
print(f"  highlights: {'✓ existe' if response.status_code == 200 else '✗ no existe'}")

print("\n[2/2] Para crear las tablas, copia el SQL completo del archivo:")
print("  /Users/lombi/Documents/highlights-clean/scripts/supabase_schema.sql")
print(f"\nY ejecútalo en: https://supabase.com/dashboard/project/ekvavbrelpdtxjdggnge/sql/new")


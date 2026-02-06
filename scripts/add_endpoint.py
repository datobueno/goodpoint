#!/usr/bin/env python3
"""Script para agregar endpoint GET /api/highlights al app.py"""

import sys

# Leer app.py
with open('/Users/lombi/Documents/highlights-clean/app.py', 'r') as f:
    lines = f.readlines()

# Buscar línea donde está @app.post("/api/highlights")
insert_line = None
for i, line in enumerate(lines):
    if '@app.post("/api/highlights")' in line:
        insert_line = i
        break

if insert_line is None:
    print("ERROR: No se encontró @app.post('/api/highlights')")
    sys.exit(1)

# Endpoint a insertar
endpoint_code = '''@app.get("/api/highlights")
async def get_highlights(
    pdf_hash: Optional[str] = None,
    allow_cached: bool = True
):
    """
    GET /api/highlights - Lista todos los highlights
    
    Query params:
    - pdf_hash: Filtrar por PDF específico (opcional)
    - allow_cached: Permitir cache (opcional, default: true)
    
    Returns:
        List[dict]: Lista de highlights
    """
    try:
        _, highlights = load_highlights_store()
        
        # Filtrar por pdf_hash si se proporciona
        if pdf_hash:
            highlights = [h for h in highlights if h.get("pdf_hash") == pdf_hash]
        
        return highlights
    except Exception as e:
        print(f"[ERROR] Failed to load highlights: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to load highlights: {str(e)}")


'''

# Insertar el código
lines.insert(insert_line, endpoint_code)

# Escribir app.py modificado
with open('/Users/lombi/Documents/highlights-clean/app.py', 'w') as f:
    f.writelines(lines)

print(f"✅ Endpoint GET /api/highlights agregado en línea {insert_line + 1}")

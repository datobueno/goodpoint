# Endpoint GET /api/highlights para agregar a backend/main.py
# Insertar ANTES de la línea 1429 (@app.post("/api/highlights"))

@app.get("/api/highlights")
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

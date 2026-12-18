#!/usr/bin/env python3
"""
Script simple para agregar highlights a la caché existente de embeddings.
Ejecutar después de index_blocks.py
"""

import os
import sys
import json
import logging

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from backend.core.paths import GENERATED_DIR
from backend.services.highlight_store import load_highlights_by_colors
from backend.services.embedding_service import get_embedding_service


logging.basicConfig(level=logging.INFO, format='[%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)


def main():
    logger.info("Agregando highlights a la caché existente...")
    
    cache_path_npy = os.path.join(GENERATED_DIR, "highlights_embeddings.npy")
    cache_path_json = os.path.join(GENERATED_DIR, "highlights_metadata.json")
    
    # 1. Cargar highlights
    logger.info("Cargando highlights...")
    highlights = load_highlights_by_colors(["Interesante", "Término clave", "Buscar", "Ejemplo"])
    logger.info(f"Highlights cargados: {len(highlights)}")
    
    if not highlights:
        logger.error("No se encontraron highlights")
        return 1
    
    # 2. Cargar caché existente
    existing_metadata = []
    existing_embeddings = None
    
    if os.path.exists(cache_path_json):
        with open(cache_path_json, "r", encoding="utf-8") as f:
            data = json.load(f)
            existing_metadata = data.get("highlights", [])
            logger.info(f"Metadata existente: {len(existing_metadata)} items")
    
    if os.path.exists(cache_path_npy):
        existing_embeddings = np.load(cache_path_npy)
        logger.info(f"Embeddings existentes: {existing_embeddings.shape}")
    
    # 3. Filtrar highlights que ya están en la caché
    existing_ids = {m.get("id", "") for m in existing_metadata if m.get("source_type") == "highlight"}
    new_highlights = [h for h in highlights if h.get("id", "") not in existing_ids]
    logger.info(f"Highlights nuevos (no en caché): {len(new_highlights)}")
    
    if not new_highlights:
        logger.info("Todos los highlights ya están en la caché")
        return 0
    
    # 4. Generar embeddings para nuevos highlights
    logger.info("Generando embeddings para highlights nuevos...")
    encoder = get_embedding_service().get_encoder()
    
    texts = []
    new_metadata = []
    for h in new_highlights:
        text = h.get("text") or h.get("highlighted_text", "")
        if text:
            texts.append(text)
            new_metadata.append({
                "id": h.get("id", ""),
                "text": text,
                "source_type": "highlight",
                "color": h.get("color", ""),
                "color_hex": h.get("color_hex", ""),
                "page": h.get("page"),
                "pdf_hash": h.get("pdf_hash", ""),
                "source": h.get("source", ""),
            })
    
    if not texts:
        logger.error("No hay texto para generar embeddings")
        return 1
    
    new_embeddings = encoder.encode(texts, normalize_embeddings=True, batch_size=32)
    logger.info(f"Embeddings generados: {new_embeddings.shape}")
    
    # 5. Combinar y guardar
    all_metadata = existing_metadata + new_metadata
    
    if existing_embeddings is not None:
        all_embeddings = np.vstack([existing_embeddings, new_embeddings])
    else:
        all_embeddings = new_embeddings
    
    np.save(cache_path_npy, all_embeddings)
    
    with open(cache_path_json, "w", encoding="utf-8") as f:
        json.dump({
            "highlights": all_metadata,
            "model_version": "BAAI/bge-m3",
            "generated_at": __import__("datetime").datetime.now().isoformat(),
        }, f, ensure_ascii=False, indent=2)
    
    logger.info(f"Caché actualizada: {all_embeddings.shape[0]} embeddings totales")
    logger.info(f"  - Highlights: {len([m for m in all_metadata if m.get('source_type') == 'highlight'])}")
    logger.info(f"  - Blocks: {len([m for m in all_metadata if m.get('source_type') == 'block'])}")
    
    return 0


if __name__ == "__main__":
    sys.exit(main())

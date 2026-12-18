#!/usr/bin/env python3
"""
Script para regenerar la caché de embeddings con highlights + blocks.
Ejecutar: python scripts/rebuild_embeddings_cache.py
"""

import os
import sys
import json
import logging

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from backend.core.paths import GENERATED_DIR, TEMP_PDFS_DIR
from backend.services.embedding_service import get_embedding_service
from backend.services.highlight_store import load_highlights_by_colors
from backend.services.block_service import block_service
from backend.services.pdf_content import _scan_pdf_paths, _pdf_path_index


logging.basicConfig(level=logging.INFO, format='[%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)


def main():
    logger.info("Regenerando caché completa de embeddings (highlights + blocks)...")
    
    cache_path_npy = os.path.join(GENERATED_DIR, "highlights_embeddings.npy")
    cache_path_json = os.path.join(GENERATED_DIR, "highlights_metadata.json")
    
    os.makedirs(GENERATED_DIR, exist_ok=True)
    
    # 1. Cargar highlights existentes
    logger.info("Cargando highlights...")
    # Usar los colores exactos como están en highlights.json
    highlights = load_highlights_by_colors(["Interesante", "Término clave", "Buscar", "Ejemplo"])
    logger.info(f"Highlights cargados: {len(highlights)}")
    
    # 2. Extraer blocks de todos los PDFs
    logger.info("Escaneando PDFs...")
    _scan_pdf_paths()
    
    all_metadata = []
    all_embeddings = []
    
    embedding_service = get_embedding_service()
    encoder = embedding_service.get_encoder()
    
    # 3. Procesar highlights
    if highlights:
        logger.info("Procesando highlights...")
        highlight_texts = []
        for h in highlights:
            text = h.get("text") or h.get("highlighted_text", "")
            if text:
                highlight_texts.append(text)
                all_metadata.append({
                    "id": h.get("id", ""),
                    "text": text,
                    "source_type": "highlight",
                    "color": h.get("color", ""),
                    "color_hex": h.get("color_hex", ""),
                    "page": h.get("page"),
                    "pdf_hash": h.get("pdf_hash", ""),
                    "source": h.get("source", ""),
                })
        
        if highlight_texts:
            logger.info(f"Generando embeddings para {len(highlight_texts)} highlights...")
            highlight_embeddings = encoder.encode(highlight_texts, normalize_embeddings=True, batch_size=32)
            all_embeddings.append(highlight_embeddings)
            logger.info(f"Embeddings de highlights: {highlight_embeddings.shape}")
    
    # 4. Procesar blocks de cada PDF
    logger.info("Procesando blocks de PDFs...")
    pdf_hashes = list(_pdf_path_index.keys())
    
    total_blocks = 0
    for pdf_hash in pdf_hashes:
        try:
            blocks = block_service.process_pdf(pdf_hash)
            if blocks:
                block_texts = [b.text for b in blocks]
                block_embeddings = encoder.encode(block_texts, normalize_embeddings=True, batch_size=32)
                
                for block, emb in zip(blocks, block_embeddings):
                    all_metadata.append({
                        "text": block.text,
                        "page": block.page,
                        "block_type": block.block_type,
                        "pdf_hash": block.pdf_hash,
                        "source_type": "block",
                    })
                
                all_embeddings.append(block_embeddings)
                total_blocks += len(blocks)
        except Exception as e:
            logger.warning(f"Error procesando PDF {pdf_hash}: {e}")
    
    logger.info(f"Blocks procesados: {total_blocks}")
    
    # 5. Guardar caché
    if all_embeddings:
        combined_embeddings = np.vstack(all_embeddings)
        np.save(cache_path_npy, combined_embeddings)
        
        with open(cache_path_json, "w", encoding="utf-8") as f:
            json.dump({
                "highlights": all_metadata,
                "model_version": "BAAI/bge-m3",
                "generated_at": __import__("datetime").datetime.now().isoformat(),
            }, f, ensure_ascii=False, indent=2)
        
        logger.info(f"Caché guardada: {combined_embeddings.shape[0]} embeddings totales")
        logger.info(f"  - Highlights: {len(highlights)}")
        logger.info(f"  - Blocks: {total_blocks}")
    else:
        logger.error("No se generaron embeddings")
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())

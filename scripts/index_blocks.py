#!/usr/bin/env python3
"""
Script para indexar blocks de todos los PDFs procesados.
Ejecutar: python scripts/index_blocks.py
"""

import os
import sys
import logging

# Agregar el root al path para imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.services.block_service import block_service
from backend.services.pdf_content import _pdf_path_index, _scan_pdf_paths
from backend.core.paths import TEMP_PDFS_DIR


logging.basicConfig(
    level=logging.INFO,
    format='[%(levelname)s] %(message)s'
)
logger = logging.getLogger(__name__)


def main():
    logger.info("Iniciando indexación de blocks...")
    
    # Escanear PDFs en temp_pdfs/
    logger.info("Escaneando PDFs en %s", TEMP_PDFS_DIR)
    _scan_pdf_paths()
    
    if not _pdf_path_index:
        logger.error("No se encontraron PDFs en temp_pdfs/")
        return 1
    
    logger.info("PDFs encontrados: %d", len(_pdf_path_index))
    
    pdf_hashes = list(_pdf_path_index.keys())
    
    try:
        total_blocks = block_service.process_all_pending(pdf_hashes)
        logger.info("Indexación completada: %d blocks extraídos", total_blocks)
        
        if total_blocks == 0:
            logger.warning("No se extrajeron blocks. Verificar que los PDFs tengan texto.")
        
        return 0
    except Exception as exc:
        logger.exception("Error indexando blocks: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())

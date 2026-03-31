import logging
import os
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.core.errors import http_error
from backend.repositories import workspace_state
from backend.schemas.api import ErrorResponse, SourceListResponse
from backend.services.highlight_store import load_highlights_from_json
from backend.services.pdf_content import (
    download_traceability_excel,
    load_document_structure,
    load_source_content,
)


logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/download-excel")
async def download_excel():
    enriched_path = download_traceability_excel()
    return FileResponse(
        enriched_path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename="resumen_highlights_trazabilidad.xlsx",
    )


@router.get(
    "/api/source/list",
    tags=["Sources"],
    summary="Listar sources procesados",
    description="""
    Devuelve la lista de PDFs procesados con su hash y número de highlights.

    ### Respuesta:
    - `pdf_hash`: Hash MD5 del PDF (si está disponible)
    - `source`: Nombre del PDF
    - `highlight_count`: Cantidad de highlights asociados
    """,
    response_model=SourceListResponse,
)
async def list_sources():
    if not os.path.isfile(workspace_state.GENERATED_JSON_PATH):
        return {"sources": []}

    highlights = load_highlights_from_json(workspace_state.GENERATED_JSON_PATH)
    sources_map: Dict[str, Dict[str, Any]] = {}

    for highlight in highlights:
        source_name = str(highlight.get("source") or highlight.get("article") or "").strip()
        if not source_name:
            continue
        pdf_hash = highlight.get("pdf_hash")
        entry = sources_map.get(source_name)
        if not entry:
            entry = {
                "pdf_hash": pdf_hash,
                "source": source_name,
                "highlight_count": 0,
            }
            sources_map[source_name] = entry
        if not entry.get("pdf_hash") and pdf_hash:
            entry["pdf_hash"] = pdf_hash
        entry["highlight_count"] += 1

    sources_list = sorted(
        sources_map.values(),
        key=lambda item: str(item.get("source") or "").lower(),
    )
    return {"sources": sources_list}


@router.get("/api/document/{pdf_hash}/full-structure")
async def get_document_structure(pdf_hash: str):
    try:
        return load_document_structure(pdf_hash)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("[ERROR] Failed to extract structure: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to extract document structure: {str(exc)}",
        ) from exc


@router.get(
    "/api/source/{source_hash}",
    tags=["PDF Content"],
    summary="Obtener contenido completo del source",
    description="""
    Obtiene el contenido completo del source (PDF) por hash.

    ### Flujo:
    1. Verifica caché en `/generated/{hash}_content.json`
    2. Si existe caché → retorna desde caché
    3. Si no existe → busca PDF en `temp_pdfs/` por hash
    4. Extrae contenido (texto plano por página)
    5. Guarda en caché
    6. Retorna contenido

    ### Parámetros:
    - **source_hash**: MD5 hash del PDF (se asigna al procesar PDFs)

    ### Response:
    Retorna texto plano del PDF organizado por páginas.
    """,
    responses={
        200: {
            "description": "Contenido del PDF extraído exitosamente",
            "content": {
                "application/json": {
                    "example": {
                        "source_hash": "a7f3e2b9c4d1f8e3",
                        "content": {
                            "pages": [
                                {
                                    "page_number": 1,
                                    "blocks": [
                                        {
                                            "type": "title",
                                            "text": "Introduction",
                                            "level": 1,
                                        },
                                        {
                                            "type": "paragraph",
                                            "text": "This document presents the main findings of our research.",
                                        },
                                        {
                                            "type": "subtitle",
                                            "text": "Background",
                                            "level": 2,
                                        },
                                        {
                                            "type": "list_item",
                                            "text": "• First key point about methodology",
                                        },
                                    ],
                                },
                                {
                                    "page_number": 2,
                                    "blocks": [
                                        {
                                            "type": "title",
                                            "text": "Chapter 1: Methodology",
                                            "level": 1,
                                        },
                                        {
                                            "type": "paragraph",
                                            "text": "The field of artificial intelligence has grown rapidly.",
                                        },
                                    ],
                                },
                            ],
                            "total_pages": 2,
                        },
                        "cached": True,
                    }
                }
            },
        },
        404: {
            "description": "PDF no encontrado",
            "content": {
                "application/json": {
                    "example": {
                        "detail": {
                            "error": {
                                "code": "PDF_NOT_FOUND",
                                "message": "PDF no encontrado para hash: a7f3e2b9c4d1f8e3",
                            }
                        }
                    }
                }
            },
        },
        500: {
            "description": "Error extrayendo contenido",
            "model": ErrorResponse,
        },
    },
)
async def get_source_content(source_hash: str):
    try:
        return load_source_content(source_hash)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("[ERROR] Failed to get PDF content: %s", exc)
        raise http_error(
            500,
            "PDF_CONTENT_ERROR",
            f"Error obteniendo contenido del PDF: {str(exc)}",
        ) from exc

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import APIRouter, Body, HTTPException

from backend.core.config import BASE_COLORS
from backend.core.errors import http_error
from backend.repositories.workspace_state import (
    load_cluster_assignments,
    load_space_assignments,
    load_spaces,
    save_cluster_assignments,
    save_space_assignments,
    utc_iso_timestamp,
)
from backend.schemas.api import CreateHighlightRequest, ErrorResponse, HighlightResponse, UpdateHighlightColorRequest
from backend.services.highlight_normalization import color_name_to_rgb, rgb_to_hex
from backend.services.highlight_store import load_api_highlights, load_highlights_store, save_highlights_store


router = APIRouter()


def dedupe_preserve_order(items: List[str]) -> List[str]:
    seen = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


@router.patch(
    "/api/highlights/{highlight_id}/color-label",
    tags=["Highlights"],
    summary="Actualizar color_label de un highlight",
    description="Permite al usuario definir un label personalizado para el highlight",
)
async def update_highlight_color_label(highlight_id: str, color_label: str = Body(..., embed=True)):
    from backend.repositories.supabase_repository import update_highlight_color_label as update_label

    try:
        result = update_label(highlight_id, color_label)
        if not result:
            raise http_error(404, "NOT_FOUND", f"Highlight {highlight_id} not found")
        return {
            "message": "Color label updated successfully",
            "highlight_id": highlight_id,
            "color_label": color_label,
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise http_error(500, "UPDATE_ERROR", f"Error updating color label: {exc}") from exc


@router.put("/api/highlights/{highlight_id}/color")
async def update_highlight_color(highlight_id: str, payload: UpdateHighlightColorRequest):
    color_raw = str(payload.color or "").strip()
    if not color_raw:
        raise http_error(400, "INVALID_COLOR", "Color requerido.")
    if color_raw.lower() not in BASE_COLORS:
        raise http_error(400, "INVALID_COLOR", "Color no permitido.")

    store_path, highlights = load_highlights_store()
    updated = None
    for item in highlights:
        if str(item.get("id") or "") == highlight_id:
            item["color"] = color_raw
            try:
                item["color_hex"] = rgb_to_hex(color_name_to_rgb(color_raw))
            except Exception:
                item["color_hex"] = None
            updated = item
            break

    if not updated:
        raise http_error(404, "NOT_FOUND", f"Highlight {highlight_id} not found")

    save_highlights_store(store_path, highlights)
    return {
        "highlight_id": highlight_id,
        "color": updated.get("color"),
        "color_hex": updated.get("color_hex"),
    }


@router.delete("/api/highlights/{highlight_id}")
async def delete_highlight(highlight_id: str):
    store_path, highlights = load_highlights_store()
    next_highlights = [item for item in highlights if str(item.get("id") or "") != highlight_id]
    if len(next_highlights) == len(highlights):
        raise http_error(404, "NOT_FOUND", f"Highlight {highlight_id} not found")

    save_highlights_store(store_path, next_highlights)

    cluster_assignments = [
        item
        for item in load_cluster_assignments()
        if str(item.get("highlight_id") or "") != highlight_id
    ]
    save_cluster_assignments(cluster_assignments)

    space_assignments = [
        item
        for item in load_space_assignments()
        if str(item.get("highlight_id") or "") != highlight_id
    ]
    save_space_assignments(space_assignments)
    return {"highlight_id": highlight_id, "deleted": True}


@router.post("/api/highlights", response_model=HighlightResponse)
async def create_highlight(payload: CreateHighlightRequest):
    highlighted_text = payload.highlighted_text.strip()
    embedded_text = payload.embedded_text.strip()
    source = payload.source.strip()
    color = (payload.color or "").strip() or "Sin color"
    pdf_hash = payload.pdf_hash.strip() if payload.pdf_hash else None

    if not highlighted_text:
        raise http_error(400, "INVALID_INPUT", "highlighted_text es requerido.")
    if not embedded_text:
        raise http_error(400, "INVALID_INPUT", "embedded_text es requerido.")
    if not source:
        raise http_error(400, "INVALID_INPUT", "source es requerido.")

    if highlighted_text.lower() not in embedded_text.lower():
        embedded_text = f"{highlighted_text} {embedded_text}".strip()

    space_ids_raw: List[str] = []
    if payload.space_id:
        space_ids_raw.append(payload.space_id)
    if payload.space_ids:
        space_ids_raw.extend(payload.space_ids)
    space_ids = dedupe_preserve_order([space_id.strip() for space_id in space_ids_raw if space_id and space_id.strip()])

    if space_ids:
        spaces = load_spaces()
        known_space_ids = {str(space.get("id") or "") for space in spaces}
        missing = [space_id for space_id in space_ids if space_id not in known_space_ids]
        if missing:
            raise http_error(404, "SPACE_NOT_FOUND", f"Espacios no encontrados: {', '.join(missing)}")

    store_path, highlights = load_highlights_store()
    existing_ids = {str(highlight.get("id") or "") for highlight in highlights}
    highlight_id = f"manual-{uuid4().hex[:10]}"
    while highlight_id in existing_ids:
        highlight_id = f"manual-{uuid4().hex[:10]}"

    color_hex = None
    if color.lower() != "sin color":
        try:
            color_hex = rgb_to_hex(color_name_to_rgb(color))
        except Exception:
            color_hex = None

    highlight_entry = {
        "id": highlight_id,
        "highlighted_text": highlighted_text,
        "embedded_text": embedded_text,
        "color": color,
        "color_hex": color_hex,
        "source": source,
        "page": payload.page,
        "line_start": payload.line,
        "line_end": payload.line,
        "position_confidence": "linea_unica",
        "is_paragraph_start": False,
        "paragraph": None,
        "pdf_hash": pdf_hash,
        "upload_date": utc_iso_timestamp(datetime.now(timezone.utc)),
    }

    highlights.append(highlight_entry)
    save_highlights_store(store_path, highlights)

    if space_ids:
        assignments = load_space_assignments()
        existing_pairs = {
            (str(item.get("space_id") or ""), str(item.get("highlight_id") or ""))
            for item in assignments
        }
        for space_id in space_ids:
            key = (space_id, highlight_id)
            if key in existing_pairs:
                continue
            assignments.append({"space_id": space_id, "highlight_id": highlight_id})
            existing_pairs.add(key)
        save_space_assignments(assignments)

    return highlight_entry


@router.get(
    "/api/highlights",
    tags=["Highlights"],
    summary="Listar todos los highlights",
    description="""
    Obtiene la lista completa de highlights extraídos de los PDFs procesados.

    ### Filtros disponibles:
    - **pdf_hash**: Filtra por documento específico
    - **allow_cached**: Permite usar datos en caché

    ### Respuesta:
    Lista de highlights con:
    - Texto resaltado y contexto
    - Color y color_hex
    - Información de posición (página, línea)
    - Metadatos del PDF

    ### Casos de uso:
    1. Overview de todos los highlights: `GET /api/highlights`
    2. Highlights de un PDF: `GET /api/highlights?pdf_hash=abc123`
    3. Con datos en caché: `GET /api/highlights?allow_cached=true`
    """,
    response_model=List[HighlightResponse],
    responses={
        200: {
            "description": "Lista de highlights",
            "content": {
                "application/json": {
                    "example": [
                        {
                            "id": "550e8400-e29b-41d4-a716-446655440000",
                            "highlighted_text": "Design justice",
                            "embedded_text": "justice: Design justice is a field of theory",
                            "color": "interesante",
                            "color_hex": "#FFD400",
                            "source": "Design_Justice.pdf",
                            "page": 5,
                            "line_start": 120,
                        }
                    ]
                }
            },
        },
        404: {"description": "No hay datos disponibles", "model": ErrorResponse},
    },
)
async def list_highlights(pdf_hash: Optional[str] = None, allow_cached: bool = False):
    return load_api_highlights(pdf_hash=pdf_hash, allow_cached=allow_cached)

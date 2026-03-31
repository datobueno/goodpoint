import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Tuple

import numpy as np
import openpyxl
from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile

from backend.core import runtime
from backend.core.config import GENERATED_EXCEL_PATH, MAX_FILES, MAX_SIZE_BYTES
from backend.core.errors import http_error
from backend.core.paths import GENERATED_DIR, SCRIPTS_DIR, TEMP_PDFS_DIR
from backend.repositories.supabase_repository import insert_highlights, insert_source
from backend.repositories.workspace_state import GENERATED_JSON_PATH, save_json_atomic, utc_iso_timestamp
from backend.schemas.api import ErrorResponse, ProcessPDFsResponse
from backend.services.embedding_service import get_embedding_service
from backend.services.highlight_normalization import color_name_to_rgb, normalize_highlight_for_api, rgb_to_hex
from backend.services.pdf_content import extract_pdf_full_content
from backend.services.highlight_store import (
    assign_paragraphs,
    expand_multi_highlight,
    extract_highlights_from_excel,
    load_highlights_by_colors,
    load_highlights_from_json,
)
from scripts.extraer_subrayados import get_pdf_hash


router = APIRouter()
logger = logging.getLogger(__name__)
_embedding_service = get_embedding_service()


def dedupe_preserve_order(items: List[str]) -> List[str]:
    seen = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def generate_embeddings_cache():
    logger.info("[cache] Generando caché de embeddings en background")
    highlights = load_highlights_by_colors(["interesante", "ejemplo"])
    if not highlights:
        logger.info("[cache] No hay highlights para cachear")
        return

    cache_path_npy = os.path.join(GENERATED_DIR, "highlights_embeddings.npy")
    cache_path_json = os.path.join(GENERATED_DIR, "highlights_metadata.json")

    old_highlights = []
    if os.path.exists(cache_path_json):
        try:
            with open(cache_path_json, "r", encoding="utf-8") as file:
                old_metadata = json.load(file)
            old_highlights = old_metadata.get("highlights", [])
        except Exception as exc:
            logger.warning("[cache] Error cargando caché existente: %s", exc)

    existing_ids = {highlight["id"] for highlight in old_highlights}
    new_highlights = [highlight for highlight in highlights if highlight["id"] not in existing_ids]
    all_highlights = old_highlights + new_highlights

    try:
        encoder = _embedding_service.get_encoder()
        texts = [highlight["text"] for highlight in all_highlights]
        embeddings = encoder.encode(texts, normalize_embeddings=True)
        np.save(cache_path_npy, embeddings)
        with open(cache_path_json, "w", encoding="utf-8") as file:
            json.dump(
                {
                    "highlights": all_highlights,
                    "model_version": "BAAI/bge-m3",
                    "generated_at": datetime.now().isoformat(),
                },
                file,
                ensure_ascii=False,
                indent=2,
            )
        logger.info("[cache] Caché guardado: %s highlights", len(all_highlights))
    except Exception as exc:
        logger.exception("[cache] ERROR generando caché: %s", exc)


def extract_colors_from_excel(excel_path: str) -> Dict[str, int]:
    wb = openpyxl.load_workbook(excel_path, read_only=True)
    counts: Dict[str, int] = {}
    for ws in wb.worksheets:
        headers = [str(cell.value).strip().lower() if cell.value else "" for cell in next(ws.iter_rows(min_row=1, max_row=1))]
        try:
            color_idx = headers.index("color")
        except ValueError:
            continue
        for row in ws.iter_rows(min_row=2):
            color_val = str(row[color_idx].value or "").strip()
            if color_val:
                counts[color_val] = counts.get(color_val, 0) + 1
    wb.close()
    return counts


def extract_unique_colors_from_excel(excel_path: str) -> Tuple[List[str], int]:
    wb = openpyxl.load_workbook(excel_path, read_only=True)
    colors: List[str] = []
    rows_with_color = 0
    found_color_column = False
    for ws in wb.worksheets:
        headers = [str(cell.value).strip().lower() if cell.value else "" for cell in next(ws.iter_rows(min_row=1, max_row=1))]
        try:
            color_idx = headers.index("color")
        except ValueError:
            continue
        found_color_column = True
        for row in ws.iter_rows(min_row=2):
            color_val = str(row[color_idx].value or "").strip()
            if color_val:
                rows_with_color += 1
                colors.append(color_val)
    wb.close()
    if not found_color_column:
        raise http_error(400, "MISSING_COLOR", "No se encontro la columna 'color' en el Excel generado.")
    return dedupe_preserve_order(colors), rows_with_color


def run_extractor_over_folder(folder: str) -> str:
    script_path = str(SCRIPTS_DIR / "extraer_subrayados.py")
    excel_path = os.path.join(folder, "resumen_highlights.xlsx")
    cmd = [sys.executable, script_path, folder]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except subprocess.CalledProcessError as exc:
        output = exc.stderr.decode() if exc.stderr else exc.stdout.decode() if exc.stdout else str(exc)
        raise http_error(500, "EXTRACTOR_ERROR", f"Error al ejecutar extractor: {output}") from exc
    if not os.path.exists(excel_path):
        raise http_error(500, "EXTRACTOR_ERROR", "No se genero el Excel de highlights.")
    return excel_path


def persist_generated_excel(source_path: str) -> None:
    os.makedirs(GENERATED_DIR, exist_ok=True)
    try:
        shutil.copyfile(source_path, GENERATED_EXCEL_PATH)
    except Exception as exc:
        raise http_error(500, "EXCEL_PERSIST_ERROR", f"No se pudo guardar el Excel: {exc}") from exc


def extract_terms_from_excel(excel_path: str) -> List[str]:
    wb = openpyxl.load_workbook(excel_path, read_only=True)
    terms: List[str] = []
    for ws in wb.worksheets:
        headers = [str(cell.value).strip().lower() if cell.value else "" for cell in next(ws.iter_rows(min_row=1, max_row=1))]
        try:
            color_idx = headers.index("color")
            text_idx = headers.index("texto")
        except ValueError:
            continue
        for row in ws.iter_rows(min_row=2):
            color_val = str(row[color_idx].value or "").strip().lower()
            if color_val not in ("término clave", "termino clave"):
                continue
            text_raw = str(row[text_idx].value or "")
            cleaned = re.sub(r"^\s*\[\d+(?:\.\d+)?\]\s*", "", text_raw).strip()
            if cleaned:
                terms.append(cleaned)
    wb.close()
    return terms


def build_upload_date_map(files: List[UploadFile]) -> Dict[str, str]:
    base = datetime.now(timezone.utc)
    upload_dates: Dict[str, str] = {}
    for idx, upload in enumerate(files):
        filename = upload.filename or f"file_{idx}.pdf"
        stem = os.path.splitext(filename)[0]
        timestamp = utc_iso_timestamp(base + timedelta(seconds=idx))
        upload_dates[stem.lower()] = timestamp
        upload_dates[f"{stem}.pdf".lower()] = timestamp
    return upload_dates


def apply_upload_dates(highlights: List[Dict[str, Any]], upload_dates: Dict[str, str]) -> None:
    for highlight in highlights:
        if highlight.get("upload_date"):
            continue
        source = str(highlight.get("source") or highlight.get("article") or "").strip()
        if not source:
            highlight["upload_date"] = None
            continue
        key = source.lower()
        upload_date = upload_dates.get(key)
        if upload_date is None and key.endswith(".pdf"):
            upload_date = upload_dates.get(key[:-4])
        highlight["upload_date"] = upload_date


@router.post("/api/analyze-colors")
async def analyze_colors(files: List[UploadFile] = File(...)):
    if not files:
        raise http_error(400, "INVALID_FILE", "No se enviaron archivos.")
    if len(files) > MAX_FILES:
        raise http_error(400, "LIMIT_EXCEEDED", f"Máximo {MAX_FILES} PDFs permitidos.")

    for upload in files:
        if not (upload.filename and upload.filename.lower().endswith(".pdf")):
            raise http_error(400, "INVALID_FILE", "Solo se permiten archivos PDF.")

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            for index, upload in enumerate(files):
                file_name = upload.filename or f"file_{index}.pdf"
                content = await upload.read()
                if len(content) > MAX_SIZE_BYTES:
                    raise http_error(413, "LIMIT_EXCEEDED", f"Archivo '{file_name}' excede el límite de 25 MB.")
                with open(os.path.join(tmpdir, file_name), "wb") as output_file:
                    output_file.write(content)

            excel_path = run_extractor_over_folder(tmpdir)
            color_counts = extract_colors_from_excel(excel_path)

        colors = []
        total_annotations = 0
        for name, count in color_counts.items():
            rgb = color_name_to_rgb(name)
            colors.append({"hex": rgb_to_hex(rgb), "rgb": [int(rgb[0]), int(rgb[1]), int(rgb[2])], "count": count, "defaultName": name})
            total_annotations += count
        return {"colors": colors, "meta": {"filesProcessed": len(files), "annotationsScanned": total_annotations}}
    except asyncio.CancelledError as exc:
        raise http_error(499, "REQUEST_CANCELLED", "Procesamiento cancelado por el cliente.") from exc
    except TimeoutError as exc:
        raise http_error(408, "REQUEST_TIMEOUT", "Tiempo de espera agotado al analizar colores.") from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise http_error(500, "PROCESSING_ERROR", f"Error al analizar colores: {exc}") from exc


@router.post(
    "/api/process-pdfs",
    response_model=ProcessPDFsResponse,
    tags=["PDF Processing"],
    summary="Procesar PDFs y extraer highlights",
    responses={
        400: {"description": "Archivo inválido o límite excedido", "model": ErrorResponse},
        413: {"description": "Archivo demasiado grande (>25MB)", "model": ErrorResponse},
    },
)
async def process_pdfs(background_tasks: BackgroundTasks, files: List[UploadFile] = File(...)):
    if not files:
        raise http_error(400, "INVALID_FILE", "No se enviaron archivos.")
    if len(files) > MAX_FILES:
        raise http_error(400, "LIMIT_EXCEEDED", f"Maximo {MAX_FILES} PDFs permitidos.")

    for upload in files:
        if not (upload.filename and upload.filename.lower().endswith(".pdf")):
            raise http_error(400, "INVALID_FILE", "Solo se permiten archivos PDF.")

    all_terms: List[str] = []
    highlights: List[Dict[str, Any]] = []
    colors: List[str] = []
    highlights_count = 0
    upload_dates = build_upload_date_map(files)
    pdf_hashes: List[Dict[str, str]] = []
    filename_to_hash: Dict[str, str] = {}

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            for index, upload in enumerate(files):
                file_name = upload.filename or f"file_{index}.pdf"
                content = await upload.read()
                if len(content) > MAX_SIZE_BYTES:
                    raise http_error(413, "LIMIT_EXCEEDED", f"Archivo '{file_name}' excede el limite de 25 MB.")
                with open(os.path.join(tmpdir, file_name), "wb") as output_file:
                    output_file.write(content)

            excel_path = run_extractor_over_folder(tmpdir)

            json_source = os.path.join(tmpdir, "highlights.json")
            if os.path.isfile(json_source):
                os.makedirs(GENERATED_DIR, exist_ok=True)
                with open(json_source, "r", encoding="utf-8") as file:
                    raw_highlights = json.load(file)
                if not isinstance(raw_highlights, list):
                    raise http_error(500, "JSON_INVALID", "highlights.json no tiene formato de lista.")
                apply_upload_dates(raw_highlights, upload_dates)
                save_json_atomic(GENERATED_JSON_PATH, raw_highlights, ensure_ascii=False, indent=2)
                highlights = [normalize_highlight_for_api(highlight) for highlight in load_highlights_from_json(GENERATED_JSON_PATH)]
            else:
                logger.warning("[process-pdfs] No se encontró highlights.json, usando Excel")
                raw_highlights = extract_highlights_from_excel(excel_path)
                apply_upload_dates(raw_highlights, upload_dates)
                expanded: List[Dict[str, Any]] = []
                for highlight in raw_highlights:
                    expanded.extend(expand_multi_highlight(highlight))
                highlights = [normalize_highlight_for_api(highlight) for highlight in assign_paragraphs(expanded)]

            os.makedirs(TEMP_PDFS_DIR, exist_ok=True)
            os.makedirs(GENERATED_DIR, exist_ok=True)

            for index, upload in enumerate(files):
                file_name = upload.filename or f"file_{index}.pdf"
                source_path = os.path.join(tmpdir, file_name)
                if not os.path.exists(source_path):
                    logger.warning("[process-pdfs] source_path no existe: %s", source_path)
                    continue

                dest_path = os.path.join(TEMP_PDFS_DIR, file_name)
                shutil.copy(source_path, dest_path)
                pdf_hash = get_pdf_hash(dest_path)

                content_cache_path = os.path.join(GENERATED_DIR, f"{pdf_hash}_content.json")
                if not os.path.exists(content_cache_path):
                    with open(content_cache_path, "w", encoding="utf-8") as file:
                        json.dump(extract_pdf_full_content(dest_path), file, ensure_ascii=False, indent=2)

                pdf_hashes.append({"filename": file_name, "hash": pdf_hash})
                filename_to_hash[file_name] = pdf_hash

            for highlight in highlights:
                source = highlight.get("source", "")
                for filename, hash_value in filename_to_hash.items():
                    if source.startswith(filename) or filename in source:
                        highlight["pdf_hash"] = hash_value
                        break

            if filename_to_hash and os.path.isfile(GENERATED_JSON_PATH):
                try:
                    with open(GENERATED_JSON_PATH, "r", encoding="utf-8") as file:
                        stored_highlights = json.load(file)
                    if isinstance(stored_highlights, list):
                        for item in stored_highlights:
                            if item.get("pdf_hash"):
                                continue
                            source = (item.get("source") or item.get("article") or "").strip()
                            if not source:
                                continue
                            for filename, hash_value in filename_to_hash.items():
                                if source.startswith(filename) or filename in source:
                                    item["pdf_hash"] = hash_value
                                    break
                        save_json_atomic(GENERATED_JSON_PATH, stored_highlights, ensure_ascii=False, indent=2)
                except Exception as exc:
                    logger.warning("[process-pdfs] No se pudo actualizar pdf_hash en highlights.json: %s", exc)

            all_terms.extend([highlight.get("highlighted_text") or highlight.get("text") or "" for highlight in highlights])
            colors, _ = extract_unique_colors_from_excel(excel_path)
            persist_generated_excel(excel_path)
            highlights_count = len(highlights)

        logger.info(
            "[process-pdfs] pdfs=%s highlights=%s colors_unicos=%s terms=%s",
            len(files),
            highlights_count,
            len(colors),
            len(dedupe_preserve_order(all_terms)),
        )
        runtime.HAS_PROCESSED_PDFS = True
        background_tasks.add_task(generate_embeddings_cache)

        try:
            for pdf_info in pdf_hashes:
                insert_source(hash=pdf_info["hash"], filename=pdf_info["filename"])

            highlights_for_db = [
                {
                    "id": highlight.get("id"),
                    "highlighted_text": highlight.get("highlighted_text") or highlight.get("text", ""),
                    "embedded_text": highlight.get("embedded_text") or highlight.get("embedding_text"),
                    "color_label": highlight.get("color", ""),
                    "color_hex": highlight.get("color_hex"),
                    "source_hash": highlight.get("pdf_hash"),
                    "page": highlight.get("page"),
                    "line_start": highlight.get("line_start") or highlight.get("lineStart"),
                    "line_end": highlight.get("line_end") or highlight.get("lineEnd"),
                    "position_confidence": highlight.get("position_confidence") or highlight.get("positionConfidence"),
                    "is_paragraph_start": highlight.get("is_paragraph_start") or highlight.get("isParagraphStart", False),
                    "cluster_id": highlight.get("cluster_id") or highlight.get("clusterId"),
                    "paragraph": highlight.get("paragraph"),
                    "highlight_parts": highlight.get("highlight_parts"),
                }
                for highlight in highlights
            ]
            if highlights_for_db:
                insert_highlights(highlights_for_db)
        except Exception as exc:
            logger.warning("[process-pdfs] Error guardando en Supabase: %s", exc)

        excel_public_path = "/generated/resumen_highlights.xlsx" if os.path.isfile(GENERATED_EXCEL_PATH) else None
        json_public_path = "/generated/highlights.json" if os.path.isfile(GENERATED_JSON_PATH) else None
        first_pdf_hash = pdf_hashes[0]["hash"] if pdf_hashes else None

        return {
            "message": "PDFs procesados exitosamente" if highlights else "No se encontraron highlights en los PDFs.",
            "pdfs_processed": len(files),
            "highlights_extracted": highlights_count,
            "unique_colors": len(colors),
            "colors": colors,
            "excel_path": excel_public_path,
            "json_path": json_public_path,
            "pdf_hash": first_pdf_hash,
            "pdf_hashes": pdf_hashes,
        }
    except asyncio.CancelledError as exc:
        raise http_error(499, "REQUEST_CANCELLED", "Procesamiento cancelado por el cliente.") from exc
    except TimeoutError as exc:
        raise http_error(408, "REQUEST_TIMEOUT", "Tiempo de espera agotado al procesar PDFs.") from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise http_error(500, "PROCESSING_ERROR", f"Error al procesar PDFs: {exc}") from exc

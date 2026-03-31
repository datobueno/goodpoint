import json
import logging
import os
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
from fastapi import HTTPException

from backend.core import runtime
from backend.core.config import COLOR_ALIASES, GENERATED_EXCEL_PATH
from backend.core.errors import http_error
from backend.core.paths import TEMP_PDFS_DIR
from backend.repositories.workspace_state import (
    GENERATED_JSON_PATH,
    load_cluster_assignments,
    load_highlight_clusters,
    load_json,
    save_json_atomic,
)
from backend.services.highlight_normalization import generate_embedding_text, normalize_highlight_for_api
from scripts.extraer_subrayados import get_pdf_hash


logger = logging.getLogger(__name__)


def resolve_highlights_store_path() -> str:
    return GENERATED_JSON_PATH


def load_highlights_store() -> Tuple[str, List[Dict[str, Any]]]:
    path = resolve_highlights_store_path()
    data = load_json(path, [])
    if not isinstance(data, list):
        raise http_error(500, "HIGHLIGHTS_STORE_INVALID", f"Formato inválido en {path}.")
    return path, data


def save_highlights_store(path: str, highlights: List[Dict[str, Any]]) -> None:
    save_json_atomic(path, highlights, ensure_ascii=False, indent=2)


def assign_paragraphs(highlights: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    counters: Dict[str, int] = {}
    result: List[Dict[str, Any]] = []
    for highlight in highlights:
        source = str(highlight.get("article") or highlight.get("source") or "").strip() or "default"
        page = highlight.get("page")
        if source not in counters:
            counters[source] = 1
        else:
            if highlight.get("is_paragraph_start"):
                counters[source] += 1
            elif page is not None and result and result[-1].get("page") != page:
                counters[source] += 1
        highlight["paragraph"] = counters[source]
        result.append(highlight)
    return result


def expand_multi_highlight(highlight: Dict[str, Any]) -> List[Dict[str, Any]]:
    highlighted = str(highlight.get("highlighted_text") or highlight.get("text") or "").strip()
    if "[...]" not in highlighted:
        return [highlight]
    parts = [part.strip() for part in highlighted.split("[...]") if part.strip()]
    if len(parts) <= 1:
        return [highlight]

    expanded = []
    for index, part in enumerate(parts, start=1):
        new_item = dict(highlight)
        new_item["highlighted_text"] = part
        new_item["text"] = part
        new_item["id"] = f"{highlight.get('id', 'hl')}-{index}"
        expanded.append(new_item)
    return expanded


def load_highlights_from_json(json_path: str) -> List[Dict[str, Any]]:
    try:
        with open(json_path, "r", encoding="utf-8") as file:
            highlights = json.load(file)
        expanded: List[Dict[str, Any]] = []
        for highlight in highlights:
            expanded.extend(expand_multi_highlight(highlight))
        if any(highlight.get("paragraph") is None for highlight in expanded):
            expanded = assign_paragraphs(expanded)
        return expanded
    except FileNotFoundError as exc:
        raise http_error(404, "JSON_NOT_FOUND", f"No se encontró {json_path}. Procesa PDFs primero.") from exc
    except json.JSONDecodeError as exc:
        raise http_error(500, "JSON_INVALID", f"JSON inválido en {json_path}: {exc}") from exc
    except Exception as exc:
        raise http_error(500, "JSON_READ_ERROR", f"Error leyendo {json_path}: {exc}") from exc


def _normalize_lookup_text(text: str) -> str:
    normalized = text.strip().lower()
    normalized = unicodedata.normalize("NFD", normalized)
    normalized = normalized.replace("’", "'").replace("‘", "'").replace("`", "'")
    normalized = normalized.replace("—", "-").replace("–", "-")
    if normalized and normalized[-1] in ".,;:!?":
        normalized = normalized[:-1]
    return normalized


def extract_highlights_from_excel(excel_path: str) -> List[Dict[str, Any]]:
    wb = openpyxl.load_workbook(excel_path, read_only=True)
    highlights: List[Dict[str, Any]] = []
    found_color_column = False
    found_text_column = False

    for ws in wb.worksheets:
        headers = [str(cell.value).strip().lower() if cell.value else "" for cell in next(ws.iter_rows(min_row=1, max_row=1))]
        try:
            color_idx = headers.index("color")
        except ValueError:
            continue

        found_color_column = True
        try:
            text_idx = headers.index("texto")
            found_text_column = True
        except ValueError:
            continue

        try:
            page_idx = headers.index("pagina")
        except ValueError:
            page_idx = None

        try:
            line_start_idx = headers.index("linestart")
        except ValueError:
            line_start_idx = None

        try:
            line_end_idx = headers.index("lineend")
        except ValueError:
            line_end_idx = None

        try:
            confidence_idx = headers.index("positionconfidence")
        except ValueError:
            confidence_idx = None

        sheet_title = str(ws.title or "").strip()
        article = sheet_title.split("_", 1)[1] if "_" in sheet_title else sheet_title
        row_idx = 0

        for row in ws.iter_rows(min_row=2):
            color_val = str(row[color_idx].value or "").strip()
            text_raw = str(row[text_idx].value or "")
            cleaned = re.sub(r"^\s*\[\d+(?:\.\d+)?\]\s*", "", text_raw).strip()
            if not cleaned:
                continue

            page_raw = row[page_idx].value if page_idx is not None else None
            try:
                page_val = int(page_raw) if page_raw is not None else None
            except (TypeError, ValueError):
                page_val = None

            line_start_val = None
            line_end_val = None
            position_confidence_val = "sin_linea"

            if line_start_idx is not None:
                line_start_raw = row[line_start_idx].value
                try:
                    line_start_val = int(line_start_raw) if line_start_raw not in (None, "") else None
                except (TypeError, ValueError):
                    line_start_val = None

            if line_end_idx is not None:
                line_end_raw = row[line_end_idx].value
                try:
                    line_end_val = int(line_end_raw) if line_end_raw not in (None, "") else None
                except (TypeError, ValueError):
                    line_end_val = None

            if confidence_idx is not None:
                confidence_raw = row[confidence_idx].value
                position_confidence_val = str(confidence_raw).strip() if confidence_raw else "sin_linea"

            highlights.append(
                {
                    "color": color_val,
                    "text": cleaned,
                    "article": article,
                    "page": page_val,
                    "line_start": line_start_val,
                    "line_end": line_end_val,
                    "position_confidence": position_confidence_val,
                    "id": f"{ws.title}-{row_idx}",
                }
            )
            row_idx += 1

    wb.close()

    if not found_color_column:
        raise http_error(400, "MISSING_COLOR", "No se encontro columna 'color'.")
    if not found_text_column:
        raise http_error(400, "MISSING_TEXT", "No se encontro columna 'texto'.")

    metadata_path = os.path.join(os.path.dirname(GENERATED_JSON_PATH), "highlights_metadata.json")
    if os.path.exists(metadata_path):
        try:
            with open(metadata_path, "r", encoding="utf-8") as file:
                metadata = json.load(file)
            metadata_dict = {
                _normalize_lookup_text(item.get("text", "")): item
                for item in metadata.get("highlights", [])
            }
            for highlight in highlights:
                text_key = _normalize_lookup_text(highlight["text"])
                metadata_item = metadata_dict.get(text_key)
                full_text = metadata_item.get("full_text") if metadata_item else None
                if full_text and len(full_text) >= max(len(highlight["text"]), 50):
                    highlight["embedding_text"] = generate_embedding_text(
                        {"texto": highlight["text"], "full_text": full_text}
                    )
                else:
                    highlight["embedding_text"] = highlight["text"]
        except Exception as exc:
            logger.warning("[extract_highlights_from_excel] Error cargando metadata: %s", exc)

    return highlights


def load_highlights_by_colors(colors: List[str]) -> List[Dict[str, Any]]:
    logger.info("[load_highlights_by_colors] Cargando colores: %s", colors)

    if not os.path.exists(GENERATED_EXCEL_PATH):
        logger.warning("[load_highlights_by_colors] Excel no encontrado: %s", GENERATED_EXCEL_PATH)
        return []

    colors_lower: List[str] = []
    target_colors = set()
    for color in colors:
        lower_color = color.lower()
        colors_lower.append(lower_color)
        target_colors.add(lower_color)
        target_colors.update(COLOR_ALIASES.get(lower_color, set()))

    try:
        wb = openpyxl.load_workbook(GENERATED_EXCEL_PATH, read_only=True, data_only=True)
    except Exception as exc:
        logger.warning("[load_highlights_by_colors] Error abriendo Excel: %s", exc)
        return []

    metadata_path = os.path.join(os.path.dirname(GENERATED_JSON_PATH), "highlights_metadata.json")
    metadata_dict: Dict[str, Dict[str, Any]] = {}
    if os.path.exists(metadata_path):
        try:
            with open(metadata_path, "r", encoding="utf-8") as file:
                metadata = json.load(file)
            metadata_dict = {
                _normalize_lookup_text(item.get("text", "")): item
                for item in metadata.get("highlights", [])
            }
        except Exception as exc:
            logger.warning("[load_highlights_by_colors] Error cargando metadata: %s", exc)

    highlights: List[Dict[str, Any]] = []
    for ws in wb.worksheets:
        headers = [str(cell.value or "").strip().lower() for cell in next(ws.iter_rows(min_row=1, max_row=1))]

        try:
            page_idx = headers.index("pagina")
            color_idx = headers.index("color")
            text_idx = headers.index("texto")
        except ValueError as exc:
            logger.warning("[load_highlights_by_colors] Columna faltante en %s: %s", ws.title, exc)
            continue

        sheet_title = str(ws.title or "").strip()

        for row in ws.iter_rows(min_row=2):
            try:
                page_val = row[page_idx].value
                color_val = str(row[color_idx].value or "").strip().lower()
                text_val = str(row[text_idx].value or "").strip()

                if color_val not in target_colors or not text_val:
                    continue

                highlight = {
                    "id": f"{ws.title}-{len(highlights)}",
                    "text": text_val,
                    "color": color_val,
                    "page": int(page_val) if page_val else None,
                    "source": sheet_title,
                }

                metadata_item = metadata_dict.get(_normalize_lookup_text(text_val))
                full_text = metadata_item.get("full_text") if metadata_item else None
                if full_text and len(full_text) >= max(len(text_val), 50):
                    highlight["embedding_text"] = generate_embedding_text({"texto": text_val, "full_text": full_text})
                else:
                    highlight["embedding_text"] = text_val

                highlights.append(highlight)
            except Exception as exc:
                logger.warning("[load_highlights_by_colors] Error procesando fila: %s", exc)

    wb.close()
    logger.info(
        "[load_highlights_by_colors] Cargados %s highlights de colores %s",
        len(highlights),
        colors_lower,
    )
    return highlights


def _fill_missing_pdf_hashes(highlights: List[Dict[str, Any]]) -> None:
    if not any(not highlight.get("pdf_hash") for highlight in highlights):
        return

    filename_to_hash: Dict[str, str] = {}
    if TEMP_PDFS_DIR.exists():
        for filename in os.listdir(TEMP_PDFS_DIR):
            filepath = os.path.join(TEMP_PDFS_DIR, filename)
            if not os.path.isfile(filepath):
                continue
            try:
                filename_to_hash[filename] = get_pdf_hash(filepath)
            except Exception as exc:
                logger.warning("[load_api_highlights] No se pudo calcular hash para %s: %s", filename, exc)

    if not filename_to_hash:
        return

    for highlight in highlights:
        if highlight.get("pdf_hash"):
            continue
        source = (highlight.get("source") or highlight.get("article") or "").strip()
        if not source:
            continue
        for filename, hash_value in filename_to_hash.items():
            if source.startswith(filename) or filename in source:
                highlight["pdf_hash"] = hash_value
                break


def _apply_cluster_assignments(highlights: List[Dict[str, Any]]) -> None:
    assignments = load_cluster_assignments()
    clusters = load_highlight_clusters()
    cluster_map = {
        str(cluster.get("id")): cluster
        for cluster in clusters
        if cluster.get("id")
    }
    assignment_map: Dict[str, str] = {}
    for item in assignments:
        highlight_id = str(item.get("highlight_id") or "").strip()
        cluster_id = str(item.get("cluster_id") or "").strip()
        if highlight_id and cluster_id:
            assignment_map[highlight_id] = cluster_id

    for highlight in highlights:
        highlight_id = str(highlight.get("id") or "")
        cluster_id = assignment_map.get(highlight_id)
        cluster = cluster_map.get(cluster_id) if cluster_id else None
        if cluster:
            highlight["cluster_id"] = cluster_id
            highlight["cluster_name"] = cluster.get("name")
            highlight["cluster_color"] = cluster.get("color")
        else:
            highlight.pop("cluster_id", None)
            highlight.pop("cluster_name", None)
            highlight.pop("cluster_color", None)


def load_api_highlights(pdf_hash: Optional[str] = None, allow_cached: bool = False) -> List[Dict[str, Any]]:
    if not runtime.HAS_PROCESSED_PDFS and not allow_cached:
        raise http_error(404, "NO_DATA", "No hay datos. Procesa PDFs primero.")

    highlights: Optional[List[Dict[str, Any]]] = None
    if os.path.isfile(GENERATED_JSON_PATH):
        try:
            raw_json_highlights = load_highlights_from_json(GENERATED_JSON_PATH)
            highlights = [normalize_highlight_for_api(highlight) for highlight in raw_json_highlights]
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {}
            logger.warning("[load_api_highlights] Error leyendo JSON (%s): %s", GENERATED_JSON_PATH, detail)
        except Exception as exc:
            logger.warning("[load_api_highlights] Error leyendo JSON (%s): %s", GENERATED_JSON_PATH, exc)

    if highlights is None:
        if not os.path.isfile(GENERATED_EXCEL_PATH):
            raise http_error(404, "NO_DATA", "No hay datos disponibles. Procesa PDFs primero.")
        raw_highlights = extract_highlights_from_excel(GENERATED_EXCEL_PATH)
        highlights = [normalize_highlight_for_api(highlight) for highlight in raw_highlights]

    _fill_missing_pdf_hashes(highlights)
    if pdf_hash:
        highlights = [highlight for highlight in highlights if highlight.get("pdf_hash") == pdf_hash]

    _apply_cluster_assignments(highlights)
    return highlights

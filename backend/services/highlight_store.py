import json
import logging
import os
import re
import threading
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
from fastapi import HTTPException

from backend.core import runtime
from backend.core.config import COLOR_ALIASES, GENERATED_EXCEL_PATH
from backend.core.errors import http_error
from backend.core.paths import TEMP_PDFS_DIR
from backend.repositories.workspace_state import (
    CLUSTERS_PATH,
    CLUSTER_ASSIGNMENTS_PATH,
    GENERATED_JSON_PATH,
    load_cluster_assignments,
    load_highlight_clusters,
    load_json,
    save_json_atomic,
)
from backend.services.highlight_normalization import generate_embedding_text, normalize_highlight_for_api
from backend.services.pdf_content import find_pdf_path_by_hash
from backend.services.pdf_content_cache_service import pdf_content_cache_service
from backend.services.source_metadata_service import source_metadata_service
from scripts.extraer_subrayados import get_pdf_hash


logger = logging.getLogger(__name__)
_cache_lock = threading.Lock()
_highlights_dataset_cache: Optional[Dict[str, Any]] = None
_cluster_assignment_cache: Optional[Dict[str, Any]] = None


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
    clear_highlight_cache()


def clear_highlight_cache() -> None:
    global _highlights_dataset_cache, _cluster_assignment_cache
    with _cache_lock:
        _highlights_dataset_cache = None
        _cluster_assignment_cache = None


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


def _file_signature(path: str) -> Optional[Tuple[int, int]]:
    if not os.path.isfile(path):
        return None
    stat = os.stat(path)
    return stat.st_mtime_ns, stat.st_size


def _build_sources_index(highlights: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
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

    return sorted(
        sources_map.values(),
        key=lambda item: str(item.get("source") or "").lower(),
    )


def _needs_embedded_context_refresh(highlight: Dict[str, Any]) -> bool:
    highlighted_text = str(highlight.get("highlighted_text") or highlight.get("text") or "").strip()
    embedded_text = str(highlight.get("embedded_text") or highlight.get("embedding_text") or "").strip()
    if not highlighted_text:
        return False
    if not embedded_text:
        return True
    return embedded_text.casefold() == highlighted_text.casefold()


def _extract_page_text_map(content: Dict[str, Any]) -> Dict[int, str]:
    page_text_map: Dict[int, str] = {}
    pages = content.get("pages") if isinstance(content, dict) else None
    if not isinstance(pages, list):
        return page_text_map

    for page in pages:
        if not isinstance(page, dict):
            continue
        page_number = page.get("page_number")
        if not isinstance(page_number, int):
            continue

        blocks = page.get("blocks")
        if not isinstance(blocks, list):
            continue

        texts = []
        for block in blocks:
            if not isinstance(block, dict):
                continue
            text = str(block.get("text") or "").strip()
            if text:
                texts.append(text)

        if texts:
            page_text_map[page_number] = " ".join(texts)

    return page_text_map


def _load_pdf_page_text_map(pdf_hash: str) -> Dict[int, str]:
    pdf_path = find_pdf_path_by_hash(pdf_hash)
    if not pdf_path:
        return {}
    try:
        content = pdf_content_cache_service.get_or_build_content(
            pdf_hash,
            pdf_path=pdf_path,
        ).content
    except Exception as exc:
        logger.warning(
            "[load_api_highlights] No se pudo reconstruir contexto desde PDF %s: %s",
            pdf_hash,
            exc,
        )
        return {}

    return _extract_page_text_map(content)


def _repair_embedded_context_from_pdf(highlights: List[Dict[str, Any]]) -> None:
    page_text_cache: Dict[str, Dict[int, str]] = {}
    repaired = 0

    for highlight in highlights:
        if not _needs_embedded_context_refresh(highlight):
            continue

        pdf_hash = str(highlight.get("pdf_hash") or "").strip()
        page = highlight.get("page")
        if not pdf_hash or not isinstance(page, int) or page <= 0:
            continue

        page_text_map = page_text_cache.get(pdf_hash)
        if page_text_map is None:
            page_text_map = _load_pdf_page_text_map(pdf_hash)
            page_text_cache[pdf_hash] = page_text_map

        full_text = page_text_map.get(page, "").strip()
        if not full_text:
            continue

        normalized = normalize_highlight_for_api({**highlight, "full_text": full_text})
        rebuilt = str(normalized.get("embedded_text") or "").strip()
        if not rebuilt:
            continue

        current = str(highlight.get("embedded_text") or highlight.get("embedding_text") or "").strip()
        if rebuilt.casefold() == current.casefold():
            continue

        highlight["embedded_text"] = rebuilt
        repaired += 1

    if repaired:
        logger.info(
            "[load_api_highlights] Contexto reconstruido desde texto de página para %s highlights",
            repaired,
        )


def _load_normalized_highlights() -> List[Dict[str, Any]]:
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
    return highlights


def _load_pdf_scoped_highlights(pdf_hash: str) -> List[Dict[str, Any]]:
    dataset = _get_highlights_dataset()
    highlights = [dict(highlight) for highlight in dataset["by_pdf_hash"].get(pdf_hash, [])]
    if highlights:
        _repair_embedded_context_from_pdf(highlights)
    return highlights


def _get_highlights_dataset() -> Dict[str, Any]:
    global _highlights_dataset_cache

    source_kind = "json" if os.path.isfile(GENERATED_JSON_PATH) else "excel"
    source_path = GENERATED_JSON_PATH if source_kind == "json" else GENERATED_EXCEL_PATH
    source_signature = _file_signature(source_path)

    with _cache_lock:
        cached = _highlights_dataset_cache
        if (
            cached
            and cached.get("source_kind") == source_kind
            and cached.get("source_signature") == source_signature
        ):
            return cached

    highlights = _load_normalized_highlights()
    by_pdf_hash: Dict[str, List[Dict[str, Any]]] = {}
    for highlight in highlights:
        pdf_hash = str(highlight.get("pdf_hash") or "").strip()
        if not pdf_hash:
            continue
        by_pdf_hash.setdefault(pdf_hash, []).append(highlight)

    dataset = {
        "source_kind": source_kind,
        "source_signature": source_signature,
        "highlights": highlights,
        "by_pdf_hash": by_pdf_hash,
        "sources": _build_sources_index(highlights),
    }

    with _cache_lock:
        _highlights_dataset_cache = dataset

    return dataset


def _get_cluster_assignment_context() -> Tuple[Dict[str, str], Dict[str, Dict[str, Any]]]:
    global _cluster_assignment_cache

    assignments_signature = _file_signature(CLUSTER_ASSIGNMENTS_PATH)
    clusters_signature = _file_signature(CLUSTERS_PATH)

    with _cache_lock:
        cached = _cluster_assignment_cache
        if (
            cached
            and cached.get("assignments_signature") == assignments_signature
            and cached.get("clusters_signature") == clusters_signature
        ):
            return cached["assignment_map"], cached["cluster_map"]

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

    cache_payload = {
        "assignments_signature": assignments_signature,
        "clusters_signature": clusters_signature,
        "assignment_map": assignment_map,
        "cluster_map": cluster_map,
    }

    with _cache_lock:
        _cluster_assignment_cache = cache_payload

    return assignment_map, cluster_map


def _apply_cluster_assignments(highlights: List[Dict[str, Any]]) -> None:
    assignment_map, cluster_map = _get_cluster_assignment_context()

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


def load_sources_index() -> List[Dict[str, Any]]:
    sources: List[Dict[str, Any]]
    try:
        dataset = _get_highlights_dataset()
        sources = [dict(source) for source in dataset["sources"]]
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        error_code = str(detail.get("error", {}).get("code") or detail.get("code") or "")
        if error_code != "NO_DATA":
            raise
        sources = []

    summary_map = source_metadata_service.get_summary_map()
    indexed_by_hash = {
        str(source.get("pdf_hash") or "").strip(): source
        for source in sources
        if str(source.get("pdf_hash") or "").strip()
    }

    for pdf_hash, summary in summary_map.items():
        existing = indexed_by_hash.get(pdf_hash)
        if existing:
            existing["title"] = summary.get("title")
            existing["year"] = summary.get("year")
            existing["metadata_status"] = summary.get("metadata_status")
            continue

        sources.append(
            {
                "pdf_hash": pdf_hash,
                "source": summary.get("source") or summary.get("title") or pdf_hash,
                "highlight_count": 0,
                "title": summary.get("title"),
                "year": summary.get("year"),
                "metadata_status": summary.get("metadata_status"),
            }
        )

    return sorted(
        sources,
        key=lambda item: str(item.get("source") or "").lower(),
    )


def load_api_highlights(pdf_hash: Optional[str] = None, allow_cached: bool = False) -> List[Dict[str, Any]]:
    if not runtime.HAS_PROCESSED_PDFS and not allow_cached:
        raise http_error(404, "NO_DATA", "No hay datos. Procesa PDFs primero.")

    if pdf_hash:
        highlights = _load_pdf_scoped_highlights(pdf_hash)
    else:
        dataset = _get_highlights_dataset()
        highlights = [dict(highlight) for highlight in dataset["highlights"]]
    _apply_cluster_assignments(highlights)
    return highlights

import hashlib
import json
import logging
import os
import tempfile
from typing import Any, Dict, Optional

import fitz
import openpyxl
from fastapi import HTTPException

from backend.core.config import GENERATED_EXCEL_PATH
from backend.core.errors import http_error
from backend.core.paths import GENERATED_DIR, TEMP_PDFS_DIR
from scripts.extraer_subrayados import extract_full_text_structure, get_pdf_hash


logger = logging.getLogger(__name__)


def build_traceability_export(source_excel_path: str) -> str:
    src = openpyxl.load_workbook(source_excel_path, read_only=True)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    for ws in src.worksheets:
        out_ws = wb.create_sheet(title=ws.title[:31])
        out_ws.append(
            [
                "Articulo",
                "Pagina",
                "LineStart",
                "LineEnd",
                "PositionConfidence",
                "Color",
                "Texto",
            ]
        )

        for page_val, color_val, text_val in ws.iter_rows(min_row=2, values_only=True):
            out_ws.append(
                [
                    ws.title.split("_", 1)[1] if "_" in ws.title else ws.title,
                    page_val if page_val is not None else "",
                    "",
                    "",
                    "sin_linea",
                    color_val or "",
                    text_val or "",
                ]
            )

        out_ws.auto_filter.ref = out_ws.dimensions

    src.close()

    fd, tmp_path = tempfile.mkstemp(suffix=".xlsx")
    os.close(fd)
    wb.save(tmp_path)
    wb.close()
    return tmp_path


def get_pdf_content_hash(pdf_hash: str) -> str:
    return hashlib.md5(pdf_hash.encode()).hexdigest()[:16]


def get_pdf_cache_path(pdf_hash: str) -> str:
    cache_hash = get_pdf_content_hash(pdf_hash)
    return str(GENERATED_DIR / f"{cache_hash}_content.json")


def save_pdf_content_cache(pdf_hash: str, content: Dict[str, Any]) -> None:
    cache_path = get_pdf_cache_path(pdf_hash)
    try:
        os.makedirs(GENERATED_DIR, exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as file:
            json.dump(content, file, ensure_ascii=False, indent=2)
        logger.info("[PDF Cache] Saved content cache to %s", cache_path)
    except Exception as exc:
        logger.warning("[PDF Cache] Failed to save cache: %s", exc)


def load_pdf_content_cache(pdf_hash: str) -> Optional[Dict[str, Any]]:
    cache_path = get_pdf_cache_path(pdf_hash)
    if not os.path.exists(cache_path):
        return None

    try:
        with open(cache_path, "r", encoding="utf-8") as file:
            content = json.load(file)
        logger.info("[PDF Cache] Loaded content from cache: %s", cache_path)
        return content
    except Exception as exc:
        logger.warning("[PDF Cache] Failed to load cache %s: %s", cache_path, exc)
        return None


def extract_pdf_full_content(pdf_path: str) -> Dict[str, Any]:
    try:
        doc = fitz.open(pdf_path)
        pages = []

        for page_num in range(len(doc)):
            page = doc[page_num]
            text_dict = page.get_text("dict")
            blocks = text_dict.get("blocks", [])
            page_height = page.rect.height

            semantic_blocks = []
            for block in blocks:
                if block.get("type") != 0:
                    continue

                lines = block.get("lines", [])
                if not lines:
                    continue

                block_text_parts = []
                font_sizes = []
                is_bold = False

                for line in lines:
                    line_text_parts = []
                    for span in line.get("spans", []):
                        text = span.get("text", "").strip()
                        if not text:
                            continue
                        line_text_parts.append(text)
                        font_sizes.append(span.get("size", 12))
                        font_name = span.get("font", "").lower()
                        if "bold" in font_name or "black" in font_name:
                            is_bold = True
                    if line_text_parts:
                        block_text_parts.append(" ".join(line_text_parts))

                if not block_text_parts:
                    continue

                block_text = " ".join(block_text_parts).strip()
                if len(block_text) < 2:
                    continue

                avg_font_size = sum(font_sizes) / len(font_sizes) if font_sizes else 12
                block_height = block.get("bbox", [0, 0, 0, 0])[3] - block.get("bbox", [0, 0, 0, 0])[1]
                y_position = block.get("bbox", [0, 0, 0, 0])[1]

                block_type = "paragraph"
                level = None
                if avg_font_size > 16 and is_bold:
                    block_type = "title"
                    level = 1
                elif avg_font_size > 14 and is_bold:
                    block_type = "subtitle"
                    level = 2
                elif avg_font_size > 13 and is_bold:
                    block_type = "subtitle"
                    level = 3
                elif block_text.startswith(("•", "-", "*", "1.", "2.", "3.", "4.", "5.")):
                    block_type = "list_item"
                elif y_position < page_height * 0.15 and len(block_text) < 100 and avg_font_size > 12:
                    block_type = "title"
                    level = 1
                elif len(block_text) < 50 and is_bold:
                    block_type = "subtitle"
                    level = 2

                semantic_blocks.append(
                    {
                        "type": block_type,
                        "text": block_text,
                        "level": level,
                        "font_size": avg_font_size,
                        "is_bold": is_bold,
                        "y_position": y_position,
                        "height": block_height,
                    }
                )

            merged_blocks = []
            index = 0
            while index < len(semantic_blocks):
                current = semantic_blocks[index]
                if current["type"] == "paragraph" and index + 1 < len(semantic_blocks):
                    next_block = semantic_blocks[index + 1]
                    if (
                        next_block["type"] == "paragraph"
                        and next_block["y_position"] - current["y_position"] < 30
                        and current["height"] < 50
                        and next_block["height"] < 50
                    ):
                        merged_blocks.append({"type": "paragraph", "text": f"{current['text']} {next_block['text']}"})
                        index += 2
                        continue

                clean_block = {"type": current["type"], "text": current["text"]}
                if "level" in current:
                    clean_block["level"] = current["level"]
                merged_blocks.append(clean_block)
                index += 1

            pages.append({"page_number": page_num + 1, "blocks": merged_blocks})

        doc.close()
        return {"pages": pages, "total_pages": len(pages)}
    except Exception as exc:
        raise http_error(500, "PDF_EXTRACT_ERROR", f"Error extrayendo contenido: {exc}") from exc


def find_pdf_path_by_hash(pdf_hash: str) -> Optional[str]:
    if not TEMP_PDFS_DIR.exists():
        return None
    for pdf_path in TEMP_PDFS_DIR.iterdir():
        if pdf_path.is_file() and get_pdf_hash(str(pdf_path)) == pdf_hash:
            return str(pdf_path)
    return None


def download_traceability_excel() -> str:
    if not os.path.isfile(GENERATED_EXCEL_PATH):
        raise http_error(404, "EXCEL_NOT_FOUND", "No hay Excel disponible. Procesa PDFs primero.")
    return build_traceability_export(GENERATED_EXCEL_PATH)


def load_document_structure(pdf_hash: str) -> Dict[str, Any]:
    pdf_path = find_pdf_path_by_hash(pdf_hash)
    if not pdf_path:
        raise HTTPException(status_code=404, detail=f"PDF not found for hash: {pdf_hash}")
    return extract_full_text_structure(pdf_path, use_cache=True)


def load_source_content(source_hash: str) -> Dict[str, Any]:
    cached_content = load_pdf_content_cache(source_hash)
    if cached_content is not None:
        return {"source_hash": source_hash, "content": cached_content, "cached": True}

    pdf_path = find_pdf_path_by_hash(source_hash)
    if not pdf_path:
        raise http_error(404, "PDF_NOT_FOUND", f"PDF no encontrado para hash: {source_hash}")

    content = extract_pdf_full_content(pdf_path)
    save_pdf_content_cache(source_hash, content)
    return {"source_hash": source_hash, "content": content, "cached": False}

import hashlib
import json
import logging
import os
import re
import tempfile
import threading
from typing import Any, Dict, List, Optional, Sequence, Set

import fitz
import openpyxl
from fastapi import HTTPException

from backend.core.config import GENERATED_EXCEL_PATH
from backend.core.errors import http_error
from backend.core.paths import GENERATED_DIR, TEMP_PDFS_DIR
from scripts.extraer_subrayados import extract_full_text_structure, get_pdf_hash


logger = logging.getLogger(__name__)
_pdf_path_index: Dict[str, str] = {}
_pdf_path_index_scanned = False
_pdf_path_index_lock = threading.Lock()
PDF_CONTENT_CACHE_VERSION = 4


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


def get_legacy_pdf_cache_path(pdf_hash: str) -> str:
    return str(GENERATED_DIR / f"{pdf_hash}_content.json")


def pdf_content_cache_exists(pdf_hash: str) -> bool:
    return os.path.exists(get_pdf_cache_path(pdf_hash)) or os.path.exists(get_legacy_pdf_cache_path(pdf_hash))


def save_pdf_content_cache(pdf_hash: str, content: Dict[str, Any]) -> None:
    cache_path = get_pdf_cache_path(pdf_hash)
    try:
        os.makedirs(GENERATED_DIR, exist_ok=True)
        payload = dict(content)
        payload["content_version"] = PDF_CONTENT_CACHE_VERSION
        with open(cache_path, "w", encoding="utf-8") as file:
            json.dump(payload, file, ensure_ascii=False, indent=2)
        logger.info("[PDF Cache] Saved content cache to %s", cache_path)
    except Exception as exc:
        logger.warning("[PDF Cache] Failed to save cache: %s", exc)


def load_pdf_content_cache(pdf_hash: str) -> Optional[Dict[str, Any]]:
    cache_paths = [get_pdf_cache_path(pdf_hash), get_legacy_pdf_cache_path(pdf_hash)]
    for cache_path in cache_paths:
        if not os.path.exists(cache_path):
            continue
        try:
            with open(cache_path, "r", encoding="utf-8") as file:
                content = json.load(file)
            if int(content.get("content_version") or 0) < PDF_CONTENT_CACHE_VERSION:
                continue
            logger.info("[PDF Cache] Loaded content from cache: %s", cache_path)
            return content
        except Exception as exc:
            logger.warning("[PDF Cache] Failed to load cache %s: %s", cache_path, exc)
    return None


def get_outline_cache_path(pdf_hash: str) -> str:
    cache_hash = get_pdf_content_hash(pdf_hash)
    return str(GENERATED_DIR / f"{cache_hash}_outline.json")


def get_legacy_outline_cache_path(pdf_hash: str) -> str:
    return str(GENERATED_DIR / f"{pdf_hash}_outline.json")


def outline_cache_exists(pdf_hash: str) -> bool:
    return os.path.exists(get_outline_cache_path(pdf_hash)) or os.path.exists(get_legacy_outline_cache_path(pdf_hash))


def save_outline_cache(pdf_hash: str, outline: Dict[str, Any]) -> None:
    cache_path = get_outline_cache_path(pdf_hash)
    try:
        os.makedirs(GENERATED_DIR, exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as file:
            json.dump(outline, file, ensure_ascii=False, indent=2)
        logger.info("[PDF Cache] Saved outline cache to %s", cache_path)
    except Exception as exc:
        logger.warning("[PDF Cache] Failed to save outline cache: %s", exc)


def load_outline_cache(pdf_hash: str) -> Optional[Dict[str, Any]]:
    cache_paths = [get_outline_cache_path(pdf_hash), get_legacy_outline_cache_path(pdf_hash)]
    for cache_path in cache_paths:
        if not os.path.exists(cache_path):
            continue
        try:
            with open(cache_path, "r", encoding="utf-8") as file:
                outline = json.load(file)
            logger.info("[PDF Cache] Loaded outline from cache: %s", cache_path)
            return outline
        except Exception as exc:
            logger.warning("[PDF Cache] Failed to load outline cache %s: %s", cache_path, exc)
    return None


def register_pdf_path(pdf_hash: str, pdf_path: str) -> None:
    normalized_hash = str(pdf_hash or "").strip()
    normalized_path = str(pdf_path or "").strip()
    if not normalized_hash or not normalized_path:
        return

    with _pdf_path_index_lock:
        _pdf_path_index[normalized_hash] = normalized_path


def _scan_pdf_paths() -> None:
    global _pdf_path_index_scanned

    scanned_index: Dict[str, str] = {}
    if TEMP_PDFS_DIR.exists():
        for pdf_path in TEMP_PDFS_DIR.iterdir():
            if not pdf_path.is_file():
                continue
            try:
                scanned_index[get_pdf_hash(str(pdf_path))] = str(pdf_path)
            except Exception as exc:
                logger.warning("[PDF Cache] Failed to hash %s while indexing PDFs: %s", pdf_path, exc)

    with _pdf_path_index_lock:
        _pdf_path_index.update(scanned_index)
        _pdf_path_index_scanned = True


_HEADING_NUMBER_RE = re.compile(r"^\s*((?:\d+)(?:\.\d+)*)(?:[.)]|:)?\s+(.+)$", re.IGNORECASE)
_BULLET_RE = re.compile(r"^\s*(?:[-•*‣◦]|[0-9]+[.)])\s+")
_CAPTION_START_RE = re.compile(r"^\s*(?:table|figure|fig\.|algorithm)\s+\d+\b", re.IGNORECASE)
_NOTE_BLOCK_RE = re.compile(r"^\s*note\.\s+", re.IGNORECASE)
_STRONG_SENTENCE_END_RE = re.compile(r"[.!?][\"')\]]?\s*$")
_CONTINUATION_START_RE = re.compile(r"^[a-z0-9(\[\"'“‘-]")
_MONTH_NAME_RE = re.compile(
    r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b",
    re.IGNORECASE,
)
_FIGURE_SECTION_RE = re.compile(
    r"\b(?:introduction|organization|self-?care|participation|ground rules|timeline|phase|workshop|interviews?)\b",
    re.IGNORECASE,
)
_COMMON_FRAGMENT_WORDS = {
    "a",
    "an",
    "and",
    "as",
    "at",
    "be",
    "but",
    "by",
    "for",
    "from",
    "in",
    "into",
    "is",
    "it",
    "its",
    "of",
    "on",
    "or",
    "that",
    "the",
    "their",
    "this",
    "to",
    "was",
    "with",
    "work",
    "data",
    "field",
    "study",
    "paper",
}


def _normalize_outline_text(text: str) -> str:
    normalized = " ".join(str(text or "").split()).strip()
    normalized = normalized.replace("’", "'").replace("‘", "'").replace("`", "'")
    normalized = normalized.replace("—", "-").replace("–", "-")
    return normalized


def _canonical_block_key(text: str) -> str:
    normalized = _normalize_outline_text(text).casefold()
    normalized = re.sub(r"^\d+\s+(?=[a-z].*et al\.?$)", "", normalized)
    normalized = re.sub(r"\b\d+:\d+\b", "", normalized)
    normalized = re.sub(r"\bpage\s+\d+(?:\s+of\s+\d+)?\b", "", normalized)
    normalized = re.sub(r"\s+\d+$", "", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip(" -,:;.")
    return normalized


def _is_table_like_text(text: str) -> bool:
    normalized = _normalize_outline_text(text)
    lower = normalized.casefold()
    if re.search(r"\b(?:table|figure)\s+\d+\b", lower):
        return True
    if len(normalized) <= 80 and re.search(r"\b(?:term|criteria|definition|method|language|code|role|name)\b", lower):
        return True
    return False


def _to_rect_tuple(value: Any) -> Optional[tuple[float, float, float, float]]:
    if value is None:
        return None
    if isinstance(value, fitz.Rect):
        return (float(value.x0), float(value.y0), float(value.x1), float(value.y1))
    if isinstance(value, (list, tuple)) and len(value) >= 4:
        try:
            x0, y0, x1, y1 = (float(value[0]), float(value[1]), float(value[2]), float(value[3]))
        except (TypeError, ValueError):
            return None
        if x1 <= x0 or y1 <= y0:
            return None
        return (x0, y0, x1, y1)
    return None


def _rect_area(rect: tuple[float, float, float, float]) -> float:
    return max(0.0, rect[2] - rect[0]) * max(0.0, rect[3] - rect[1])


def _expand_rect(rect: tuple[float, float, float, float], *, padding: float) -> tuple[float, float, float, float]:
    return (rect[0] - padding, rect[1] - padding, rect[2] + padding, rect[3] + padding)


def _rects_intersect(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])


def _merge_rectangles(rectangles: Sequence[tuple[float, float, float, float]]) -> List[tuple[float, float, float, float]]:
    merged: List[tuple[float, float, float, float]] = []
    for rect in rectangles:
        pending = rect
        next_merged: List[tuple[float, float, float, float]] = []
        for existing in merged:
            if _rects_intersect(_expand_rect(existing, padding=18.0), _expand_rect(pending, padding=18.0)):
                pending = (
                    min(existing[0], pending[0]),
                    min(existing[1], pending[1]),
                    max(existing[2], pending[2]),
                    max(existing[3], pending[3]),
                )
            else:
                next_merged.append(existing)
        next_merged.append(pending)
        merged = next_merged
    return merged


def _collect_visual_regions(page: fitz.Page, text_blocks: Sequence[Dict[str, Any]]) -> List[tuple[float, float, float, float]]:
    page_area = max(1.0, float(page.rect.width) * float(page.rect.height))
    rectangles: List[tuple[float, float, float, float]] = []

    for block in text_blocks:
        if block.get("type") == 0:
            continue
        rect = _to_rect_tuple(block.get("bbox"))
        if rect and _rect_area(rect) >= page_area * 0.002:
            rectangles.append(rect)

    try:
        for drawing in page.get_drawings():
            rect = _to_rect_tuple(drawing.get("rect"))
            if not rect:
                continue
            area = _rect_area(rect)
            if area < page_area * 0.0015:
                continue
            rectangles.append(rect)
    except Exception:
        logger.debug("[PDF Content] No se pudieron inspeccionar drawings de la página", exc_info=True)

    return _merge_rectangles(rectangles)


def _block_bbox(block: Dict[str, Any]) -> tuple[float, float, float, float]:
    x0 = float(block.get("x_position") or 0.0)
    y0 = float(block.get("y_position") or 0.0)
    x1 = x0 + float(block.get("width") or 0.0)
    y1 = y0 + float(block.get("height") or 0.0)
    return (x0, y0, x1, y1)


def _intersection_fraction(
    block_rect: tuple[float, float, float, float],
    region_rect: tuple[float, float, float, float],
) -> float:
    ix0 = max(block_rect[0], region_rect[0])
    iy0 = max(block_rect[1], region_rect[1])
    ix1 = min(block_rect[2], region_rect[2])
    iy1 = min(block_rect[3], region_rect[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    intersection = (ix1 - ix0) * (iy1 - iy0)
    return intersection / max(_rect_area(block_rect), 1.0)


def _looks_like_figure_label_block(block: Dict[str, Any]) -> bool:
    text = _normalize_outline_text(block.get("text", ""))
    if not text:
        return False

    line_count = int(block.get("line_count") or 0)
    if _CAPTION_START_RE.match(text):
        return True
    if line_count < 3:
        return False

    words = text.split()
    word_count = len(words)
    if word_count == 0:
        return False

    short_line_ratio = float(block.get("short_line_ratio") or 0.0)
    avg_words_per_line = word_count / max(line_count, 1)
    sentence_ends = len(re.findall(r"[.!?](?:\s|$)", text))
    uppercase_tokens = sum(
        1
        for word in words
        if len(word) >= 3 and word.replace("-", "").replace("/", "").isupper()
    )
    month_hits = len(_MONTH_NAME_RE.findall(text))

    if month_hits >= 3 and line_count >= 5:
        return True
    if short_line_ratio >= 0.6 and avg_words_per_line <= 7 and sentence_ends <= 2:
        return True
    if uppercase_tokens >= 4 and line_count >= 4 and short_line_ratio >= 0.45:
        return True
    if _FIGURE_SECTION_RE.search(text) and line_count >= 5 and short_line_ratio >= 0.35:
        return True
    return False


def _detect_figure_block_indices(
    blocks: Sequence[Dict[str, Any]],
    visual_regions: Sequence[tuple[float, float, float, float]],
) -> Set[int]:
    if not blocks:
        return set()

    figure_indices: Set[int] = set()
    seeded_indices: List[int] = []

    for index, block in enumerate(blocks):
        rect = _block_bbox(block)
        overlap = max((_intersection_fraction(rect, region) for region in visual_regions), default=0.0)
        text = _normalize_outline_text(block.get("text", ""))
        if overlap >= 0.32:
            figure_indices.add(index)
            seeded_indices.append(index)
            continue
        if _CAPTION_START_RE.match(text):
            figure_indices.add(index)
            seeded_indices.append(index)
            continue
        if _looks_like_figure_label_block(block):
            figure_indices.add(index)
            seeded_indices.append(index)

    for seed in seeded_indices:
        seed_block = blocks[seed]
        seed_rect = _expand_rect(_block_bbox(seed_block), padding=36.0)
        seed_text = _normalize_outline_text(seed_block.get("text", ""))
        is_caption_seed = bool(_CAPTION_START_RE.match(seed_text))
        for index, block in enumerate(blocks):
            if index in figure_indices:
                continue
            rect = _block_bbox(block)
            if not _rects_intersect(seed_rect, rect):
                continue
            text = _normalize_outline_text(block.get("text", ""))
            line_count = int(block.get("line_count") or 0)
            short_line_ratio = float(block.get("short_line_ratio") or 0.0)
            if _looks_like_figure_label_block(block):
                figure_indices.add(index)
                continue
            if is_caption_seed and line_count >= 2 and short_line_ratio >= 0.3:
                figure_indices.add(index)
                continue
            if line_count >= 4 and short_line_ratio >= 0.5:
                figure_indices.add(index)
                continue
            if text.startswith("•") or text.startswith("-"):
                figure_indices.add(index)

    compact_candidates = [
        index
        for index, block in enumerate(blocks)
        if int(block.get("line_count") or 0) == 1
        and len(_normalize_outline_text(block.get("text", ""))) <= 48
    ]
    if len(compact_candidates) >= 5:
        compact_candidates.sort(key=lambda idx: float(blocks[idx].get("y_position") or 0.0))
        cluster: List[int] = []
        for index in compact_candidates:
            if not cluster:
                cluster = [index]
                continue
            prev_index = cluster[-1]
            prev_y = float(blocks[prev_index].get("y_position") or 0.0)
            current_y = float(blocks[index].get("y_position") or 0.0)
            if current_y - prev_y <= 18.0:
                cluster.append(index)
                continue
            if len(cluster) >= 5:
                x_positions = [float(blocks[idx].get("x_position") or 0.0) for idx in cluster]
                if max(x_positions) - min(x_positions) >= 120.0:
                    figure_indices.update(cluster)
            cluster = [index]
        if len(cluster) >= 5:
            x_positions = [float(blocks[idx].get("x_position") or 0.0) for idx in cluster]
            if max(x_positions) - min(x_positions) >= 120.0:
                figure_indices.update(cluster)

    return figure_indices


def _merge_page_boundary_paragraphs(pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if len(pages) < 2:
        return pages

    for page_index in range(len(pages) - 1):
        current_blocks = pages[page_index].get("blocks") if isinstance(pages[page_index].get("blocks"), list) else []
        next_blocks = pages[page_index + 1].get("blocks") if isinstance(pages[page_index + 1].get("blocks"), list) else []
        if not current_blocks or not next_blocks:
            continue

        current = current_blocks[-1]
        next_block = next_blocks[0]
        if current.get("type") != "paragraph" or next_block.get("type") != "paragraph":
            continue
        if current.get("region_type") != "body" or next_block.get("region_type") != "body":
            continue
        if int(current.get("column_id") or 0) != int(next_block.get("column_id") or 0):
            continue

        current_text = _normalize_outline_text(current.get("text", ""))
        next_text = _normalize_outline_text(next_block.get("text", ""))
        if not current_text or not next_text:
            continue
        if _has_strong_sentence_end(current_text) and not _starts_as_continuation(next_text):
            continue
        if not (_starts_as_continuation(next_text) or current_text.endswith("-")):
            continue

        merged = _merge_paragraph_blocks(current, next_block)
        current_blocks[-1] = {
            **current,
            "text": merged.get("text"),
            "width": max(float(current.get("width") or 0.0), float(next_block.get("width") or 0.0)),
            "confidence": min(float(current.get("confidence") or 0.35), float(next_block.get("confidence") or 0.35)),
        }
        del next_blocks[0]

    return pages


def _has_strong_sentence_end(text: str) -> bool:
    normalized = _normalize_outline_text(text)
    return bool(normalized and _STRONG_SENTENCE_END_RE.search(normalized))


def _starts_as_continuation(text: str) -> bool:
    normalized = _normalize_outline_text(text)
    return bool(normalized and _CONTINUATION_START_RE.match(normalized))


def _join_hyphenated(left: str, right: str) -> Optional[str]:
    left_normalized = _normalize_outline_text(left)
    right_normalized = _normalize_outline_text(right)
    if not left_normalized or not right_normalized:
        return None
    if not left_normalized.endswith("-"):
        return None
    first_right = right_normalized[:1]
    if not first_right or not first_right.islower():
        return None
    return f"{left_normalized[:-1]}{right_normalized}"


def _repair_span_fragment_spaces(text: str) -> str:
    normalized = _normalize_outline_text(text)
    if not normalized:
        return ""

    previous = None
    current = normalized
    while previous != current:
        previous = current
        current = re.sub(
            r"\b([A-Za-z]{3,6})\s+([A-Za-z]{1,2})\s+([A-Za-z]{3,7})\b",
            lambda match: match.group(0)
            if (
                match.group(1).casefold() in _COMMON_FRAGMENT_WORDS
                or match.group(3).casefold() in _COMMON_FRAGMENT_WORDS
            )
            else f"{match.group(1)}{match.group(2)}{match.group(3)}",
            current,
        )

    return current


def _build_line_text(spans: Sequence[Dict[str, Any]]) -> str:
    parts: List[str] = []
    prev_x1: Optional[float] = None

    ordered_spans = sorted(
        (span for span in spans if span.get("text")),
        key=lambda span: float((span.get("bbox") or [0, 0, 0, 0])[0]),
    )
    for span in ordered_spans:
        raw_text = str(span.get("text") or "")
        text = raw_text.strip()
        if not text:
            continue

        bbox = span.get("bbox") or [0, 0, 0, 0]
        x0 = float(bbox[0] or 0.0)
        x1 = float(bbox[2] or 0.0)

        if not parts:
            parts.append(text)
        else:
            gap = x0 - (prev_x1 or x0)
            previous_text = parts[-1]
            concat_without_space = False
            if previous_text and text:
                if text[:1] in {".", ",", ";", ":", ")", "]", "%"}:
                    concat_without_space = True
                elif previous_text[-1:] in {"(", "[", "$", "€"}:
                    concat_without_space = True
                elif gap <= 0.0 and previous_text[-1:].isalnum() and text[:1].isalnum():
                    concat_without_space = True
            if concat_without_space:
                parts[-1] = f"{parts[-1]}{text}"
            else:
                parts.append(text)

        prev_x1 = x1

    return _repair_span_fragment_spaces(" ".join(parts))


def _merge_line_texts(line_texts: Sequence[str]) -> str:
    merged: List[str] = []
    for line_text in line_texts:
        normalized = _normalize_outline_text(line_text)
        if not normalized:
            continue
        if not merged:
            merged.append(normalized)
            continue

        hyphen_join = _join_hyphenated(merged[-1], normalized)
        if hyphen_join:
            merged[-1] = hyphen_join
            continue

        if not _has_strong_sentence_end(merged[-1]) and _starts_as_continuation(normalized):
            merged[-1] = f"{merged[-1]} {normalized}"
            continue

        merged.append(normalized)

    return _repair_span_fragment_spaces(" ".join(merged))


def _detect_column_threshold(blocks: Sequence[Dict[str, Any]], page_width: float) -> Optional[float]:
    candidates = []
    for block in blocks:
        text = _normalize_outline_text(block.get("text", ""))
        width = float(block.get("width") or 0.0)
        x_position = block.get("x_position")
        if not text or x_position is None:
            continue
        if len(text) < 20 or width <= 0:
            continue
        if width >= page_width * 0.72:
            continue
        candidates.append((float(x_position), width))

    if len(candidates) < 6:
        return None

    x_positions = sorted(position for position, _ in candidates)
    split_index = len(x_positions) // 2
    left = x_positions[:split_index]
    right = x_positions[split_index:]
    if not left or not right:
        return None
    left_anchor = left[len(left) // 2]
    right_anchor = right[len(right) // 2]
    if right_anchor - left_anchor < page_width * 0.18:
        return None
    return (left_anchor + right_anchor) / 2.0


def _apply_reading_order(blocks: Sequence[Dict[str, Any]], page_width: float) -> List[Dict[str, Any]]:
    if not blocks:
        return []

    column_threshold = _detect_column_threshold(blocks, page_width)
    narrow_column_ys: List[float] = []
    if column_threshold is not None:
        for block in blocks:
            width = float(block.get("width") or 0.0)
            x_position = float(block.get("x_position") or 0.0)
            y_position = float(block.get("y_position") or 0.0)
            if width <= 0 or width >= page_width * 0.72:
                continue
            if x_position < column_threshold:
                narrow_column_ys.append(y_position)
            else:
                narrow_column_ys.append(y_position)
    column_start_y = min(narrow_column_ys) if narrow_column_ys else 0.0

    ordered: List[Dict[str, Any]] = []
    for block in blocks:
        next_block = dict(block)
        width = float(block.get("width") or 0.0)
        x_position = float(block.get("x_position") or 0.0)
        y_position = float(block.get("y_position") or 0.0)
        if column_threshold is None:
            column_id = 0
            order_bucket = 0
        elif width >= page_width * 0.72:
            column_id = 0
            order_bucket = 0 if y_position < column_start_y + 36 else 3
        else:
            column_id = 0 if x_position < column_threshold else 1
            order_bucket = 1 + column_id
        next_block["column_id"] = column_id
        next_block["order_bucket"] = order_bucket
        ordered.append(next_block)

    ordered.sort(
        key=lambda block: (
            int(block.get("order_bucket") or 0),
            float(block.get("y_position") or 0.0),
            float(block.get("x_position") or 0.0),
        )
    )
    return ordered


def _should_merge_paragraph_blocks(current: Dict[str, Any], next_block: Dict[str, Any]) -> bool:
    if current.get("type") != "paragraph" or next_block.get("type") != "paragraph":
        return False
    if current.get("region_type") in {"table_like", "figure_like"}:
        return False
    if next_block.get("region_type") in {"table_like", "figure_like"}:
        return False
    if int(current.get("column_id") or 0) != int(next_block.get("column_id") or 0):
        return False

    current_text = _normalize_outline_text(current.get("text", ""))
    next_text = _normalize_outline_text(next_block.get("text", ""))
    if not current_text or not next_text:
        return False
    if _CAPTION_START_RE.match(next_text) or _NOTE_BLOCK_RE.match(next_text):
        return False

    current_y = float(current.get("y_position") or 0.0)
    current_height = float(current.get("height") or 0.0)
    next_y = float(next_block.get("y_position") or 0.0)
    gap = next_y - (current_y + current_height)
    if gap < 0:
        gap = 0

    current_font = float(current.get("font_size") or 0.0)
    next_font = float(next_block.get("font_size") or 0.0)
    if abs(current_font - next_font) > 1.1:
        return False

    current_x = float(current.get("x_position") or 0.0)
    next_x = float(next_block.get("x_position") or 0.0)
    if abs(current_x - next_x) > max(18.0, min(float(current.get("page_width") or 0.0), float(next_block.get("page_width") or 0.0)) * 0.035):
        return False

    if gap > max(current_font * 1.7, 22.0):
        return False

    if _has_strong_sentence_end(current_text) and not _starts_as_continuation(next_text):
        return False

    return True


def _merge_paragraph_blocks(current: Dict[str, Any], next_block: Dict[str, Any]) -> Dict[str, Any]:
    merged_text = _join_hyphenated(current.get("text", ""), next_block.get("text", ""))
    if not merged_text:
        merged_text = f"{_normalize_outline_text(current.get('text', ''))} {_normalize_outline_text(next_block.get('text', ''))}".strip()
    merged = dict(current)
    merged["text"] = _repair_span_fragment_spaces(merged_text)
    current_bbox_end_x = float(current.get("x_position") or 0.0) + float(current.get("width") or 0.0)
    next_bbox_end_x = float(next_block.get("x_position") or 0.0) + float(next_block.get("width") or 0.0)
    merged["x_position"] = min(float(current.get("x_position") or 0.0), float(next_block.get("x_position") or 0.0))
    merged["width"] = max(current_bbox_end_x, next_bbox_end_x) - float(merged.get("x_position") or 0.0)
    merged["height"] = (
        max(
            float(current.get("y_position") or 0.0) + float(current.get("height") or 0.0),
            float(next_block.get("y_position") or 0.0) + float(next_block.get("height") or 0.0),
        )
        - float(current.get("y_position") or 0.0)
    )
    merged["font_size"] = max(float(current.get("font_size") or 0.0), float(next_block.get("font_size") or 0.0))
    merged["confidence"] = min(float(current.get("confidence") or 0.35), float(next_block.get("confidence") or 0.35))
    return merged


def _detect_tabular_block_indices(blocks: Sequence[Dict[str, Any]]) -> Set[int]:
    if not blocks:
        return set()

    grouped_rows: Dict[int, List[int]] = {}
    for index, block in enumerate(blocks):
        text = _normalize_outline_text(block.get("text", ""))
        x_position = block.get("x_position")
        y_position = block.get("y_position")
        if not text or x_position is None or y_position is None:
            continue
        row_key = int(round(float(y_position) / 6.0))
        grouped_rows.setdefault(row_key, []).append(index)

    table_indices: Set[int] = set()
    table_rows: List[List[int]] = []

    for row_indices in grouped_rows.values():
        if len(row_indices) < 2:
            continue
        sorted_indices = sorted(row_indices, key=lambda idx: float(blocks[idx].get("x_position") or 0.0))
        row_blocks = [blocks[idx] for idx in sorted_indices]
        first_x = float(row_blocks[0].get("x_position") or 0.0)
        last_x = float(row_blocks[-1].get("x_position") or 0.0)
        if last_x - first_x < 150:
            continue
        compact_cells = 0
        for block in row_blocks:
            text = _normalize_outline_text(block.get("text", ""))
            font_size = float(block.get("font_size") or 0.0)
            if len(text) <= 110 and font_size <= 10.5:
                compact_cells += 1
        if compact_cells >= 2:
            table_rows.append(sorted_indices)

    if len(table_rows) >= 2:
        min_y = min(float(blocks[idx].get("y_position") or 0.0) for row in table_rows for idx in row)
        max_y = max(float(blocks[idx].get("y_position") or 0.0) for row in table_rows for idx in row)
        anchor_columns = [
            float(blocks[idx].get("x_position") or 0.0)
            for row in table_rows
            for idx in row
        ]
        for row in table_rows:
            table_indices.update(row)
        for index, block in enumerate(blocks):
            text = _normalize_outline_text(block.get("text", ""))
            if not text:
                continue
            y_position = float(block.get("y_position") or 0.0)
            x_position = float(block.get("x_position") or 0.0)
            if y_position < min_y - 40 or y_position > max_y + 70:
                continue
            if _NOTE_BLOCK_RE.match(text) or _CAPTION_START_RE.match(text):
                table_indices.add(index)
                continue
            if any(abs(x_position - anchor) <= 28 for anchor in anchor_columns) and len(text) <= 220:
                table_indices.add(index)

    for index, block in enumerate(blocks[:-1]):
        text = _normalize_outline_text(block.get("text", ""))
        if not _CAPTION_START_RE.match(text):
            continue
        table_indices.add(index)
        next_block = blocks[index + 1]
        next_text = _normalize_outline_text(next_block.get("text", ""))
        current_y = float(block.get("y_position") or 0.0)
        next_y = float(next_block.get("y_position") or 0.0)
        if next_text and 0 <= next_y - current_y <= 36 and len(next_text) <= 140:
            table_indices.add(index + 1)

    return table_indices


def _count_heading_depth(text: str) -> Optional[int]:
    normalized = _normalize_outline_text(text)
    if not normalized:
        return None

    match = _HEADING_NUMBER_RE.match(normalized)
    if not match:
        return None

    prefix = match.group(1) or ""
    if not prefix:
        return None

    if re.fullmatch(r"(?:19|20)\d{2}", prefix):
        return None

    parts = prefix.split(".")
    if not all(part.isdigit() for part in parts):
        return None
    values = [int(part) for part in parts]
    if any(value <= 0 or value >= 100 for value in values):
        return None

    if "." in prefix:
        return min(prefix.count(".") + 1, 4)

    return 1


def _looks_like_heading(text: str) -> bool:
    normalized = _normalize_outline_text(text)
    if not normalized:
        return False
    if len(normalized) > 120:
        return False
    if normalized.endswith("."):
        return False
    words = normalized.split()
    if len(words) > 14:
        return False
    alpha_ratio = sum(1 for char in normalized if char.isalpha()) / max(len(normalized), 1)
    if alpha_ratio < 0.5:
        return False
    title_case_score = sum(
        1 for word in words if word[:1].isupper() or word.isupper() or word[:1].isdigit()
    )
    return title_case_score >= max(1, len(words) // 2)


def _classify_pdf_block(
    block_text: str,
    *,
    avg_font_size: float,
    is_bold: bool,
    y_position: float,
    page_height: float,
) -> Dict[str, Any]:
    normalized_text = _normalize_outline_text(block_text)
    text_len = len(normalized_text)
    numbered_depth = _count_heading_depth(normalized_text)

    block_type = "paragraph"
    level: Optional[int] = None
    confidence: float = 0.35

    if numbered_depth is not None and text_len <= 140:
        block_type = "subtitle" if numbered_depth > 1 else "title"
        level = min(numbered_depth, 4)
        confidence = 0.9 if is_bold else 0.78
    elif _BULLET_RE.match(normalized_text):
        block_type = "list_item"
        confidence = 0.55
    elif avg_font_size >= 16 and is_bold:
        block_type = "title"
        level = 1
        confidence = 0.96
    elif avg_font_size >= 14 and is_bold:
        block_type = "subtitle"
        level = 2
        confidence = 0.9
    elif avg_font_size >= 13 and is_bold:
        block_type = "subtitle"
        level = 3
        confidence = 0.84
    elif y_position < page_height * 0.15 and text_len <= 100 and avg_font_size >= 12.5 and (is_bold or text_len <= 70):
        block_type = "title"
        level = 1
        confidence = 0.8
    elif text_len <= 90 and is_bold and _looks_like_heading(normalized_text):
        block_type = "subtitle"
        level = 2
        confidence = 0.8
    elif text_len <= 80 and _looks_like_heading(normalized_text):
        block_type = "subtitle"
        level = 3
        confidence = 0.68

    approximate = block_type not in {"title", "subtitle"} or confidence < 0.75
    return {
        "type": block_type,
        "level": level,
        "confidence": confidence,
        "approximate": approximate,
    }


def extract_pdf_full_content(pdf_path: str) -> Dict[str, Any]:
    try:
        doc = fitz.open(pdf_path)
        pages = []
        toc_items = []

        for toc_row in doc.get_toc():
            if not isinstance(toc_row, (list, tuple)) or len(toc_row) < 3:
                continue
            level = int(toc_row[0] or 0)
            title = _normalize_outline_text(toc_row[1] or "")
            page_number = int(toc_row[2] or 0)
            if level <= 0 or not title or page_number <= 0:
                continue
            toc_items.append(
                {
                    "level": level,
                    "title": title,
                    "page_number": page_number,
                }
            )

        raw_pages = []

        for page_num in range(len(doc)):
            page = doc[page_num]
            text_dict = page.get_text("dict")
            blocks = text_dict.get("blocks", [])
            page_height = page.rect.height
            page_width = page.rect.width
            visual_regions = _collect_visual_regions(page, blocks)

            semantic_blocks = []
            for block in blocks:
                if block.get("type") != 0:
                    continue

                lines = block.get("lines", [])
                if not lines:
                    continue

                line_texts = []
                font_sizes = []
                is_bold = False

                for line in lines:
                    spans = line.get("spans", [])
                    if not spans:
                        continue
                    line_text = _build_line_text(spans)
                    if not line_text:
                        continue
                    line_texts.append(line_text)
                    for span in spans:
                        if not str(span.get("text") or "").strip():
                            continue
                        font_sizes.append(span.get("size", 12))
                        font_name = str(span.get("font") or "").lower()
                        if "bold" in font_name or "black" in font_name:
                            is_bold = True

                if not line_texts:
                    continue

                block_text = _merge_line_texts(line_texts)
                if len(block_text) < 2:
                    continue

                avg_font_size = sum(font_sizes) / len(font_sizes) if font_sizes else 12
                short_line_ratio = (
                    sum(1 for line_text in line_texts if len(_normalize_outline_text(line_text)) <= 42)
                    / max(len(line_texts), 1)
                )
                block_height = block.get("bbox", [0, 0, 0, 0])[3] - block.get("bbox", [0, 0, 0, 0])[1]
                y_position = block.get("bbox", [0, 0, 0, 0])[1]
                x_position = block.get("bbox", [0, 0, 0, 0])[0]
                block_width = block.get("bbox", [0, 0, 0, 0])[2] - block.get("bbox", [0, 0, 0, 0])[0]

                classification = _classify_pdf_block(
                    block_text,
                    avg_font_size=avg_font_size,
                    is_bold=is_bold,
                    y_position=y_position,
                    page_height=page_height,
                )
                block_type = classification["type"]
                level = classification["level"]

                semantic_blocks.append(
                    {
                        "type": block_type,
                        "text": block_text,
                        "level": level,
                        "font_size": avg_font_size,
                        "is_bold": is_bold,
                        "y_position": y_position,
                        "x_position": x_position,
                        "width": block_width,
                        "height": block_height,
                        "page_width": page_width,
                        "page_height": page_height,
                        "line_count": len(line_texts),
                        "short_line_ratio": short_line_ratio,
                        "confidence": classification["confidence"],
                        "approximate": classification["approximate"],
                    }
                )

            semantic_blocks = _apply_reading_order(semantic_blocks, page_width)
            figure_indices = _detect_figure_block_indices(semantic_blocks, visual_regions)
            raw_pages.append(
                {
                    "page_number": page_num + 1,
                    "page_width": page_width,
                    "page_height": page_height,
                    "figure_indices": figure_indices,
                    "blocks": semantic_blocks,
                }
            )

        repeat_counts: Dict[tuple[str, str], set[int]] = {}
        total_pages = len(raw_pages)
        repeat_threshold = max(2, int(total_pages * 0.33))

        for page in raw_pages:
            page_number = page["page_number"]
            page_height = page["page_height"]
            for block in page["blocks"]:
                text = _normalize_outline_text(block.get("text"))
                if not text:
                    continue
                y_position = float(block.get("y_position") or 0.0)
                zone = ""
                if y_position < page_height * 0.18:
                    zone = "top"
                elif y_position > page_height * 0.82:
                    zone = "bottom"
                if not zone:
                    continue
                key = (_canonical_block_key(text), zone)
                if key[0]:
                    repeat_counts.setdefault(key, set()).add(page_number)

        for page in raw_pages:
            merged_blocks = []
            index = 0
            semantic_blocks = page["blocks"]
            page_height = page["page_height"]
            tabular_indices = _detect_tabular_block_indices(semantic_blocks)
            figure_indices = set(page.get("figure_indices") or set())
            while index < len(semantic_blocks):
                current = semantic_blocks[index]
                text = _normalize_outline_text(current.get("text"))
                y_position = float(current.get("y_position") or 0.0)
                zone = ""
                if y_position < page_height * 0.18:
                    zone = "top"
                elif y_position > page_height * 0.82:
                    zone = "bottom"
                repeated_furniture = False
                if zone:
                    repeat_key = (_canonical_block_key(text), zone)
                    repeated_furniture = len(repeat_counts.get(repeat_key, set())) >= repeat_threshold
                if repeated_furniture:
                    index += 1
                    continue

                current_region_type = (
                    "figure_like"
                    if index in figure_indices
                    else "table_like"
                    if index in tabular_indices or _is_table_like_text(current["text"])
                    else "body"
                )
                current_with_region = dict(current)
                current_with_region["region_type"] = current_region_type

                if current_region_type == "figure_like":
                    index += 1
                    continue
                if current_region_type == "table_like" and _count_heading_depth(current.get("text", "")) is None:
                    index += 1
                    continue

                merge_index = index + 1
                while merge_index < len(semantic_blocks):
                    next_block = semantic_blocks[merge_index]
                    next_region_type = (
                        "figure_like"
                        if merge_index in figure_indices
                        else
                        "table_like"
                        if merge_index in tabular_indices or _is_table_like_text(next_block["text"])
                        else "body"
                    )
                    next_with_region = dict(next_block)
                    next_with_region["region_type"] = next_region_type
                    if not _should_merge_paragraph_blocks(current_with_region, next_with_region):
                        break
                    current_with_region = _merge_paragraph_blocks(current_with_region, next_with_region)
                    current_with_region["region_type"] = "table_like" if (
                        current_region_type == "table_like" or next_region_type == "table_like"
                    ) else "body"
                    merge_index += 1

                if merge_index > index + 1:
                    merged_blocks.append(
                        {
                            "type": current_with_region["type"],
                            "text": current_with_region["text"],
                            "font_size": current_with_region.get("font_size"),
                            "is_bold": current_with_region.get("is_bold"),
                            "y_position": current_with_region.get("y_position"),
                            "x_position": current_with_region.get("x_position"),
                            "width": current_with_region.get("width"),
                            "height": current_with_region.get("height"),
                            "page_width": current_with_region.get("page_width"),
                            "page_height": current_with_region.get("page_height"),
                            "column_id": current_with_region.get("column_id"),
                            "line_count": current_with_region.get("line_count"),
                            "confidence": current_with_region.get("confidence"),
                            "approximate": current_with_region.get("approximate", False),
                            "region_type": current_with_region.get("region_type"),
                        }
                    )
                    index = merge_index
                    continue

                clean_block = {
                    "type": current["type"],
                    "text": current["text"],
                    "font_size": current.get("font_size"),
                    "is_bold": current.get("is_bold"),
                    "y_position": current.get("y_position"),
                    "x_position": current.get("x_position"),
                    "width": current.get("width"),
                    "height": current.get("height"),
                    "page_width": current.get("page_width"),
                    "page_height": current.get("page_height"),
                    "column_id": current.get("column_id"),
                    "line_count": current.get("line_count"),
                    "confidence": current.get("confidence"),
                    "approximate": current.get("approximate", False),
                    "region_type": current_region_type,
                }
                if "level" in current:
                    clean_block["level"] = current["level"]
                merged_blocks.append(clean_block)
                index += 1

            pages.append({"page_number": page["page_number"], "blocks": merged_blocks})

        pages = _merge_page_boundary_paragraphs(pages)
        doc.close()
        return {
            "content_version": PDF_CONTENT_CACHE_VERSION,
            "pages": pages,
            "total_pages": len(pages),
            "toc": toc_items,
        }
    except Exception as exc:
        raise http_error(500, "PDF_EXTRACT_ERROR", f"Error extrayendo contenido: {exc}") from exc


def find_pdf_path_by_hash(pdf_hash: str) -> Optional[str]:
    normalized_hash = str(pdf_hash or "").strip()
    if not normalized_hash:
        return None

    with _pdf_path_index_lock:
        cached_path = _pdf_path_index.get(normalized_hash)
        if cached_path and os.path.exists(cached_path):
            return cached_path
        if cached_path:
            _pdf_path_index.pop(normalized_hash, None)
        already_scanned = _pdf_path_index_scanned

    if not already_scanned:
        _scan_pdf_paths()
        with _pdf_path_index_lock:
            cached_path = _pdf_path_index.get(normalized_hash)
            if cached_path and os.path.exists(cached_path):
                return cached_path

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
    from backend.services.pdf_content_cache_service import pdf_content_cache_service

    result = pdf_content_cache_service.get_or_build_content(source_hash)
    return {"source_hash": source_hash, "content": result.content, "cached": result.cached}

import re
from difflib import SequenceMatcher
from typing import Any, Dict, Tuple

from backend.core.config import BASE_COLORS


def rgb_to_hex(rgb: Tuple[int, int, int]) -> str:
    r, g, b = [max(0, min(255, int(value))) for value in rgb]
    return f"#{r:02X}{g:02X}{b:02X}"


def normalize_rgb(value: Any) -> Tuple[int, int, int]:
    try:
        r, g, b = value
        return (int(r), int(g), int(b))
    except Exception as exc:  # pragma: no cover
        raise ValueError(f"RGB inválido: {value}") from exc


def color_name_to_rgb(name: str) -> Tuple[int, int, int]:
    normalized = name.strip().lower()
    if normalized in BASE_COLORS:
        return BASE_COLORS[normalized]
    if re.fullmatch(r"#?[0-9a-fA-F]{6}", normalized):
        clean_hex = normalized.lstrip("#")
        return (
            int(clean_hex[0:2], 16),
            int(clean_hex[2:4], 16),
            int(clean_hex[4:6], 16),
        )
    return BASE_COLORS.get("negro", (0, 0, 0))


def generate_embedding_text(highlight: Dict[str, Any], context_window: int = 2) -> str:
    """
    Genera embedding_text extrayendo ±2 frases del contexto.
    """
    display_text = str(highlight.get("texto") or highlight.get("display_text") or "").strip()
    full_text = str(highlight.get("full_text") or display_text)

    if not full_text or len(full_text) < 50:
        return display_text

    cleaned = re.sub(r"^\s*\[?\d+\.?\d*\]?\s*|\s*\(\d+\)\s*|\s*\d+\.\s*", "", full_text)
    position = cleaned.lower().find(display_text.lower())

    if position == -1:
        result = cleaned[:600]
    else:
        sentences = re.split(r"(?<=[.!?])\s+", cleaned)
        target_idx = -1
        for index, sentence in enumerate(sentences):
            if display_text.lower() in sentence.lower():
                target_idx = index
                break

        if target_idx == -1:
            result = cleaned[:600]
        else:
            start_idx = max(0, target_idx - context_window)
            end_idx = min(len(sentences), target_idx + context_window + 1)
            result = " ".join(sentences[start_idx:end_idx])

    if len(result) > 600:
        truncated = result[:600]
        last_terminator = max(truncated.rfind("."), truncated.rfind("!"), truncated.rfind("?"))
        result = truncated[: last_terminator + 1] if last_terminator > 0 else truncated

    return re.sub(r"\s+", " ", result).strip()


def normalize_text_for_match(text: str) -> str:
    if not text:
        return text
    normalized = re.sub(r"-\s*\n\s*", "", text)
    normalized = re.sub(r"\s*\n\s*", " ", normalized)
    normalized = normalized.replace("–", "—")
    normalized = normalized.replace("’", "'").replace("‘", "'").replace("`", "'")
    normalized = re.sub(r"\s*—\s*", "—", normalized)
    normalized = re.sub(r"\s+([.,;:!?])", r"\1", normalized)
    normalized = re.sub(r"\s+\)", ")", normalized)
    normalized = re.sub(r"\(\s+", "(", normalized)
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()


def build_window_around_highlight(highlight: str, source_text: str, window: int = 10) -> str:
    if not source_text and highlight:
        return highlight
    if not highlight:
        return source_text

    words = source_text.split()
    highlight_words = highlight.split()
    highlight_len = len(highlight_words)
    if highlight_len == 0 or len(words) <= highlight_len:
        return source_text

    def normalize_token(token: str) -> str:
        return re.sub(r"^\W+|\W+$", "", token).lower()

    normalized_words = [normalize_token(word) for word in words]
    normalized_highlight = [normalize_token(word) for word in highlight_words]

    match_idx = None
    for index in range(len(words) - highlight_len + 1):
        if normalized_words[index : index + highlight_len] == normalized_highlight:
            match_idx = index
            break

    if match_idx is None:
        target = " ".join(normalized_highlight)
        best_score = -1.0
        best_idx = None
        for index in range(len(words) - highlight_len + 1):
            candidate = " ".join(normalized_words[index : index + highlight_len])
            score = SequenceMatcher(None, target, candidate).ratio()
            if score > best_score:
                best_score = score
                best_idx = index
        if best_idx is None or best_score < 0.8:
            return source_text
        match_idx = best_idx

    start = max(0, match_idx - window)
    end = min(len(words), match_idx + highlight_len + window)
    return " ".join(words[start:end])


def trim_embedded_context(highlight: str, embedded: str, window: int = 10) -> str:
    if not embedded:
        return highlight
    if not highlight:
        return embedded

    words = embedded.split()
    highlight_words = highlight.split()
    highlight_len = len(highlight_words)
    if highlight_len == 0 or len(words) <= highlight_len:
        return embedded

    def normalize_word(word: str) -> str:
        return re.sub(r"[\"'“”‘’()]", "", word).lower()

    low_words = [normalize_word(word) for word in words]
    low_highlight = [normalize_word(word) for word in highlight_words]

    match_idx = None
    for index in range(len(words) - highlight_len + 1):
        if low_words[index : index + highlight_len] == low_highlight:
            match_idx = index
            break

    if match_idx is None:
        best_score = -1.0
        best_idx = None
        target = " ".join(low_highlight)
        for index in range(len(words) - highlight_len + 1):
            candidate = " ".join(low_words[index : index + highlight_len])
            score = SequenceMatcher(None, target, candidate).ratio()
            if score > best_score:
                best_score = score
                best_idx = index
        if best_idx is None or best_score < 0.8:
            return embedded
        match_idx = best_idx

    start = max(0, match_idx - window)
    end = min(len(words), match_idx + highlight_len + window)
    return " ".join(words[start:end])


def _normalize_embedded_text_display(text: str) -> str:
    if not text:
        return text
    normalized = re.sub(r"-\s*\n\s*", "", text)
    normalized = re.sub(r"\s*\n\s*", " ", normalized)
    normalized = normalized.replace("–", "—")
    normalized = re.sub(r"\s*—\s*", "—", normalized)
    normalized = re.sub(r"\s+([.,;:!?])", r"\1", normalized)
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()


def _reconcile_embed_with_highlight(highlighted: str, embedded: str) -> str:
    if not highlighted:
        return embedded
    if not embedded:
        return highlighted
    if highlighted.lower() in embedded.lower():
        return embedded

    lowered_highlight = highlighted.lower()
    lowered_embedded = embedded.lower()
    highlight_len = len(lowered_highlight)
    best_score = -1.0
    best_slice = None

    for window_size in [highlight_len, min(len(lowered_embedded), int(highlight_len * 1.3) if highlight_len > 0 else highlight_len)]:
        if window_size <= 0 or window_size > len(lowered_embedded):
            continue
        for index in range(0, len(lowered_embedded) - window_size + 1):
            candidate = lowered_embedded[index : index + window_size]
            score = SequenceMatcher(None, lowered_highlight, candidate).ratio()
            if score > best_score:
                best_score = score
                best_slice = (index, window_size)

    if best_slice and best_score >= 0.8:
        start, window_size = best_slice
        return embedded[:start] + highlighted + embedded[start + window_size :]

    return f"{highlighted} {embedded}"


def normalize_highlight_for_api(highlight: Dict[str, Any]) -> Dict[str, Any]:
    highlighted_raw = str(
        highlight.get("text") or highlight.get("display_text") or highlight.get("highlighted_text") or ""
    ).strip()
    highlighted = _normalize_embedded_text_display(highlighted_raw)

    candidates = [
        str(highlight.get("full_text") or "").strip(),
        str(highlight.get("contexto") or "").strip(),
        str(highlight.get("embedding_text") or "").strip(),
        str(highlight.get("embedded_text") or "").strip(),
    ]
    base_context = max(candidates, key=len)
    embedded_raw = build_window_around_highlight(highlighted, base_context, window=10) if base_context else highlighted
    embedded_clean = _normalize_embedded_text_display(embedded_raw)
    embedded_reconciled = _reconcile_embed_with_highlight(highlighted, embedded_clean)
    embedded = _normalize_embedded_text_display(trim_embedded_context(highlighted, embedded_reconciled))

    color_name = str(highlight.get("color") or "").strip()
    color_hex = None
    if color_name:
        try:
            color_hex = rgb_to_hex(color_name_to_rgb(color_name))
        except Exception:
            color_hex = None

    return {
        "id": str(highlight.get("id") or ""),
        "highlighted_text": highlighted,
        "embedded_text": embedded,
        "color": color_name,
        "color_hex": color_hex,
        "source": str(highlight.get("article") or highlight.get("source") or "").strip(),
        "page": highlight.get("page"),
        "line_start": highlight.get("line_start"),
        "line_end": highlight.get("line_end"),
        "position_confidence": highlight.get("position_confidence"),
        "is_paragraph_start": highlight.get("is_paragraph_start", False),
        "paragraph": highlight.get("paragraph"),
        "upload_date": highlight.get("upload_date"),
        "pdf_hash": highlight.get("pdf_hash"),
        # Zotero-specific fields
        "zotero_item_key": highlight.get("zotero_item_key"),
        "zotero_attachment_key": highlight.get("zotero_attachment_key"),
    }

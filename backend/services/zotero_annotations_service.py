"""
Service to convert Zotero annotations to app highlights format.

Zotero stores annotations in its own database, not embedded in PDFs.
This service fetches annotations via the Zotero API and converts them
to the app's highlight format.
"""

import logging
from typing import Any, Dict, List, Optional

from backend.services.zotero_api import ZoteroApiClient


logger = logging.getLogger(__name__)

# Zotero annotation colors mapping (RGB to app color names)
ZOTERO_COLOR_MAP = {
    (255, 212, 0): "Interesante",  # Yellow
    (95, 178, 54): "Término clave",  # Green
    (255, 102, 102): "Buscar",  # Red
    (0, 0, 255): "Ejemplo",  # Blue
    (255, 165, 0): "Naranja",  # Orange
    (128, 0, 128): "Púrpura",  # Purple
    (0, 255, 255): "Cian",  # Cyan
    (255, 192, 203): "Rosa",  # Pink
}

# Default color hex values for app
COLOR_HEX_MAP = {
    "Interesante": "#FFD400",
    "Término clave": "#5FB236",
    "Buscar": "#FF6666",
    "Ejemplo": "#0000FF",
    "Naranja": "#FFA500",
    "Púrpura": "#800080",
    "Cian": "#00FFFF",
    "Rosa": "#FFC0CB",
}


def _zotero_color_to_app_color(rgb_color: str) -> Dict[str, str]:
    """
    Convert Zotero color format to app color format.
    
    Zotero returns colors as "#RRGGBB" or "rgb(r,g,b)" format.
    """
    try:
        # Handle hex format: "#RRGGBB"
        if rgb_color.startswith("#"):
            hex_color = rgb_color[1:].upper()
            r = int(hex_color[0:2], 16)
            g = int(hex_color[2:4], 16)
            b = int(hex_color[4:6], 16)
            rgb_tuple = (r, g, b)
        # Handle rgb format: "rgb(r,g,b)"
        elif rgb_color.startswith("rgb("):
            parts = rgb_color[4:-1].split(",")
            r, g, b = int(parts[0]), int(parts[1]), int(parts[2])
            rgb_tuple = (r, g, b)
        else:
            return {"color": "Interesante", "color_hex": "#FFD400"}
        
        # Find closest color match
        for known_rgb, color_name in ZOTERO_COLOR_MAP.items():
            # Simple Euclidean distance for color matching
            distance = sum((a - b) ** 2 for a, b in zip(rgb_tuple, known_rgb))
            if distance < 5000:  # Threshold for color matching
                return {
                    "color": color_name,
                    "color_hex": COLOR_HEX_MAP.get(color_name, "#FFD400"),
                }
        
        # Default to yellow if no match
        return {"color": "Interesante", "color_hex": "#FFD400"}
    except Exception as e:
        logger.warning("[zotero_annotations] Error parsing color %s: %s", rgb_color, e)
        return {"color": "Interesante", "color_hex": "#FFD400"}


def _extract_text_from_annotation(annotation_data: Dict[str, Any]) -> str:
    """Extract highlighted text from Zotero annotation."""
    # Zotero stores the actual highlighted text in 'text' field for highlights
    text = str(annotation_data.get("text") or "").strip()
    if text:
        return text
    
    # For notes attached to highlights, use the comment
    comment = str(annotation_data.get("annotationComment") or "").strip()
    if comment:
        return comment
    
    # Fallback to annotation text
    return str(annotation_data.get("annotationText") or "").strip()


def _get_page_number(annotation_data: Dict[str, Any]) -> Optional[int]:
    """Extract page number from Zotero annotation."""
    # Zotero stores page info in annotationPageLabel or page
    page_label = str(annotation_data.get("annotationPageLabel") or "").strip()
    if page_label and page_label.isdigit():
        return int(page_label)
    
    page = str(annotation_data.get("page") or "").strip()
    if page and page.isdigit():
        return int(page)
    
    return None


def convert_zotero_annotations_to_highlights(
    annotations: List[Dict[str, Any]],
    pdf_hash: Optional[str],
    source_name: str,
    zotero_item_key: str,
    zotero_attachment_key: str,
    stable_id_prefix: str,
) -> List[Dict[str, Any]]:
    """
    Convert Zotero annotations to app highlight format.
    
    Args:
        annotations: List of annotation objects from Zotero API
        pdf_hash: Hash of the processed PDF if materialized locally
        source_name: Display name of the source
        zotero_item_key: Zotero item key
        zotero_attachment_key: Zotero attachment key
        stable_id_prefix: Prefix for generating unique IDs
    
    Returns:
        List of highlights in app format
    """
    highlights = []
    
    for i, annotation in enumerate(annotations):
        data = annotation.get("data", {})
        
        # Skip non-highlight annotations (e.g., free text notes)
        annotation_type = str(data.get("annotationType") or "").strip().lower()
        if annotation_type not in ("highlight", "underline", "strikeout"):
            continue
        
        text = _extract_text_from_annotation(data)
        if not text:
            continue
        
        color_info = _zotero_color_to_app_color(
            str(data.get("annotationColor") or "#FFD400")
        )
        
        page_number = _get_page_number(data)
        
        # Generate unique ID
        highlight_id = f"{stable_id_prefix}-zotero-{i + 1}"
        
        highlight = {
            "id": highlight_id,
            "highlighted_text": text,
            "embedded_text": text,  # Zotero doesn't provide surrounding context
            "color": color_info["color"],
            "color_hex": color_info["color_hex"],
            "source": source_name,
            "article": source_name,
            "pdf_hash": pdf_hash,
            "page": page_number,
            "line_start": None,  # Zotero doesn't provide line numbers
            "line_end": None,
            "position_confidence": "annotation",  # Mark as from Zotero annotation
            "is_paragraph_start": False,
            "paragraph": 1,
            "zotero_item_key": zotero_item_key,
            "zotero_attachment_key": zotero_attachment_key,
            "cluster_id": None,
            "cluster_name": None,
            "cluster_color": None,
            "highlight_parts": [],
        }
        
        highlights.append(highlight)
    
    return highlights

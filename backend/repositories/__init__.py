"""Backend repositories."""

from backend.repositories.json_storage import JsonStorage
from backend.repositories.supabase_repository import (
    get_highlights,
    get_source_by_hash,
    insert_highlights,
    insert_source,
    update_highlight_color_label,
)

__all__ = [
    "JsonStorage",
    "get_highlights",
    "get_source_by_hash",
    "insert_highlights",
    "insert_source",
    "update_highlight_color_label",
]

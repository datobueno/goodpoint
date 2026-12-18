"""Backend repositories."""

from backend.repositories.json_storage import JsonStorage
from backend.repositories.supabase_repository import (
    get_highlights,
    get_source_by_hash,
    insert_highlights,
    insert_source,
    update_highlight_color_label,
)
from backend.repositories.source_metadata_repository import (
    get_source_metadata_job,
    get_source_metadata_record,
    list_source_metadata_records,
    upsert_source_metadata_job,
    upsert_source_metadata_record,
)

__all__ = [
    "JsonStorage",
    "get_highlights",
    "get_source_by_hash",
    "get_source_metadata_job",
    "get_source_metadata_record",
    "insert_highlights",
    "insert_source",
    "list_source_metadata_records",
    "upsert_source_metadata_job",
    "upsert_source_metadata_record",
    "update_highlight_color_label",
]

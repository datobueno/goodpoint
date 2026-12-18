"""Backend services."""

from backend.services.arxiv_service import (
    ArxivPaperData,
    ArxivService,
    ArxivServiceError,
    ArxivTimeoutError,
    arxiv_service,
)
from backend.services.clustering_service import ClusteringService
from backend.services.embedding_service import EmbeddingService, get_embedding_service
from backend.services.highlight_service import HighlightService
from backend.services.highlight_normalization import color_name_to_rgb, normalize_highlight_for_api, rgb_to_hex
from backend.services.highlight_store import load_api_highlights, load_highlights_store, save_highlights_store
from backend.services.pdf_processor import PdfProcessorService
from backend.services.phi4_service import phi4_service
from backend.services.search_service import SearchService
from backend.services.source_metadata_service import SourceMetadataService, source_metadata_service
from backend.services.supabase_client import get_supabase

__all__ = [
    "ArxivPaperData",
    "ArxivService",
    "ArxivServiceError",
    "ArxivTimeoutError",
    "ClusteringService",
    "EmbeddingService",
    "HighlightService",
    "PdfProcessorService",
    "SearchService",
    "SourceMetadataService",
    "arxiv_service",
    "color_name_to_rgb",
    "get_embedding_service",
    "get_supabase",
    "load_api_highlights",
    "load_highlights_store",
    "normalize_highlight_for_api",
    "phi4_service",
    "rgb_to_hex",
    "save_highlights_store",
    "source_metadata_service",
]

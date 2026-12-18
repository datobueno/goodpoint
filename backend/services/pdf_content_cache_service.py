from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from backend.core.errors import http_error
from backend.services.pdf_content import (
    extract_pdf_full_content,
    find_pdf_path_by_hash,
    load_pdf_content_cache,
    save_pdf_content_cache,
)


@dataclass(frozen=True)
class PdfContentLoadResult:
    content: Dict[str, Any]
    cached: bool


class PdfContentCacheService:
    def get_cached_content(self, pdf_hash: str) -> Optional[Dict[str, Any]]:
        normalized_hash = str(pdf_hash or "").strip()
        if not normalized_hash:
            return None
        return load_pdf_content_cache(normalized_hash)

    def get_or_build_content(
        self,
        pdf_hash: str,
        *,
        pdf_path: Optional[str] = None,
    ) -> PdfContentLoadResult:
        normalized_hash = str(pdf_hash or "").strip()
        if not normalized_hash:
            raise http_error(400, "INVALID_PDF_HASH", "pdf_hash is required.")

        cached_content = load_pdf_content_cache(normalized_hash)
        if cached_content is not None:
            return PdfContentLoadResult(content=cached_content, cached=True)

        resolved_pdf_path = str(pdf_path or "").strip() or find_pdf_path_by_hash(normalized_hash)
        if not resolved_pdf_path:
            raise http_error(404, "PDF_NOT_FOUND", f"PDF no encontrado para hash: {normalized_hash}")

        content = extract_pdf_full_content(resolved_pdf_path)
        save_pdf_content_cache(normalized_hash, content)
        return PdfContentLoadResult(content=content, cached=False)

    def prime_content(
        self,
        pdf_hash: str,
        *,
        pdf_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self.get_or_build_content(pdf_hash, pdf_path=pdf_path).content


pdf_content_cache_service = PdfContentCacheService()

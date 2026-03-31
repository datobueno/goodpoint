import logging

from fastapi import APIRouter

from backend.core.errors import http_error
from backend.repositories import workspace_state
from backend.schemas.api import ArxivPaper, ArxivRequest, ArxivResponse
from backend.services.arxiv_service import arxiv_service, ArxivServiceError, ArxivTimeoutError
from backend.services.highlight_store import load_highlights_from_json
from backend.services.phi4_service import phi4_service


logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/api/arxiv/related-articles", response_model=ArxivResponse)
async def get_arxiv_related_articles(request: ArxivRequest):
    """
    Busca artículos relacionados en arXiv basándose en textos de highlights.

    Usa Phi-4 para generar una query optimizada a partir de los textos,
    luego consulta la API de arXiv y retorna máx 5 papers.

    Soporta caching de 24 horas para reducir llamadas a arXiv.
    """
    texts = request.texts or []
    cluster_id = request.cluster_id

    if cluster_id and not texts:
        try:
            all_highlights = load_highlights_from_json(workspace_state.GENERATED_JSON_PATH)
            cluster_highlights = [
                highlight
                for highlight in all_highlights
                if highlight.get("cluster_id") == cluster_id
            ]
            texts = [
                highlight.get("highlighted_text") or highlight.get("embedded_text", "")
                for highlight in cluster_highlights
                if highlight.get("highlighted_text") or highlight.get("embedded_text")
            ]
        except Exception as exc:
            logger.warning("[arXiv] Error loading cluster highlights: %s", exc)
            texts = []

    if not texts:
        raise http_error(400, "NO_TEXTS", "Se requiere al menos un texto o cluster_id válido")

    texts = texts[:10]

    try:
        search_query = phi4_service.generate_search_query(texts)

        if not search_query:
            raise http_error(500, "QUERY_GENERATION_FAILED", "No se pudo generar la query de búsqueda")

        papers = arxiv_service.query_arxiv(search_query, max_results=5)
        cached = arxiv_service._load_from_cache(search_query) is not None

        return ArxivResponse(
            papers=[
                ArxivPaper(
                    title=paper.title,
                    abstract=paper.abstract,
                    authors=paper.authors,
                    keywords=paper.keywords,
                    url=paper.url,
                )
                for paper in papers
            ],
            query_used=search_query,
            cached=cached,
        )

    except ArxivTimeoutError as exc:
        raise http_error(408, "ARXIV_TIMEOUT", str(exc)) from exc
    except ArxivServiceError as exc:
        raise http_error(502, "ARXIV_SERVICE_ERROR", str(exc)) from exc
    except Exception as exc:
        logger.exception("[arXiv] Unexpected error")
        raise http_error(500, "ARXIV_ERROR", f"Error buscando artículos relacionados: {exc}") from exc

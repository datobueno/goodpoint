"""
arXiv Service - Consulta la API de arXiv para buscar papers académicos
PRD-0905: arXiv Related Articles
"""
import socket
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from typing import List, Dict, Any, Optional
import hashlib
import json
import os
import time
import logging
from datetime import datetime, timedelta
from dataclasses import dataclass

from backend.core.paths import GENERATED_DIR

logger = logging.getLogger(__name__)

# arXiv API base URL
ARXIV_API_URL = "http://export.arxiv.org/api/query"
ARXIV_REQUEST_TIMEOUT_SECONDS = 45
ARXIV_MAX_RETRIES = 2
ARXIV_RETRY_DELAY_SECONDS = 2
ARXIV_RATE_LIMIT_SECONDS = 3
ARXIV_USER_AGENT = "highlights-clean/1.0 (arxiv integration)"

# Cache directory
CACHE_DIR = str(GENERATED_DIR / "arxiv_cache")
CACHE_TTL_HOURS = 24


@dataclass
class ArxivPaperData:
    """Datos de un paper de arXiv"""
    title: str
    abstract: str
    authors: List[str]
    keywords: List[str]  # Categorías de arXiv
    url: str


class ArxivServiceError(Exception):
    """Base exception for arXiv service failures."""


class ArxivTimeoutError(ArxivServiceError):
    """Raised when arXiv does not respond before the timeout."""


class ArxivService:
    """Servicio para buscar papers en arXiv"""
    
    def __init__(self):
        self.api_url = ARXIV_API_URL
        self._ensure_cache_dir()
        
    def _ensure_cache_dir(self):
        """Crea el directorio de cache si no existe"""
        os.makedirs(CACHE_DIR, exist_ok=True)
        
    def _get_cache_key(self, query: str) -> str:
        """Genera una clave de cache basada en el hash del query"""
        return hashlib.md5(query.encode()).hexdigest()
        
    def _get_cache_path(self, cache_key: str) -> str:
        """Retorna la ruta del archivo de cache"""
        return os.path.join(CACHE_DIR, f"{cache_key}.json")
        
    def _load_from_cache(self, query: str) -> Optional[List[Dict]]:
        """Intenta cargar resultados desde cache"""
        cache_key = self._get_cache_key(query)
        cache_path = self._get_cache_path(cache_key)
        
        if not os.path.exists(cache_path):
            return None
            
        try:
            with open(cache_path, 'r', encoding='utf-8') as f:
                cached = json.load(f)
                
            # Verificar TTL
            cached_time = datetime.fromisoformat(cached.get('timestamp', '2000-01-01'))
            if datetime.now() - cached_time > timedelta(hours=CACHE_TTL_HOURS):
                logger.info(f"[arXiv] Cache expired for query: {query[:50]}...")
                return None
                
            logger.info(f"[arXiv] Cache hit for query: {query[:50]}...")
            return cached.get('papers', [])
            
        except Exception as e:
            logger.warning(f"[arXiv] Cache read error: {e}")
            return None
            
    def _save_to_cache(self, query: str, papers: List[Dict]):
        """Guarda resultados en cache"""
        cache_key = self._get_cache_key(query)
        cache_path = self._get_cache_path(cache_key)
        
        try:
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'timestamp': datetime.now().isoformat(),
                    'query': query,
                    'papers': papers
                }, f, ensure_ascii=False, indent=2)
            logger.info(f"[arXiv] Cached results for query: {query[:50]}...")
        except Exception as e:
            logger.warning(f"[arXiv] Cache write error: {e}")
    
    def query_arxiv(self, search_query: str, max_results: int = 5) -> List[ArxivPaperData]:
        """
        Busca papers en arXiv.
        
        Args:
            search_query: Query de búsqueda (keywords)
            max_results: Número máximo de resultados (default 5)
            
        Returns:
            Lista de ArxivPaperData con los papers encontrados
        """
        if not search_query or not search_query.strip():
            return []
            
        # Intentar cargar desde cache
        cached = self._load_from_cache(search_query)
        if cached is not None:
            return [ArxivPaperData(**p) for p in cached]
            
        # Construir URL de búsqueda
        params = {
            'search_query': f'all:{search_query}',
            'start': 0,
            'max_results': max_results,
            'sortBy': 'relevance',
            'sortOrder': 'descending'
        }
        
        url = f"{self.api_url}?{urllib.parse.urlencode(params)}"
        logger.info(f"[arXiv] Querying: {url}")

        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": ARXIV_USER_AGENT,
                "Accept": "application/atom+xml"
            }
        )

        last_error: Optional[Exception] = None

        for attempt in range(1, ARXIV_MAX_RETRIES + 1):
            try:
                # Rate limiting: esperar antes de cada request (requerido por arXiv)
                time.sleep(ARXIV_RATE_LIMIT_SECONDS)

                with urllib.request.urlopen(
                    request,
                    timeout=ARXIV_REQUEST_TIMEOUT_SECONDS
                ) as response:
                    xml_data = response.read().decode('utf-8')

                papers = self._parse_response(xml_data)

                # Guardar en cache
                papers_dict = [
                    {
                        'title': p.title,
                        'abstract': p.abstract,
                        'authors': p.authors,
                        'keywords': p.keywords,
                        'url': p.url
                    }
                    for p in papers
                ]
                self._save_to_cache(search_query, papers_dict)

                return papers

            except urllib.error.HTTPError as e:
                logger.error(f"[arXiv] HTTP error {e.code}: {e.reason}")
                raise ArxivServiceError(
                    "arXiv devolvio un error temporal. Intenta de nuevo en unos segundos."
                ) from e
            except urllib.error.URLError as e:
                last_error = e
                if self._is_timeout_error(e):
                    logger.warning(
                        f"[arXiv] Timeout on attempt {attempt}/{ARXIV_MAX_RETRIES}: {e}"
                    )
                    if attempt < ARXIV_MAX_RETRIES:
                        time.sleep(ARXIV_RETRY_DELAY_SECONDS)
                        continue
                    raise ArxivTimeoutError(
                        "arXiv tardo demasiado en responder. Intenta de nuevo en unos segundos."
                    ) from e

                logger.error(f"[arXiv] Network error: {e}")
                raise ArxivServiceError(
                    "No se pudo conectar con arXiv en este momento."
                ) from e
            except (TimeoutError, socket.timeout) as e:
                last_error = e
                logger.warning(
                    f"[arXiv] Read timeout on attempt {attempt}/{ARXIV_MAX_RETRIES}: {e}"
                )
                if attempt < ARXIV_MAX_RETRIES:
                    time.sleep(ARXIV_RETRY_DELAY_SECONDS)
                    continue
                raise ArxivTimeoutError(
                    "arXiv tardo demasiado en responder. Intenta de nuevo en unos segundos."
                ) from e
            except Exception as e:
                logger.error(f"[arXiv] Error: {e}")
                raise ArxivServiceError("Error consultando arXiv.") from e

        if last_error is not None:
            raise ArxivServiceError("Error consultando arXiv.") from last_error

        raise ArxivServiceError("Error consultando arXiv.")

    def _is_timeout_error(self, error: urllib.error.URLError) -> bool:
        """Detecta timeouts envueltos por urllib."""
        reason = getattr(error, 'reason', None)
        if isinstance(reason, (TimeoutError, socket.timeout)):
            return True
        return isinstance(error, TimeoutError)
            
    def _parse_response(self, xml_data: str) -> List[ArxivPaperData]:
        """Parsea la respuesta XML de arXiv"""
        papers = []
        
        # Namespaces de arXiv
        namespaces = {
            'atom': 'http://www.w3.org/2005/Atom',
            'arxiv': 'http://arxiv.org/schemas/atom'
        }
        
        try:
            root = ET.fromstring(xml_data)
            
            for entry in root.findall('atom:entry', namespaces):
                # Título
                title_elem = entry.find('atom:title', namespaces)
                title = title_elem.text.strip().replace('\n', ' ') if title_elem is not None else "No title"
                
                # Abstract
                summary_elem = entry.find('atom:summary', namespaces)
                abstract = summary_elem.text.strip().replace('\n', ' ') if summary_elem is not None else ""
                
                # Autores
                authors = []
                for author in entry.findall('atom:author', namespaces):
                    name_elem = author.find('atom:name', namespaces)
                    if name_elem is not None:
                        authors.append(name_elem.text.strip())
                        
                # Categorías (keywords)
                keywords = []
                for category in entry.findall('atom:category', namespaces):
                    term = category.get('term')
                    if term:
                        keywords.append(term)
                        
                # URL (preferir abs link)
                url = ""
                for link in entry.findall('atom:link', namespaces):
                    if link.get('type') == 'text/html':
                        url = link.get('href', '')
                        break
                    elif link.get('rel') == 'alternate':
                        url = link.get('href', '')
                        
                if not url:
                    # Fallback: construir URL desde id
                    id_elem = entry.find('atom:id', namespaces)
                    if id_elem is not None:
                        arxiv_id = id_elem.text.split('/')[-1]
                        url = f"https://arxiv.org/abs/{arxiv_id}"
                
                papers.append(ArxivPaperData(
                    title=title,
                    abstract=abstract,
                    authors=authors[:5],  # Limitar a 5 autores
                    keywords=keywords[:5],  # Limitar a 5 categorías
                    url=url
                ))
                
        except ET.ParseError as e:
            logger.error(f"[arXiv] XML parse error: {e}")
            
        return papers
        
    def get_cache_key_for_cluster(self, cluster_id: str) -> str:
        """Genera una clave de cache para búsquedas por cluster"""
        return f"cluster_{cluster_id}"


# Singleton instance
arxiv_service = ArxivService()

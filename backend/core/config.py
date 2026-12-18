import os
from typing import Any, Dict, Tuple

from backend.core.paths import GENERATED_DIR


APP_TITLE = "Highlights API - PDF Processing & Semantic Search"
APP_DESCRIPTION = """
## 🎯 API para procesamiento de PDFs con highlights y búsqueda semántica

Esta API permite:
* 📄 **Procesar PDFs** y extraer highlights de colores
* 🎨 **Gestionar highlights** con colores personalizados
* 🔍 **Búsqueda semántica** usando embeddings BGE-M3
* 📁 **Organizar en clusters** y espacios temáticos
* 🧠 **Clustering automático** con agrupación semántica

### Colores soportados
* `interesante` (amarillo #FFD400)
* `término clave` (verde #5FB236)
* `buscar` (rojo #FF6666)
* `ejemplo` (azul #0000FF)
* `naranja` (#FFA500)
* `púrpura` (#800080)
* Y más...

### Flujo típico
1. POST /api/process-pdfs - Subir y procesar PDFs
2. GET /api/highlights - Obtener todos los highlights
3. POST /api/clusters - Crear agrupaciones semánticas
4. GET /api/highlights/search - Buscar por similitud
"""
APP_VERSION = "2.0.0"
APP_LICENSE_NAME = "AGPL-3.0-or-later"

MAX_FILES = 10
MAX_SIZE_BYTES = 25 * 1024 * 1024
COLOR_TOLERANCE = 25
DEFAULT_TOP_K = 100
DEFAULT_THRESHOLD_EMBED = 0.5
DEFAULT_THRESHOLD_FALLBACK = 0.4
BLOCKS_RETRIEVAL_TOP_K = 40
BLOCKS_FINAL_TOP_K = 5
BLOCKS_RERANK_MIN_SCORE_RAW = 0.0
MAX_TERM_SENTENCE_LEN = 512
DEFAULT_THRESHOLD_DEFINITIONS = 0.5
DEFAULT_TOP_K_DEFINITIONS = 5
DEFAULT_TOP_K_EXAMPLES = 5
DEFAULT_THRESHOLD_EXAMPLES = 0.5
SEMANTIC_SEARCH_CHUNKING_VERSION = "v1"
SEMANTIC_SEARCH_WINDOWING_VERSION = "v1"
SEMANTIC_SOURCE_SUMMARY_VERSION = "v1"
SEMANTIC_SOURCE_EXPANSION_VERSION = "v1"
SEMANTIC_SEARCH_EMBEDDING_MODEL = "intfloat/multilingual-e5-large"
SEMANTIC_SEARCH_EMBEDDING_DIMENSION = 1024
SEMANTIC_SEARCH_DEFAULT_TOP_K = 10
SEMANTIC_SEARCH_MAX_TOP_K = 50
SEMANTIC_SEARCH_DEFAULT_MIN_QUERY_CHARS = 3
SEMANTIC_SEARCH_DEFAULT_OVERLAP_RATIO = 0.15
SEMANTIC_SEARCH_DEFAULT_CHUNK_TARGET_TOKENS = 500
SEMANTIC_SEARCH_DEFAULT_CHUNK_MIN_TOKENS = 300
SEMANTIC_SEARCH_DEFAULT_CHUNK_MAX_TOKENS = 800
SEMANTIC_SEARCH_DEFAULT_HNSW_M = 16
SEMANTIC_SEARCH_DEFAULT_HNSW_EF_CONSTRUCTION = 200
SEMANTIC_SEARCH_DEFAULT_HNSW_EF_SEARCH = 64
SEMANTIC_SEARCH_LOW_CONFIDENCE_SCORE = 0.45
SEMANTIC_SEARCH_LOW_CONFIDENCE_GAP = 0.03
SEMANTIC_SEARCH_FILTER_RETRIEVAL_MULTIPLIER = 10
SEMANTIC_SEARCH_FILTER_RETRIEVAL_FLOOR = 100
SEMANTIC_SEARCH_FILTER_RETRIEVAL_CEILING = 1000
SEMANTIC_SEARCH_EMBED_BATCH_SIZE = int(os.environ.get("SEMANTIC_EMBED_BATCH_SIZE", "8"))
SEMANTIC_SEARCH_DEFAULT_INCLUDE_FULL_CHUNK = False
SEMANTIC_SEARCH_DEFAULT_EXCERPT_MODE = "query_aware"
SEMANTIC_SEARCH_DEFAULT_EXCERPT_COUNT = 2
SEMANTIC_SEARCH_DEFAULT_EXCERPT_MAX_CHARS = 500
SEMANTIC_SEARCH_EXCERPT_SENTENCES_PER_WINDOW = 2
SEMANTIC_SEARCH_EXCERPT_OVERLAP_SENTENCES = 1
SEMANTIC_SEARCH_DENSE_RETRIEVAL_TOP_K = 30
SEMANTIC_SEARCH_LEXICAL_RETRIEVAL_TOP_K = 30
SEMANTIC_SEARCH_FUSED_CANDIDATE_TOP_K = 40
SEMANTIC_SEARCH_MAX_CHUNKS_TO_SCORE = 20
SEMANTIC_SEARCH_MAX_WINDOWS_PER_CHUNK = 3
SEMANTIC_SEARCH_RRF_K = 60

GENERATED_EXCEL_PATH = str(GENERATED_DIR / "resumen_highlights.xlsx")
KEYTERMS_STATE_PATH = str(GENERATED_DIR / "keyterms_state.json")

COLOR_ALIASES = {
    "interesante": {"interesante", "amarillo"},
    "amarillo": {"interesante", "amarillo"},
    "ejemplo": {"ejemplo", "gris"},
    "gris": {"ejemplo", "gris"},
}

BASE_COLORS: Dict[str, Tuple[int, int, int]] = {
    "interesante": (255, 212, 0),
    "buscar": (255, 102, 102),
    "término clave": (95, 178, 54),
    "termino clave": (95, 178, 54),
    "ejemplo": (0, 0, 255),
    "naranja": (255, 165, 0),
    "púrpura": (128, 0, 128),
    "purpura": (128, 0, 128),
    "cian": (0, 255, 255),
    "rosa": (255, 192, 203),
    "negro": (0, 0, 0),
    "blanco": (255, 255, 255),
    "gris": (128, 128, 128),
}


def build_cors_kwargs() -> Dict[str, Any]:
    allowed_origins_env = os.getenv("ALLOWED_ORIGINS", "")
    allowed_origins = [origin.strip() for origin in allowed_origins_env.split(",") if origin.strip()]
    cors_kwargs: Dict[str, Any] = {
        "allow_credentials": True,
        "allow_methods": ["*"],
        "allow_headers": ["*"],
        # Local dev can be served via http or https depending on proxy/dev tooling.
        "allow_origin_regex": r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    }
    if allowed_origins:
        cors_kwargs["allow_origins"] = allowed_origins
    return cors_kwargs

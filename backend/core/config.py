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
MAX_TERM_SENTENCE_LEN = 512
DEFAULT_THRESHOLD_DEFINITIONS = 0.5
DEFAULT_TOP_K_DEFINITIONS = 5
DEFAULT_TOP_K_EXAMPLES = 5
DEFAULT_THRESHOLD_EXAMPLES = 0.5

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
        "allow_origin_regex": r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    }
    if allowed_origins:
        cors_kwargs["allow_origins"] = allowed_origins
    return cors_kwargs

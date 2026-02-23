import os
import re
import shutil
import subprocess
import sys
import tempfile
import json
import asyncio
import time
import numpy as np
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from typing import Dict, List, Tuple, Any, Optional
from uuid import uuid4

import openpyxl
from fastapi import FastAPI, File, HTTPException, UploadFile, Request, BackgroundTasks, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, ValidationError
from rapidfuzz import fuzz

# Service layer imports
from pathlib import Path
from models.highlight import Highlight
from repositories.json_storage import JsonStorage
from services.highlight_service import HighlightService
from services.embedding_service import get_embedding_service

# Import para calcular hash de PDFs
from scripts.extraer_subrayados import get_pdf_hash

# Supabase repository
from repositories.supabase_repository import insert_source, insert_highlights

# API Models
from api_models import (
    HighlightResponse,
    CreateHighlightRequest,
    UpdateHighlightColorRequest,
    ClusterResponse,
    CreateClusterRequest,
    AssignHighlightsToClusterRequest,
    SpaceResponse,
    CreateSpaceRequest,
    MoveHighlightsToSpaceRequest,
    ProcessPDFsResponse,
    DocumentStructureResponse,
    SearchHighlightsRequest,
    SearchResultResponse,
    SourceListResponse,
    ErrorResponse,
    ArxivRequest,
    ArxivPaper,
    ArxivResponse
)

# arXiv services (PRD-0905)
from services.phi4_service import phi4_service
from services.arxiv_service import arxiv_service

app = FastAPI(
    title="Highlights API - PDF Processing & Semantic Search",
    description="""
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
    """,
    version="2.0.0",
    contact={
        "name": "Highlights Team",
        "email": "support@highlights.app",
    },
    license_info={
        "name": "MIT",
    },
)

# Compresión gzip para respuestas grandes (>500 bytes)
app.add_middleware(GZipMiddleware, minimum_size=500)

allowed_origins_env = os.getenv("ALLOWED_ORIGINS", "")
allowed_origins = [origin.strip() for origin in allowed_origins_env.split(",") if origin.strip()]
cors_kwargs = {
    "allow_credentials": True,
    "allow_methods": ["*"],
    "allow_headers": ["*"],
    "allow_origin_regex": r"^http://(localhost|127\.0\.0\.1)(:\d+)?$"
}
if allowed_origins:
    cors_kwargs["allow_origins"] = allowed_origins

app.add_middleware(CORSMiddleware, **cors_kwargs)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


# Note: asyncio.CancelledError and TimeoutError are BaseException, not Exception
# so we handle them in try/except blocks instead of global handlers

MAX_FILES = 10
MAX_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB por archivo
COLOR_TOLERANCE = 25  # distancia euclídea máx para agrupar colores similares
GENERATED_DIR = os.path.join(os.path.dirname(__file__), "generated")
GENERATED_EXCEL_PATH = os.path.join(GENERATED_DIR, "resumen_highlights.xlsx")
GENERATED_JSON_PATH = os.path.join(GENERATED_DIR, "highlights.json")  # Fuente de verdad única
KEYTERMS_STATE_PATH = os.path.join(GENERATED_DIR, "keyterms_state.json")
SPACES_PATH = os.path.join(GENERATED_DIR, "spaces.json")
ASSIGNMENTS_PATH = os.path.join(GENERATED_DIR, "space_assignments.json")
CLUSTERS_PATH = os.path.join(GENERATED_DIR, "highlight_clusters.json")
CLUSTER_ASSIGNMENTS_PATH = os.path.join(GENERATED_DIR, "cluster_assignments.json")
DEFAULT_TOP_K = 100
DEFAULT_THRESHOLD_EMBED = 0.5
DEFAULT_THRESHOLD_FALLBACK = 0.4
MAX_TERM_SENTENCE_LEN = 512
HAS_PROCESSED_PDFS = False  # se pone True tras /api/process-pdfs exitoso

# Constantes para agrupación por color (IMP-BE-0102)
DEFAULT_THRESHOLD_DEFINITIONS = 0.5
DEFAULT_TOP_K_DEFINITIONS = 5
DEFAULT_TOP_K_EXAMPLES = 5
DEFAULT_THRESHOLD_EXAMPLES = 0.5

# Alias de colores para agrupar (amarillo ≡ interesante, gris ≡ ejemplo)
COLOR_ALIASES = {
    "interesante": {"interesante", "amarillo"},
    "amarillo": {"interesante", "amarillo"},
    "ejemplo": {"ejemplo", "gris"},
    "gris": {"ejemplo", "gris"},
}

# ========== Service Layer Initialization ==========
# Initialize services
_storage = JsonStorage(Path(GENERATED_JSON_PATH))
_highlight_service = HighlightService(_storage)
_embedding_service = get_embedding_service()

# ========== BGE Model Singletons (PF-0002) - DEPRECATED, use EmbeddingService ==========
# These remain for backward compatibility but should use services.embedding_service
_encoder: Optional[Any] = None  # SentenceTransformer
_reranker: Optional[Any] = None  # CrossEncoder

def get_encoder():
    """DEPRECATED: Use _embedding_service.get_encoder() instead"""
    return _embedding_service.get_encoder()

def get_reranker():
    """DEPRECATED: Use _embedding_service.get_reranker() instead"""
    return _embedding_service.get_reranker()


def generate_embeddings_cache():
    """
    Genera y persiste caché de embeddings de highlights 'Interesante' + 'Ejemplo' (IMP-BE-0102).
    Combina con caché existente si hay.
    Esta función se ejecuta en BACKGROUND, no bloquea el response. (PF-0003)
    """
    print('[cache] Generando caché de embeddings en background...')
    
    # IMP-BE-0102: Cargar highlights 'interesante' Y 'ejemplo'
    highlights = load_highlights_by_colors(['interesante', 'ejemplo'])
    
    if not highlights:
        print('[cache] No hay highlights para cachear')
        return
    
    # Cargar caché existente si hay
    cache_path_npy = os.path.join(GENERATED_DIR, 'highlights_embeddings.npy')
    cache_path_json = os.path.join(GENERATED_DIR, 'highlights_metadata.json')
    
    old_highlights = []
    if os.path.exists(cache_path_json):
        try:
            with open(cache_path_json, 'r') as f:
                old_metadata = json.load(f)
                old_highlights = old_metadata.get('highlights', [])
            print(f'[cache] Caché existente con {len(old_highlights)} highlights')
        except Exception as e:
            print(f'[cache] Error cargando caché existente: {e}')
    
    # Combinar viejos + nuevos (evitar duplicados por id)
    existing_ids = {h['id'] for h in old_highlights}
    new_highlights = [h for h in highlights if h['id'] not in existing_ids]
    all_highlights = old_highlights + new_highlights
    
    print(f'[cache] Generando embeddings para {len(all_highlights)} highlights ({len(old_highlights)} antiguos + {len(new_highlights)} nuevos)...')
    
    try:
        # Generar embeddings
        encoder = get_encoder()
        texts = [h['text'] for h in all_highlights]
        embeddings = encoder.encode(texts, normalize_embeddings=True)
        
        # Guardar embeddings (NPY)
        np.save(cache_path_npy, embeddings)
        
        # Guardar metadata (JSON)
        metadata = {
            'highlights': all_highlights,
            'model_version': 'BAAI/bge-m3',
            'generated_at': datetime.now().isoformat()
        }
        with open(cache_path_json, 'w') as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)
        
        print(f'[cache] Caché guardado: {len(all_highlights)} highlights')
    except Exception as e:
        print(f'[cache] ERROR generando caché: {e}')
# ====================================================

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


def dedupe_preserve_order(items: List[str]) -> List[str]:
    seen = set()
    result = []
    for it in items:
        if it not in seen:
            seen.add(it)
            result.append(it)
    return result


def rgb_to_hex(rgb: Tuple[int, int, int]) -> str:
    r, g, b = [max(0, min(255, int(v))) for v in rgb]
    return f"#{r:02X}{g:02X}{b:02X}"


def normalize_rgb(value) -> Tuple[int, int, int]:
    try:
        r, g, b = value
        return (int(r), int(g), int(b))
    except Exception as exc:  # pragma: no cover
        raise ValueError(f"RGB inválido: {value}") from exc


def http_error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def load_json(path: str, default: Any):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(default, f)
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: str, data: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def save_json_atomic(path: str, data: Any, ensure_ascii: bool = False, indent: Optional[int] = None) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp-", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=ensure_ascii, indent=indent)
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

def load_spaces():
    return load_json(SPACES_PATH, [])


def save_spaces(spaces):
    save_json(SPACES_PATH, spaces)


def load_space_assignments():
    return load_json(ASSIGNMENTS_PATH, [])


def save_space_assignments(assignments):
    save_json(ASSIGNMENTS_PATH, assignments)


def load_highlight_clusters():
    return load_json(CLUSTERS_PATH, [])


def save_highlight_clusters(clusters):
    save_json(CLUSTERS_PATH, clusters)


def load_cluster_assignments():
    return load_json(CLUSTER_ASSIGNMENTS_PATH, [])


def save_cluster_assignments(assignments):
    save_json(CLUSTER_ASSIGNMENTS_PATH, assignments)


def resolve_highlights_store_path() -> str:
    """Siempre usa highlights.json como fuente de verdad"""
    return GENERATED_JSON_PATH


def load_highlights_store() -> Tuple[str, List[Dict[str, Any]]]:
    path = resolve_highlights_store_path()
    data = load_json(path, [])
    if not isinstance(data, list):
        raise http_error(500, "HIGHLIGHTS_STORE_INVALID", f"Formato inválido en {path}.")
    return path, data


def save_highlights_store(path: str, highlights: List[Dict[str, Any]]) -> None:
    save_json_atomic(path, highlights, ensure_ascii=False, indent=2)


def generate_embedding_text(highlight: Dict[str, Any], context_window: int = 2) -> str:
    """
    IMP-BE-0301: Genera embedding_text extrayendo ±2 frases del contexto.
    Limita a 600 chars y limpia prefijos numéricos.
    """
    display_text = highlight.get('texto', highlight.get('display_text', '')).strip()
    full_text = highlight.get('full_text', display_text)
    
    if not full_text or len(full_text) < 50:
        return display_text
    
    cleaned = re.sub(r'^\s*\[?\d+\.?\d*\]?\s*|\s*\(\d+\)\s*|\s*\d+\.\s*', '', full_text)
    pos = cleaned.lower().find(display_text.lower())
    
    if pos == -1:
        result = cleaned[:600]
    else:
        sentences = re.split(r'(?<=[.!?])\s+', cleaned)
        target_idx = -1
        for i, sent in enumerate(sentences):
            if display_text.lower() in sent.lower():
                target_idx = i
                break
        
        if target_idx == -1:
            result = cleaned[:600]
        else:
            start_idx = max(0, target_idx - context_window)
            end_idx = min(len(sentences), target_idx + context_window + 1)
            result = ' '.join(sentences[start_idx:end_idx])
    
    if len(result) > 600:
        truncated = result[:600]
        last_terminator = max(truncated.rfind('.'), truncated.rfind('!'), truncated.rfind('?'))
        if last_terminator > 0:
            result = truncated[:last_terminator + 1]
        else:
            result = truncated
    
    return re.sub(r'\s+', ' ', result).strip()


def normalize_text_for_match(text: str) -> str:
    """
    Normaliza texto para matching: une guiones de corte, colapsa espacios,
    quita espacios antes de puntuación y normaliza comillas.
    """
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
    """
    Construye embedded_text como ventana de ±window palabras alrededor del highlight.
    """
    if not source_text and highlight:
        return highlight
    if not highlight:
        return source_text
    words = source_text.split()
    h_words = highlight.split()
    hw_len = len(h_words)
    if hw_len == 0 or len(words) <= hw_len:
        return source_text

    def norm_tok(tok: str) -> str:
        return re.sub(r'^\W+|\W+$', '', tok).lower()

    norm_words = [norm_tok(w) for w in words]
    norm_h = [norm_tok(w) for w in h_words]

    match_idx = None
    # Búsqueda exacta por tokens normalizados
    for i in range(len(words) - hw_len + 1):
        if norm_words[i:i + hw_len] == norm_h:
            match_idx = i
            break

    # Fuzzy si no hay match exacto
    if match_idx is None:
        target = " ".join(norm_h)
        best_score = -1.0
        best_idx = None
        for i in range(len(words) - hw_len + 1):
            cand = " ".join(norm_words[i:i + hw_len])
            score = SequenceMatcher(None, target, cand).ratio()
            if score > best_score:
                best_score = score
                best_idx = i
        if best_idx is not None and best_score >= 0.8:
            match_idx = best_idx
        else:
            return source_text

    start = max(0, match_idx - window)
    end = min(len(words), match_idx + hw_len + window)
    return " ".join(words[start:end])


def trim_embedded_context(highlight: str, embedded: str, window: int = 10) -> str:
    """
    Recorta embedded_text a ±window palabras alrededor del highlight.
    Si no se encuentra el highlight, devuelve embedded tal cual.
    """
    if not embedded:
        return highlight
    if not highlight:
        return embedded
    words = embedded.split()
    h_words = highlight.split()
    hw_len = len(h_words)
    if hw_len == 0 or len(words) <= hw_len:
        return embedded

    def norm_word(w: str) -> str:
        return re.sub(r"[\"'“”‘’()]", "", w).lower()

    low_words = [norm_word(w) for w in words]
    h_low = [norm_word(w) for w in h_words]

    match_idx = None
    for i in range(len(words) - hw_len + 1):
        if low_words[i:i + hw_len] == h_low:
            match_idx = i
            break

    if match_idx is None:
        best_score = -1.0
        best_idx = None
        for i in range(len(words) - hw_len + 1):
            window_words = low_words[i:i + hw_len]
            score = SequenceMatcher(None, " ".join(h_low), " ".join(window_words)).ratio()
            if score > best_score:
                best_score = score
                best_idx = i
        if best_idx is not None and best_score >= 0.8:
            match_idx = best_idx
        else:
            return embedded

    start = max(0, match_idx - window)
    end = min(len(words), match_idx + hw_len + window)
    return " ".join(words[start:end])


def assign_paragraphs(highlights: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Asigna índice de párrafo incremental por fuente. Incrementa si is_paragraph_start
    está marcado o cambia de página.
    """
    counters: Dict[str, int] = {}
    result: List[Dict[str, Any]] = []
    for h in highlights:
        source = str(h.get("article") or h.get("source") or "").strip() or "default"
        page = h.get("page")
        key = source
        if key not in counters:
            counters[key] = 1
        else:
            if h.get("is_paragraph_start"):
                counters[key] += 1
            elif page is not None and result and result[-1].get("page") != page:
                counters[key] += 1
        h["paragraph"] = counters[key]
        result.append(h)
    return result


def expand_multi_highlight(h: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Si highlighted_text contiene '[...]', crea un item por parte.
    """
    highlighted = str(h.get("highlighted_text") or h.get("text") or "").strip()
    if "[...]" not in highlighted:
        return [h]
    parts = [p.strip() for p in highlighted.split("[...]") if p.strip()]
    if len(parts) <= 1:
        return [h]
    expanded = []
    for idx, part in enumerate(parts, start=1):
        new_item = dict(h)
        new_item["highlighted_text"] = part
        new_item["text"] = part
        new_item["id"] = f"{h.get('id', 'hl')}-{idx}"
        expanded.append(new_item)
    return expanded


def extract_colors_from_excel(excel_path: str) -> Dict[str, int]:
    wb = openpyxl.load_workbook(excel_path, read_only=True)
    counts: Dict[str, int] = {}

    for ws in wb.worksheets:
        headers = [str(cell.value).strip().lower() if cell.value else "" for cell in next(ws.iter_rows(min_row=1, max_row=1))]
        try:
            color_idx = headers.index("color")
        except ValueError:
            continue

        for row in ws.iter_rows(min_row=2):
            color_val = str(row[color_idx].value or "").strip()
            if not color_val:
                continue
            counts[color_val] = counts.get(color_val, 0) + 1

    wb.close()
    return counts


def extract_unique_colors_from_excel(excel_path: str) -> Tuple[List[str], int]:
    wb = openpyxl.load_workbook(excel_path, read_only=True)
    colors: List[str] = []
    rows_with_color = 0
    found_color_column = False

    for ws in wb.worksheets:
        headers = [str(cell.value).strip().lower() if cell.value else "" for cell in next(ws.iter_rows(min_row=1, max_row=1))]
        try:
            color_idx = headers.index("color")
        except ValueError:
            continue

        found_color_column = True
        for row in ws.iter_rows(min_row=2):
            color_val = str(row[color_idx].value or "").strip()
            if not color_val:
                continue
            rows_with_color += 1
            colors.append(color_val)

    wb.close()

    if not found_color_column:
        raise http_error(400, "MISSING_COLOR", "No se encontro la columna 'color' en el Excel generado.")

    return dedupe_preserve_order(colors), rows_with_color


def load_highlights_from_json(json_path: str) -> List[Dict[str, Any]]:
    """
    Lee highlights desde el JSON normalizado (fuente de verdad).
    Retorna lista de highlights con esquema de la API.
    """
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            highlights = json.load(f)
        expanded = []
        for h in highlights:
            expanded.extend(expand_multi_highlight(h))
        needs_paragraph = any(h.get("paragraph") is None for h in expanded)
        if needs_paragraph:
            expanded = assign_paragraphs(expanded)
        return expanded
    except FileNotFoundError:
        raise http_error(404, "JSON_NOT_FOUND", f"No se encontró {json_path}. Procesa PDFs primero.")
    except json.JSONDecodeError as exc:
        raise http_error(500, "JSON_INVALID", f"JSON inválido en {json_path}: {exc}") from exc
    except Exception as exc:
        raise http_error(500, "JSON_READ_ERROR", f"Error leyendo {json_path}: {exc}") from exc


def extract_highlights_from_excel(excel_path: str) -> List[Dict[str, Any]]:
    """
    LEGACY: Lee highlights desde Excel.
    Usar load_highlights_from_json() como fuente primaria.
    """
    wb = openpyxl.load_workbook(excel_path, read_only=True)
    highlights: List[Dict[str, Any]] = []
    found_color_column = False
    found_text_column = False
    found_page_column = False

    for ws in wb.worksheets:
        headers = [str(cell.value).strip().lower() if cell.value else "" for cell in next(ws.iter_rows(min_row=1, max_row=1))]
        try:
            color_idx = headers.index("color")
        except ValueError:
            continue

        found_color_column = True
        try:
            texto_idx = headers.index("texto")
            found_text_column = True
        except ValueError:
            # Si no hay columna texto en esta hoja, continuar a la siguiente
            continue
        try:
            page_idx = headers.index("pagina")
            found_page_column = True
        except ValueError:
            page_idx = None
        
        # KS-0220: Buscar columnas de trazabilidad de línea
        try:
            line_start_idx = headers.index("linestart")
        except ValueError:
            line_start_idx = None
        
        try:
            line_end_idx = headers.index("lineend")
        except ValueError:
            line_end_idx = None
        
        try:
            position_confidence_idx = headers.index("positionconfidence")
        except ValueError:
            position_confidence_idx = None

        sheet_title = str(ws.title or "").strip()
        article = sheet_title.split("_", 1)[1] if "_" in sheet_title else sheet_title
        
        row_idx = 0  # IMP-BE-0305: Contador por hoja para IDs

        for row in ws.iter_rows(min_row=2):
            color_val = str(row[color_idx].value or "").strip()
            text_raw = str(row[texto_idx].value or "")
            cleaned = re.sub(r"^\s*\[\d+(?:\.\d+)?\]\s*", "", text_raw).strip()
            if not cleaned:
                continue
            page_val_raw = row[page_idx].value if page_idx is not None else None
            try:
                page_val = int(page_val_raw) if page_val_raw is not None else None
            except (TypeError, ValueError):
                page_val = None
            
            # KS-0220: Leer line_start, line_end, position_confidence
            line_start_val = None
            line_end_val = None
            position_confidence_val = "sin_linea"
            
            if line_start_idx is not None:
                line_start_raw = row[line_start_idx].value
                try:
                    line_start_val = int(line_start_raw) if line_start_raw not in (None, "") else None
                except (TypeError, ValueError):
                    line_start_val = None
            
            if line_end_idx is not None:
                line_end_raw = row[line_end_idx].value
                try:
                    line_end_val = int(line_end_raw) if line_end_raw not in (None, "") else None
                except (TypeError, ValueError):
                    line_end_val = None
            
            if position_confidence_idx is not None:
                confidence_raw = row[position_confidence_idx].value
                position_confidence_val = str(confidence_raw).strip() if confidence_raw else "sin_linea"

            highlights.append(
                {
                    "color": color_val,
                    "text": cleaned,
                    "article": article,
                    "page": page_val,
                    "line_start": line_start_val,
                    "line_end": line_end_val,
                    "position_confidence": position_confidence_val,
                    "id": f"{ws.title}-{row_idx}"  # IMP-BE-0305: ID único por hoja
                }
            )
            row_idx += 1  # Incrementar contador por fila procesada

    wb.close()

    if not found_color_column:
        raise http_error(400, "MISSING_COLOR", "No se encontro columna 'color'.")
    if not found_text_column:
        raise http_error(400, "MISSING_TEXT", "No se encontro columna 'texto'.")
    
    # IMP-BE-0305: Cargar full_text desde metadata.json y generar embedding_text
    metadata_path = os.path.join(GENERATED_DIR, 'highlights_metadata.json')
    if os.path.exists(metadata_path):
        try:
            with open(metadata_path, 'r') as f:
                metadata = json.load(f)
            
            # Normalizar texto: lowercase + normalizar caracteres especiales + sin puntuación final
            def normalize_for_lookup(text):
                import unicodedata
                normalized = text.strip().lower()
                # Normalizar Unicode (NFD = descomponer acentos)
                normalized = unicodedata.normalize('NFD', normalized)
                # Normalizar comillas y apóstrofes (curvas → rectas)
                normalized = normalized.replace('"', '"').replace('"', '"')
                normalized = normalized.replace(''', "'").replace(''', "'")  # Apóstrofes
                normalized = normalized.replace('`', "'")  # Backtick
                normalized = normalized.replace('—', '-').replace('–', '-')  # em-dash, en-dash → hyphen
                # Eliminar puntuación final SOLO si es un único carácter
                if normalized and normalized[-1] in '.,;:!?':
                    normalized = normalized[:-1]
                return normalized
            
            # Usar texto normalizado como clave
            metadata_dict = {normalize_for_lookup(h['text']): h for h in metadata.get('highlights', [])}
            
            for h in highlights:
                text_key = normalize_for_lookup(h['text'])
                if text_key in metadata_dict:
                    full_text = metadata_dict[text_key].get('full_text', h['text'])
                    # Si full_text es más corto que text, usar text (mejor que perder info)
                    if len(full_text) < len(h['text']):
                        h['embedding_text'] = h['text']
                    else:
                        h['embedding_text'] = generate_embedding_text({'texto': h['text'], 'full_text': full_text})
                else:
                    h['embedding_text'] = h['text']  # Fallback
        except Exception as e:
            print(f'[extract_highlights] Error cargando metadata: {e}')
            # Sin embedding_text si falla
    
    return highlights


def load_highlights_by_colors(colors: List[str]) -> List[Dict[str, str]]:
    """
    Carga highlights de múltiples colores desde Excel generado (IMP-BE-0102).
    colors: ['interesante', 'ejemplo']
    Returns: Lista de highlights con campo 'color' incluido
    """
    print(f'[load_highlights_by_colors] Cargando colores: {colors}')
    
    excel_path = os.path.join(GENERATED_DIR, 'resumen_highlights.xlsx')
    if not os.path.exists(excel_path):
        print(f'[load_highlights_by_colors] Excel no encontrado: {excel_path}')
        return []
    
    # Normalizar colores y expandir alias (amarillo ≡ interesante, gris ≡ ejemplo)
    colors_lower: List[str] = []
    target_colors = set()
    for c in colors:
        lc = c.lower()
        colors_lower.append(lc)
        target_colors.add(lc)
        target_colors.update(COLOR_ALIASES.get(lc, set()))
    
    try:
        wb = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)
    except Exception as e:
        print(f'[load_highlights_by_colors] Error abriendo Excel: {e}')
        return []
    
    # Cargar metadata para generar embedding_text si existe (idempotente)
    metadata_path = os.path.join(GENERATED_DIR, 'highlights_metadata.json')
    metadata_dict: Dict[str, Dict[str, Any]] = {}
    def normalize_for_lookup(text: str) -> str:
        import unicodedata
        normalized = text.strip().lower()
        normalized = unicodedata.normalize('NFD', normalized)
        normalized = normalized.replace('’', "'").replace('‘', "'").replace('`', "'")
        normalized = normalized.replace('—', '-').replace('–', '-')
        if normalized and normalized[-1] in '.,;:!?':
            normalized = normalized[:-1]
        return normalized
    
    if os.path.exists(metadata_path):
        try:
            with open(metadata_path, 'r') as f:
                metadata = json.load(f)
            
            metadata_dict = {normalize_for_lookup(h.get('text', '')): h for h in metadata.get('highlights', [])}
            print(f'[load_highlights_by_colors] Metadata cargada: {len(metadata_dict)} items')
        except Exception as e:
            print(f'[load_highlights_by_colors] Error cargando metadata: {e}')
    
    highlights = []
    
    for ws in wb.worksheets:
        # Leer headers
        headers = [str(cell.value or "").strip().lower() for cell in next(ws.iter_rows(min_row=1, max_row=1))]
        
        try:
            page_idx = headers.index("pagina")
            color_idx = headers.index("color")
            text_idx = headers.index("texto")
        except ValueError as e:
            print(f'[load_highlights_by_colors] Columna faltante en {ws.title}: {e}')
            continue
        
        sheet_title = str(ws.title or "").strip()
        
        for row in ws.iter_rows(min_row=2):
            try:
                page_val = row[page_idx].value
                color_val = str(row[color_idx].value or "").strip().lower()
                text_val = str(row[text_idx].value or "").strip()
                
                # Filtrar por color
                if color_val not in target_colors:
                    continue
                
                if not text_val:
                    continue
                
                highlight = {
                    "id": f"{ws.title}-{len(highlights)}",
                    "text": text_val,
                    "color": color_val,  # Guardamos color normalizado
                    "page": int(page_val) if page_val else None,
                    "source": sheet_title
                }
                
                # Generar embedding_text usando metadata full_text si disponible (IMP-BE-0301/0302)
                text_key = normalize_for_lookup(text_val)
                if metadata_dict:
                    meta_item = metadata_dict.get(text_key)
                    full_text = None
                    if meta_item:
                        full_text = meta_item.get('full_text')
                    if full_text and len(full_text) >= max(len(text_val), 50):
                        try:
                            highlight['embedding_text'] = generate_embedding_text({'texto': text_val, 'full_text': full_text})
                        except Exception as e:
                            print(f'[load_highlights_by_colors] Error generando embedding_text: {e}')
                            highlight['embedding_text'] = text_val
                    else:
                        highlight['embedding_text'] = text_val
    
                highlights.append(highlight)
                
            except Exception as e:
                print(f'[load_highlights_by_colors] Error procesando fila: {e}')
                continue
    
    wb.close()
    
    print(f'[load_highlights_by_colors] Cargados {len(highlights)} highlights de colores {colors_lower} (aliases={target_colors})')
    return highlights


def build_traceability_export(source_excel_path: str) -> str:
    """
    Crea un Excel nuevo con columnas de trazabilidad a partir del Excel generado por el extractor.
    Incluye: Articulo, Pagina, LineStart, LineEnd, PositionConfidence, Color, Texto.
    """
    src = openpyxl.load_workbook(source_excel_path, read_only=True)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    for ws in src.worksheets:
        sheet_title = str(ws.title or "").strip()
        article = sheet_title.split("_", 1)[1] if "_" in sheet_title else sheet_title

        out_ws = wb.create_sheet(title=sheet_title)
        out_ws.append(
            [
                "Articulo",
                "Pagina",
                "LineStart",
                "LineEnd",
                "PositionConfidence",
                "Color",
                "Texto",
            ]
        )

        for page_val, color_val, text_val in ws.iter_rows(min_row=2, values_only=True):
            out_ws.append(
                [
                    article or "",
                    page_val if page_val is not None else "",
                    "",  # line_start no disponible
                    "",  # line_end no disponible
                    "sin_linea",
                    color_val or "",
                    text_val or "",
                ]
            )

        out_ws.auto_filter.ref = out_ws.dimensions

    src.close()

    fd, tmp_path = tempfile.mkstemp(suffix=".xlsx")
    os.close(fd)
    wb.save(tmp_path)
    wb.close()
    return tmp_path


def color_name_to_rgb(name: str) -> Tuple[int, int, int]:
    norm = name.strip().lower()
    if norm in BASE_COLORS:
        return BASE_COLORS[norm]
    if re.fullmatch(r"#?[0-9a-fA-F]{6}", norm):
        hex_clean = norm.lstrip("#")
        r = int(hex_clean[0:2], 16)
        g = int(hex_clean[2:4], 16)
        b = int(hex_clean[4:6], 16)
        return (r, g, b)
    return BASE_COLORS.get("negro", (0, 0, 0))


@app.post("/api/analyze-colors")
async def analyze_colors(files: List[UploadFile] = File(...)):
    if not files:
        raise http_error(400, "INVALID_FILE", "No se enviaron archivos.")
    if len(files) > MAX_FILES:
        raise http_error(400, "LIMIT_EXCEEDED", f"Máximo {MAX_FILES} PDFs permitidos.")

    for f in files:
        if not (f.filename and f.filename.lower().endswith(".pdf")):
            raise http_error(400, "INVALID_FILE", "Solo se permiten archivos PDF.")

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            for idx, upload in enumerate(files):
                file_name = upload.filename or f"file_{idx}.pdf"
                content = await upload.read()
                if len(content) > MAX_SIZE_BYTES:
                    raise http_error(413, "LIMIT_EXCEEDED", f"Archivo '{file_name}' excede el límite de 25 MB.")

                dest_path = os.path.join(tmpdir, file_name)
                with open(dest_path, "wb") as out:
                    out.write(content)

            excel_path = run_extractor_over_folder(tmpdir)
            color_counts = extract_colors_from_excel(excel_path)

        colors = []
        total_annots = 0
        for name, count in color_counts.items():
            rgb = color_name_to_rgb(name)
            colors.append(
                {
                    "hex": rgb_to_hex(rgb),
                    "rgb": [int(rgb[0]), int(rgb[1]), int(rgb[2])],
                    "count": count,
                    "defaultName": name,
                }
            )
            total_annots += count

        return {
            "colors": colors,
            "meta": {"filesProcessed": len(files), "annotationsScanned": total_annots},
        }
    except asyncio.CancelledError as exc:  # pragma: no cover - runtime cancel
        raise http_error(499, "REQUEST_CANCELLED", "Procesamiento cancelado por el cliente.") from exc
    except TimeoutError as exc:  # pragma: no cover - runtime timeout
        raise http_error(408, "REQUEST_TIMEOUT", "Tiempo de espera agotado al analizar colores.") from exc
    except HTTPException:
        raise
    except Exception as exc:  # pragma: no cover
        raise http_error(500, "PROCESSING_ERROR", f"Error al analizar colores: {exc}")


def run_extractor_over_folder(folder: str) -> str:
    """
    Ejecuta scripts/extraer_subrayados.py sobre la carpeta dada.
    Devuelve la ruta al Excel generado.
    """
    script_path = os.path.join(os.path.dirname(__file__), "scripts", "extraer_subrayados.py")
    excel_path = os.path.join(folder, "resumen_highlights.xlsx")

    cmd = [sys.executable, script_path, folder]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except subprocess.CalledProcessError as exc:
        output = exc.stderr.decode() if exc.stderr else exc.stdout.decode() if exc.stdout else str(exc)
        raise http_error(500, "EXTRACTOR_ERROR", f"Error al ejecutar extractor: {output}") from exc

    if not os.path.exists(excel_path):
        raise http_error(500, "EXTRACTOR_ERROR", "No se genero el Excel de highlights.")
    return excel_path


def persist_generated_excel(source_path: str) -> None:
    os.makedirs(GENERATED_DIR, exist_ok=True)
    try:
        shutil.copyfile(source_path, GENERATED_EXCEL_PATH)
    except Exception as exc:  # pragma: no cover
        raise http_error(500, "EXCEL_PERSIST_ERROR", f"No se pudo guardar el Excel: {exc}") from exc


def load_keyterms_state() -> Dict[str, Any]:
    if not os.path.isfile(KEYTERMS_STATE_PATH):
        return {}
    try:
        with open(KEYTERMS_STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_keyterms_state(data: Dict[str, Any]) -> None:
    os.makedirs(GENERATED_DIR, exist_ok=True)
    try:
        with open(KEYTERMS_STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as exc:  # pragma: no cover
        raise http_error(500, "STATE_PERSIST_ERROR", f"No se pudo guardar el estado de terminos: {exc}") from exc


def extract_terms_from_excel(excel_path: str) -> List[str]:
    wb = openpyxl.load_workbook(excel_path, read_only=True)
    terms: List[str] = []

    for ws in wb.worksheets:
        # Espera encabezados: Pagina | Color | Texto
        headers = [str(cell.value).strip().lower() if cell.value else "" for cell in next(ws.iter_rows(min_row=1, max_row=1))]
        try:
            color_idx = headers.index("color")
        except ValueError:
            continue
        try:
            texto_idx = headers.index("texto")
        except ValueError:
            texto_idx = None

        for row in ws.iter_rows(min_row=2):
            color_val = str(row[color_idx].value or "").strip().lower()
            if color_val not in ("término clave", "termino clave"):
                continue
            text_raw = str(row[texto_idx].value or "") if texto_idx is not None else ""
            cleaned = re.sub(r"^\s*\[\d+(?:\.\d+)?\]\s*", "", text_raw).strip()
            if cleaned:
                terms.append(cleaned)

    wb.close()
    return terms


def utc_iso_timestamp(value: datetime) -> str:
    return value.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_upload_date_map(files: List[UploadFile]) -> Dict[str, str]:
    base = datetime.now(timezone.utc)
    upload_dates: Dict[str, str] = {}
    for idx, upload in enumerate(files):
        filename = upload.filename or f"file_{idx}.pdf"
        stem = os.path.splitext(filename)[0]
        timestamp = utc_iso_timestamp(base + timedelta(seconds=idx))
        upload_dates[stem.lower()] = timestamp
        upload_dates[f"{stem}.pdf".lower()] = timestamp
    return upload_dates


def apply_upload_dates(highlights: List[Dict[str, Any]], upload_dates: Dict[str, str]) -> None:
    for highlight in highlights:
        if highlight.get("upload_date"):
            continue
        source = str(highlight.get("source") or highlight.get("article") or "").strip()
        if not source:
            highlight["upload_date"] = None
            continue
        key = source.lower()
        upload_date = upload_dates.get(key)
        if upload_date is None and key.endswith(".pdf"):
            upload_date = upload_dates.get(key[:-4])
        highlight["upload_date"] = upload_date


@app.post(
    "/api/process-pdfs",
    response_model=ProcessPDFsResponse,
    tags=["PDF Processing"],
    summary="Procesar PDFs y extraer highlights",
    description="""
    Endpoint principal para subir y procesar PDFs con highlights de colores.
    
    ### Proceso:
    1. **Upload**: Acepta hasta 10 PDFs simultáneamente
    2. **Extracción**: Detecta highlights por color (amarillo, verde, rosa, etc.)
    3. **OCR**: Extrae texto con PyMuPDF
    4. **Normalización**: Genera embeddings BGE-M3
    5. **Persistencia**: Guarda en JSON y Excel
    
    ### Límites:
    - **Máximo 10 PDFs** por request
    - **25 MB** por archivo
    - Formatos: `.pdf` únicamente
    
    ### Colores detectados:
    Los highlights deben estar en formato Adobe Reader/Preview con colores:
    - Amarillo → `interesante`
    - Verde → `término clave`
    - Rojo/Rosa → `buscar`
    - Azul → `ejemplo`
    
    ### Background tasks:
    Genera embeddings en segundo plano para búsqueda semántica.
    """,
    responses={
        200: {
            "description": "PDFs procesados exitosamente",
            "content": {
                "application/json": {
                    "example": {
                        "message": "PDFs procesados exitosamente",
                        "pdfs_processed": 3,
                        "highlights_extracted": 142,
                        "unique_colors": 4,
                        "colors": ["interesante", "término clave", "buscar"],
                        "json_path": "/generated/highlights.json"
                    }
                }
            }
        },
        400: {"description": "Archivo inválido o límite excedido", "model": ErrorResponse},
        413: {"description": "Archivo demasiado grande (>25MB)", "model": ErrorResponse}
    }
)
async def process_pdfs(background_tasks: BackgroundTasks, files: List[UploadFile] = File(...)):
    if not files:
        raise http_error(400, "INVALID_FILE", "No se enviaron archivos.")
    if len(files) > MAX_FILES:
        raise http_error(400, "LIMIT_EXCEEDED", f"Maximo {MAX_FILES} PDFs permitidos.")

    for f in files:
        if not (f.filename and f.filename.lower().endswith(".pdf")):
            raise http_error(400, "INVALID_FILE", "Solo se permiten archivos PDF.")

    all_terms: List[str] = []
    highlights: List[Dict[str, str]] = []
    colors: List[str] = []
    highlights_count = 0
    upload_dates = build_upload_date_map(files)
    pdf_hashes = []  # Mover fuera del with statement
    filename_to_hash = {}

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            for idx, upload in enumerate(files):
                file_name = upload.filename or f"file_{idx}.pdf"
                content = await upload.read()
                if len(content) > MAX_SIZE_BYTES:
                    raise http_error(413, "LIMIT_EXCEEDED", f"Archivo '{file_name}' excede el limite de 25 MB.")

                dest_path = os.path.join(tmpdir, file_name)
                with open(dest_path, "wb") as out:
                    out.write(content)

            excel_path = run_extractor_over_folder(tmpdir)
            
            # Copiar highlights.json (fuente de verdad) al directorio generated/
            json_source = os.path.join(tmpdir, "highlights.json")
            if os.path.isfile(json_source):
                os.makedirs(GENERATED_DIR, exist_ok=True)
                try:
                    with open(json_source, "r", encoding="utf-8") as f:
                        raw_highlights = json.load(f)
                    if not isinstance(raw_highlights, list):
                        raise http_error(500, "JSON_INVALID", "highlights.json no tiene formato de lista.")
                    apply_upload_dates(raw_highlights, upload_dates)
                    save_json_atomic(GENERATED_JSON_PATH, raw_highlights, ensure_ascii=False, indent=2)
                    print(f"[process-pdfs] ✓ Persistido highlights.json con upload_date en {GENERATED_JSON_PATH}")
                except HTTPException:
                    raise
                except Exception as exc:
                    raise http_error(500, "JSON_READ_ERROR", f"Error leyendo highlights.json: {exc}") from exc
                # Leer highlights desde el JSON y asignar párrafos
                highlights_raw = load_highlights_from_json(GENERATED_JSON_PATH)
                expanded = []
                for h in highlights_raw:
                    expanded.extend(expand_multi_highlight(h))
                highlights_with_paragraph = assign_paragraphs(expanded)
                highlights = [normalize_highlight_for_api(h) for h in highlights_with_paragraph]
            else:
                # Fallback: leer del Excel y normalizar (legacy)
                print(f"[process-pdfs] WARN: No se encontró highlights.json, usando Excel")
                raw_highlights = extract_highlights_from_excel(excel_path)
                apply_upload_dates(raw_highlights, upload_dates)
                expanded = []
                for h in raw_highlights:
                    expanded.extend(expand_multi_highlight(h))
                with_paragraph = assign_paragraphs(expanded)
                highlights = [normalize_highlight_for_api(h) for h in with_paragraph]
            
            # ========== NUEVO: Copiar PDFs y calcular hashes ANTES de persistir JSON ==========
            temp_pdfs_dir = 'temp_pdfs'
            os.makedirs(temp_pdfs_dir, exist_ok=True)
            os.makedirs(GENERATED_DIR, exist_ok=True)
            
            # pdf_hashes y filename_to_hash ya están definidos fuera del with
            
            print(f"[process-pdfs] Calculando hashes y generando contenido para {len(files)} archivos...")
            for idx, upload in enumerate(files):
                file_name = upload.filename or f"file_{idx}.pdf"
                source_path = os.path.join(tmpdir, file_name)
                
                print(f"[process-pdfs] Procesando {file_name}, source_path existe: {os.path.exists(source_path)}")
                
                if os.path.exists(source_path):
                    # Copiar a temp_pdfs/
                    dest_path = os.path.join(temp_pdfs_dir, file_name)
                    try:
                        shutil.copy(source_path, dest_path)
                        print(f"[process-pdfs] Copiado a {dest_path}")
                        
                        # Calcular hash
                        pdf_hash = get_pdf_hash(dest_path)
                        print(f"[process-pdfs] Hash calculado: {pdf_hash}")
                        
                        # Generar contenido completo inmediatamente
                        content_cache_path = os.path.join(GENERATED_DIR, f"{pdf_hash}_content.json")
                        if not os.path.exists(content_cache_path):
                            print(f"[process-pdfs] Generando contenido para {file_name}...")
                            content_data = extract_pdf_full_content(dest_path)
                            with open(content_cache_path, 'w', encoding='utf-8') as f:
                                json.dump(content_data, f, ensure_ascii=False, indent=2)
                            print(f"[process-pdfs] ✓ Contenido generado: {content_cache_path}")
                        else:
                            print(f"[process-pdfs] Contenido ya existe en caché: {content_cache_path}")
                        
                        pdf_hashes.append({
                            "filename": file_name,
                            "hash": pdf_hash
                        })
                        filename_to_hash[file_name] = pdf_hash
                        print(f"[process-pdfs] ✓ PDF persistido: {file_name} (hash: {pdf_hash[:8]}...)")
                    except Exception as e:
                        print(f"[process-pdfs] ERROR procesando {file_name}: {e}")
                        import traceback
                        traceback.print_exc()
                else:
                    print(f"[process-pdfs] WARN: source_path no existe: {source_path}")
            
            print(f"[process-pdfs] Total hashes calculados: {len(pdf_hashes)}")
            
            # Añadir pdf_hash a cada highlight basado en su source
            for h in highlights:
                source = h.get('source', '')
                # Buscar el filename que coincide con el source
                for filename, hash_val in filename_to_hash.items():
                    if source.startswith(filename) or filename in source:
                        h['pdf_hash'] = hash_val
                        break
            # Persistir pdf_hash en highlights.json si existe
            if filename_to_hash and os.path.isfile(GENERATED_JSON_PATH):
                try:
                    with open(GENERATED_JSON_PATH, "r", encoding="utf-8") as f:
                        stored_highlights = json.load(f)
                    if isinstance(stored_highlights, list):
                        for item in stored_highlights:
                            if item.get("pdf_hash"):
                                continue
                            source = (item.get("source") or item.get("article") or "").strip()
                            if not source:
                                continue
                            for filename, hash_val in filename_to_hash.items():
                                if source.startswith(filename) or filename in source:
                                    item["pdf_hash"] = hash_val
                                    break
                        save_json_atomic(GENERATED_JSON_PATH, stored_highlights, ensure_ascii=False, indent=2)
                        print("[process-pdfs] ✓ highlights.json actualizado con pdf_hash")
                except Exception as exc:
                    print(f"[process-pdfs] WARN no se pudo actualizar pdf_hash en highlights.json: {exc}")
            # ========== FIN NUEVO ==========
            
            # YA NO SE USA: highlights_api.json redundante con highlights.json
            # El endpoint /api/highlights lee directamente de highlights.json
            
            # Extraer términos y colores
            all_terms.extend([h.get("highlighted_text") or h.get("text") or "" for h in highlights])
            colors, _ = extract_unique_colors_from_excel(excel_path)
            persist_generated_excel(excel_path)
            highlights_count = len(highlights)

        deduped = dedupe_preserve_order(all_terms)
        print(
            f"[process-pdfs] pdfs={len(files)} highlights={highlights_count} colors_unicos={len(colors)} terms={len(deduped)}"
        )
        global HAS_PROCESSED_PDFS
        HAS_PROCESSED_PDFS = True
        
        # Generar caché de embeddings en background (PF-0003)
        background_tasks.add_task(generate_embeddings_cache)
        
        # ========== GUARDAR EN SUPABASE ==========
        print("[process-pdfs] Guardando en Supabase...")
        try:
            # 1. Guardar sources (PDFs)
            for pdf_info in pdf_hashes:
                insert_source(
                    hash=pdf_info["hash"],
                    filename=pdf_info["filename"]
                )
            print(f"[process-pdfs] ✓ {len(pdf_hashes)} sources guardados en Supabase")
            
            # 2. Preparar highlights para Supabase
            highlights_for_db = []
            for h in highlights:
                highlights_for_db.append({
                    "id": h.get("id"),
                    "highlighted_text": h.get("highlighted_text") or h.get("text", ""),
                    "embedded_text": h.get("embedded_text") or h.get("embedding_text"),
                    "color_label": h.get("color", ""),  # color del extractor → color_label temporal
                    "color_hex": h.get("color_hex"),
                    "source_hash": h.get("pdf_hash"),
                    "page": h.get("page"),
                    "line_start": h.get("line_start") or h.get("lineStart"),
                    "line_end": h.get("line_end") or h.get("lineEnd"),
                    "position_confidence": h.get("position_confidence") or h.get("positionConfidence"),
                    "is_paragraph_start": h.get("is_paragraph_start") or h.get("isParagraphStart", False),
                    "cluster_id": h.get("cluster_id") or h.get("clusterId"),
                    "paragraph": h.get("paragraph"),
                    "highlight_parts": h.get("highlight_parts")
                })
            
            # 3. Guardar highlights (batch)
            if highlights_for_db:
                insert_highlights(highlights_for_db)
                print(f"[process-pdfs] ✓ {len(highlights_for_db)} highlights guardados en Supabase")
        except Exception as e:
            print(f"[process-pdfs] ⚠️  Error guardando en Supabase: {e}")
            # No falla el proceso si Supabase falla
        # ========== FIN SUPABASE ==========
        
        excel_public_path = "/generated/resumen_highlights.xlsx" if os.path.isfile(GENERATED_EXCEL_PATH) else None
        json_public_path = "/generated/highlights.json" if os.path.isfile(GENERATED_JSON_PATH) else None
        
        # Devolver el primer pdf_hash si existe
        first_pdf_hash = pdf_hashes[0]["hash"] if pdf_hashes else None
        
        return {
            "message": "PDFs procesados exitosamente" if highlights else "No se encontraron highlights en los PDFs.",
            "pdfs_processed": len(files),
            "highlights_extracted": highlights_count,
            "unique_colors": len(colors),
            "colors": colors,
            "excel_path": excel_public_path,
            "json_path": json_public_path,
            "pdf_hash": first_pdf_hash,
            "pdf_hashes": pdf_hashes
        }
    except asyncio.CancelledError as exc:  # pragma: no cover - runtime cancel
        raise http_error(499, "REQUEST_CANCELLED", "Procesamiento cancelado por el cliente.") from exc
    except TimeoutError as exc:  # pragma: no cover - runtime timeout
        raise http_error(408, "REQUEST_TIMEOUT", "Tiempo de espera agotado al procesar PDFs.") from exc
    except HTTPException:
        raise
    except Exception as exc:  # pragma: no cover - just in case
        raise http_error(500, "PROCESSING_ERROR", f"Error al procesar PDFs: {exc}") from exc


@app.patch(
    "/api/highlights/{highlight_id}/color-label",
    tags=["Highlights"],
    summary="Actualizar color_label de un highlight",
    description="Permite al usuario definir un label personalizado para el highlight"
)
async def update_highlight_color_label(
    highlight_id: str,
    color_label: str = Body(..., embed=True)
):
    """Update color_label for a specific highlight"""
    from repositories.supabase_repository import update_highlight_color_label as update_label
    
    try:
        result = update_label(highlight_id, color_label)
        if not result:
            raise http_error(404, "NOT_FOUND", f"Highlight {highlight_id} not found")
        
        return {
            "message": "Color label updated successfully",
            "highlight_id": highlight_id,
            "color_label": color_label
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise http_error(500, "UPDATE_ERROR", f"Error updating color label: {exc}") from exc


@app.put("/api/highlights/{highlight_id}/color")
async def update_highlight_color(
    highlight_id: str,
    payload: UpdateHighlightColorRequest
):
    color_raw = str(payload.color or "").strip()
    if not color_raw:
        raise http_error(400, "INVALID_COLOR", "Color requerido.")
    color_norm = color_raw.lower()
    if color_norm not in BASE_COLORS:
        raise http_error(400, "INVALID_COLOR", "Color no permitido.")

    store_path, highlights = load_highlights_store()
    updated = None
    for item in highlights:
        if str(item.get("id") or "") == highlight_id:
            item["color"] = color_raw
            try:
                rgb = color_name_to_rgb(color_raw)
                item["color_hex"] = rgb_to_hex(rgb)
            except Exception:
                item["color_hex"] = None
            updated = item
            break

    if not updated:
        raise http_error(404, "NOT_FOUND", f"Highlight {highlight_id} not found")

    save_highlights_store(store_path, highlights)
    return {
        "highlight_id": highlight_id,
        "color": updated.get("color"),
        "color_hex": updated.get("color_hex")
    }


@app.delete("/api/highlights/{highlight_id}")
async def delete_highlight(highlight_id: str):
    store_path, highlights = load_highlights_store()
    next_highlights = [
        item for item in highlights
        if str(item.get("id") or "") != highlight_id
    ]
    if len(next_highlights) == len(highlights):
        raise http_error(404, "NOT_FOUND", f"Highlight {highlight_id} not found")

    save_highlights_store(store_path, next_highlights)

    cluster_assignments = load_cluster_assignments()
    cluster_assignments = [
        item for item in cluster_assignments
        if str(item.get("highlight_id") or "") != highlight_id
    ]
    save_cluster_assignments(cluster_assignments)

    space_assignments = load_space_assignments()
    space_assignments = [
        item for item in space_assignments
        if str(item.get("highlight_id") or "") != highlight_id
    ]
    save_space_assignments(space_assignments)

    return {"highlight_id": highlight_id, "deleted": True}

class GroupHighlightsPayload(BaseModel):
    term: str = Field(..., min_length=1, max_length=200)
    top_k: int = Field(DEFAULT_TOP_K, ge=1, le=200)
    highlights: Optional[List[Dict[str, Any]]] = None
    format: str = Field('v1')  # IMP-BE-0103: v1 (default) o v2


class CreateHighlightPayload(BaseModel):
    highlighted_text: str = Field(..., min_length=1)
    embedded_text: str = Field(..., min_length=1)
    line: int = Field(..., ge=0)
    source: str = Field(..., min_length=1)
    color: Optional[str] = None
    pdf_hash: Optional[str] = None
    page: Optional[int] = Field(None, ge=0)
    space_id: Optional[str] = None
    space_ids: Optional[List[str]] = None


class KeyTermSavePayload(BaseModel):
    description: Optional[str] = Field(None, max_length=5000)
    highlights: Optional[List[Dict[str, Any]]] = None


def normalize_highlight_for_api(h: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normaliza un highlight para el endpoint /api/highlights con nombres consistentes.
    Garantiza embedded_text siempre presente (fallback a highlighted_text).
    """
    def reconcile_embed_with_highlight(highlighted: str, embedded: str) -> str:
        """
        Si el highlighted no aparece como subcadena, busca el tramo más parecido
        dentro de embedded y lo sustituye por highlighted. Si no hay coincidencia
        razonable, antepone highlighted para asegurarlo presente.
        """
        if not highlighted:
            return embedded
        if not embedded:
            return highlighted
        if highlighted.lower() in embedded.lower():
            return embedded
        
        h = highlighted.lower()
        e = embedded.lower()
        m = len(h)
        best_score = -1.0
        best_slice = None
        
        # ventanas de longitud similar (+30%)
        window_sizes = [m, min(len(e), int(m * 1.3) if m > 0 else m)]
        for w in window_sizes:
            if w <= 0 or w > len(e):
                continue
            for i in range(0, len(e) - w + 1):
                candidate = e[i : i + w]
                score = SequenceMatcher(None, h, candidate).ratio()
                if score > best_score:
                    best_score = score
                    best_slice = (i, w)
        
        if best_slice and best_score >= 0.8:
            start, w = best_slice
            return embedded[:start] + highlighted + embedded[start + w :]
        
        # Fallback: garantizar presencia del highlight
        return f"{highlighted} {embedded}"

    def normalize_embedded_text_display(text: str) -> str:
        """
        Normaliza espacios para que el highlight sea subcadena del embedded_text:
        - quita espacios antes de puntuación
        - compacta espacios alrededor de guiones largos
        - colapsa espacios múltiples
        - elimina guiones de corte de línea y saltos de línea
        - normaliza Unicode a NFKC
        """
        if not text:
            return text
        normalized = re.sub(r"-\s*\n\s*", "", text)  # une palabras partidas por salto
        normalized = re.sub(r"\s*\n\s*", " ", normalized)  # saltos de línea -> espacio
        normalized = normalized.replace("–", "—")
        normalized = re.sub(r"\s*—\s*", "—", normalized)
        normalized = re.sub(r"\s+([.,;:!?])", r"\1", normalized)
        normalized = re.sub(r"\s+", " ", normalized)
        return normalized.strip()

    highlighted_raw = str(h.get("text") or h.get("display_text") or h.get("highlighted_text") or "").strip()
    highlighted = normalize_embedded_text_display(highlighted_raw)
    # Intentar construir embedding desde el texto más largo disponible
    candidates = [
        str(h.get("full_text") or "").strip(),
        str(h.get("contexto") or "").strip(),
        str(h.get("embedding_text") or "").strip(),
        str(h.get("embedded_text") or "").strip()
    ]
    base_context = max(candidates, key=len)
    if base_context:
        embedded_raw = build_window_around_highlight(highlighted, base_context, window=10)
    else:
        embedded_raw = highlighted
    embedded_clean = normalize_embedded_text_display(embedded_raw)
    embedded_reconciled = reconcile_embed_with_highlight(highlighted, embedded_clean)
    embedded = normalize_embedded_text_display(trim_embedded_context(highlighted, embedded_reconciled))
    
    # Calcular color_hex desde el nombre del color
    color_name = str(h.get("color") or "").strip()
    color_hex = None
    if color_name:
        try:
            rgb = color_name_to_rgb(color_name)
            color_hex = rgb_to_hex(rgb)
        except Exception:
            color_hex = None
    
    return {
        "id": str(h.get("id") or ""),
        "highlighted_text": highlighted,
        "embedded_text": embedded,
        "color": color_name,
        "color_hex": color_hex,
        "source": str(h.get("article") or h.get("source") or "").strip(),
        "page": h.get("page"),
        "line_start": h.get("line_start"),
        "line_end": h.get("line_end"),
        "position_confidence": h.get("position_confidence"),
        "is_paragraph_start": h.get("is_paragraph_start", False),
        "paragraph": h.get("paragraph"),
        "upload_date": h.get("upload_date"),
        "pdf_hash": h.get("pdf_hash")
    }


@app.post("/api/highlights", response_model=HighlightResponse)
async def create_highlight(payload: CreateHighlightRequest):
    data = payload

    highlighted_text = data.highlighted_text.strip()
    embedded_text = data.embedded_text.strip()
    source = data.source.strip()
    color = (data.color or "").strip() or "Sin color"
    pdf_hash = data.pdf_hash.strip() if data.pdf_hash else None

    if not highlighted_text:
        raise http_error(400, "INVALID_INPUT", "highlighted_text es requerido.")
    if not embedded_text:
        raise http_error(400, "INVALID_INPUT", "embedded_text es requerido.")
    if not source:
        raise http_error(400, "INVALID_INPUT", "source es requerido.")

    if highlighted_text.lower() not in embedded_text.lower():
        embedded_text = f"{highlighted_text} {embedded_text}".strip()

    space_ids_raw: List[str] = []
    if data.space_id:
        space_ids_raw.append(data.space_id)
    if data.space_ids:
        space_ids_raw.extend(data.space_ids)
    space_ids = dedupe_preserve_order([sid.strip() for sid in space_ids_raw if sid and sid.strip()])

    if space_ids:
        spaces = load_spaces()
        known_space_ids = {str(space.get("id") or "") for space in spaces}
        missing = [space_id for space_id in space_ids if space_id not in known_space_ids]
        if missing:
            raise http_error(404, "SPACE_NOT_FOUND", f"Espacios no encontrados: {', '.join(missing)}")

    store_path, highlights = load_highlights_store()
    existing_ids = {str(h.get("id") or "") for h in highlights}
    highlight_id = f"manual-{uuid4().hex[:10]}"
    while highlight_id in existing_ids:
        highlight_id = f"manual-{uuid4().hex[:10]}"

    color_hex = None
    if color and color.strip().lower() != "sin color":
        try:
            rgb = color_name_to_rgb(color)
            color_hex = rgb_to_hex(rgb)
        except Exception:
            color_hex = None

    highlight_entry = {
        "id": highlight_id,
        "highlighted_text": highlighted_text,
        "embedded_text": embedded_text,
        "color": color,
        "color_hex": color_hex,
        "source": source,
        "page": data.page,
        "line_start": data.line,
        "line_end": data.line,
        "position_confidence": "linea_unica",
        "is_paragraph_start": False,
        "paragraph": None,
        "pdf_hash": pdf_hash,
        "upload_date": utc_iso_timestamp(datetime.now(timezone.utc))
    }

    highlights.append(highlight_entry)
    save_highlights_store(store_path, highlights)

    if space_ids:
        assignments = load_space_assignments()
        existing_pairs = {
            (str(item.get("space_id") or ""), str(item.get("highlight_id") or ""))
            for item in assignments
        }
        for space_id in space_ids:
            key = (space_id, highlight_id)
            if key in existing_pairs:
                continue
            assignments.append({"space_id": space_id, "highlight_id": highlight_id})
            existing_pairs.add(key)
        save_space_assignments(assignments)

    return highlight_entry


@app.get(
    "/api/highlights",
    tags=["Highlights"],
    summary="Listar todos los highlights",
    description="""
    Obtiene la lista completa de highlights extraídos de los PDFs procesados.
    
    ### Filtros disponibles:
    - **pdf_hash**: Filtra por documento específico
    - **allow_cached**: Permite usar datos en caché
    
    ### Respuesta:
    Lista de highlights con:
    - Texto resaltado y contexto
    - Color y color_hex
    - Información de posición (página, línea)
    - Metadatos del PDF
    
    ### Casos de uso:
    1. Overview de todos los highlights: `GET /api/highlights`
    2. Highlights de un PDF: `GET /api/highlights?pdf_hash=abc123`
    3. Con datos en caché: `GET /api/highlights?allow_cached=true`
    """,
    response_model=List[HighlightResponse],
    responses={
        200: {
            "description": "Lista de highlights",
            "content": {
                "application/json": {
                    "example": [
                        {
                            "id": "550e8400-e29b-41d4-a716-446655440000",
                            "highlighted_text": "Design justice",
                            "embedded_text": "justice: Design justice is a field of theory",
                            "color": "interesante",
                            "color_hex": "#FFD400",
                            "source": "Design_Justice.pdf",
                            "page": 5,
                            "line_start": 120
                        }
                    ]
                }
            }
        },
        404: {"description": "No hay datos disponibles", "model": ErrorResponse}
    }
)
async def list_highlights(
    pdf_hash: Optional[str] = None,
    allow_cached: bool = False
):
    """
    Devuelve todos los highlights normalizados para pintar las cards.
    
    Args:
        pdf_hash: Opcional. Filtra highlights por hash del PDF.
        allow_cached: Permite datos cacheados sin procesamiento reciente.
    
    Returns:
        Lista de highlights con campos: id, highlighted_text, embedded_text, color, 
        color_hex, source, page, líneas, position_confidence, pdf_hash (si disponible).
    
    Filtrado:
        - Sin pdf_hash: Retorna TODOS los highlights de TODOS los PDFs
        - Con pdf_hash: Retorna solo highlights del PDF con ese hash
    """
    if not HAS_PROCESSED_PDFS and not allow_cached:
        raise http_error(404, "NO_DATA", "No hay datos. Procesa PDFs primero.")

    def try_load_highlights_json(path: str, label: str) -> Optional[List[Dict[str, Any]]]:
        try:
            return load_highlights_from_json(path)
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {}
            code = detail.get("error", {}).get("code")
            print(f"[WARN] Error leyendo JSON {label} ({path}) code={code}: {detail}")
            return None
        except Exception as exc:
            print(f"[WARN] Error leyendo JSON {label} ({path}): {exc}")
            return None

    # Fuente de verdad: highlights.json
    highlights = None
    if os.path.isfile(GENERATED_JSON_PATH):
        raw_json_highlights = try_load_highlights_json(GENERATED_JSON_PATH, "source")
        if raw_json_highlights is not None:
            # IMPORTANTE: Normalizar también los highlights del JSON
            highlights = [normalize_highlight_for_api(h) for h in raw_json_highlights]
    
    # Fallback: Excel (legacy)
    if highlights is None:
        if not os.path.isfile(GENERATED_EXCEL_PATH):
            raise http_error(404, "NO_DATA", "No hay datos disponibles. Procesa PDFs primero.")
        
        try:
            raw_highlights = extract_highlights_from_excel(GENERATED_EXCEL_PATH)
            highlights = [normalize_highlight_for_api(h) for h in raw_highlights]
        except HTTPException:
            raise
        except Exception as exc:
            raise http_error(500, "HIGHLIGHTS_ERROR", f"No se pudieron cargar los highlights: {exc}") from exc
    
    # Completar pdf_hash faltantes usando temp_pdfs si es posible
    if any(not h.get("pdf_hash") for h in highlights):
        try:
            from extraer_subrayados import get_pdf_hash

            temp_dir = "temp_pdfs"
            filename_to_hash: Dict[str, str] = {}
            if os.path.isdir(temp_dir):
                for filename in os.listdir(temp_dir):
                    filepath = os.path.join(temp_dir, filename)
                    if not os.path.isfile(filepath):
                        continue
                    try:
                        filename_to_hash[filename] = get_pdf_hash(filepath)
                    except Exception as exc:
                        print(f"[WARN] No se pudo calcular hash para {filename}: {exc}")

            if filename_to_hash:
                for highlight in highlights:
                    if highlight.get("pdf_hash"):
                        continue
                    source = (highlight.get("source") or highlight.get("article") or "").strip()
                    if not source:
                        continue
                    for filename, hash_val in filename_to_hash.items():
                        if source.startswith(filename) or filename in source:
                            highlight["pdf_hash"] = hash_val
                            break
        except Exception as exc:
            print(f"[WARN] No se pudieron completar pdf_hash: {exc}")

    # Filtrar por pdf_hash si se proporciona
    if pdf_hash:
        highlights = [h for h in highlights if h.get('pdf_hash') == pdf_hash]

    assignments = load_cluster_assignments()
    clusters = load_highlight_clusters()
    cluster_map = {
        str(cluster.get("id")): cluster
        for cluster in clusters
        if cluster.get("id")
    }
    assignment_map: Dict[str, str] = {}
    for item in assignments:
        highlight_id = str(item.get("highlight_id") or "").strip()
        cluster_id = str(item.get("cluster_id") or "").strip()
        if not highlight_id or not cluster_id:
            continue
        assignment_map[highlight_id] = cluster_id

    for highlight in highlights:
        highlight_id = str(highlight.get("id") or "")
        cluster_id = assignment_map.get(highlight_id)
        cluster = cluster_map.get(cluster_id) if cluster_id else None
        if cluster:
            highlight["cluster_id"] = cluster_id
            highlight["cluster_name"] = cluster.get("name")
            highlight["cluster_color"] = cluster.get("color")
        else:
            highlight.pop("cluster_id", None)
            highlight.pop("cluster_name", None)
            highlight.pop("cluster_color", None)

    return highlights


@app.get(
    "/api/highlights/search",
    tags=["Search"],
    summary="Búsqueda fuzzy y filtrado de highlights",
    description="""
    Búsqueda avanzada de highlights con fuzzy matching y filtros múltiples.
    
    ### Parámetros:
    - **q**: Texto de búsqueda (fuzzy matching con RapidFuzz)
    - **sources**: Filtrar por PDFs (separados por coma)
    - **colors**: Filtrar por colores (separados por coma)
    - **fuzzy_threshold**: Umbral de similitud (0-100, default: 80)
    - **group_by**: Agrupar por `upload_date`, `source` o `color`
    - **limit**: Máximo de resultados (default: 100)
    
    ### Algoritmo:
    1. Fuzzy matching con RapidFuzz (ratio + partial_ratio)
    2. Filtrado por source y color
    3. Agrupación temporal o por categoría
    4. Ordenamiento por relevancia
    
    ### Ejemplos:
    - Buscar "design justice": `?q=design justice`
    - Por color: `?colors=interesante,término clave`
    - Por PDF: `?sources=Design_Justice.pdf`
    - Combinado: `?q=bias&colors=buscar&fuzzy_threshold=70`
    """,
    responses={
        200: {
            "description": "Resultados de búsqueda",
            "content": {
                "application/json": {
                    "example": {
                        "results": [
                            {
                                "id": "550e8400",
                                "highlighted_text": "design justice",
                                "score": 95,
                                "color": "interesante"
                            }
                        ],
                        "total": 15,
                        "query_time_ms": 12.5
                    }
                }
            }
        }
    }
)
async def search_highlights(
    q: str = "",
    sources: Optional[str] = None,
    colors: Optional[str] = None,
    fuzzy_threshold: int = 80,
    group_by: str = "upload_date",
    limit: int = 100
):
    start_time = time.perf_counter()

    if fuzzy_threshold < 0 or fuzzy_threshold > 100:
        raise http_error(400, "INVALID_THRESHOLD", "fuzzy_threshold debe estar entre 0 y 100.")

    if group_by and group_by != "upload_date":
        raise http_error(400, "INVALID_GROUP_BY", "group_by soportado: upload_date.")

    if limit <= 0:
        limit = 1
    if limit > 100:
        limit = 100

    parsed = parse_search_query(q or "")
    query = parsed.get("query", "")
    show_all_colors = bool(parsed.get("show_all_colors"))

    sources_list = parse_csv_param(sources)
    sources_list.extend(parsed.get("sources", []))
    colors_list = parse_csv_param(colors)
    colors_list.extend(parsed.get("colors", []))

    seen_sources = set()
    sources_final: List[str] = []
    for src in sources_list:
        key = src.strip().lower()
        if not key or key in seen_sources:
            continue
        seen_sources.add(key)
        sources_final.append(src.strip())

    seen_colors = set()
    colors_final: List[str] = []
    for color in colors_list:
        if not color:
            continue
        canonical = canonicalize_color(color)
        key = normalize_color_key(canonical)
        if key in seen_colors:
            continue
        seen_colors.add(key)
        colors_final.append(canonical)

    highlights = await list_highlights(allow_cached=True)

    def matches_source(highlight: Dict[str, Any]) -> bool:
        if not sources_final:
            return True
        source_val = str(highlight.get("source") or highlight.get("article") or "").strip()
        source_key = source_val.lower()
        if not source_key:
            return False
        return any(src.lower() in source_key for src in sources_final)

    def matches_color(highlight: Dict[str, Any]) -> bool:
        if not colors_final:
            return True
        color_val = str(highlight.get("color") or "").strip()
        color_key = normalize_color_key(color_val)
        return any(color_key == normalize_color_key(c) for c in colors_final)

    filtered = [h for h in highlights if matches_source(h) and matches_color(h)]

    if query:
        scored = fuzzy_search_highlights(query, filtered, threshold=fuzzy_threshold)
    else:
        scored = [dict(h, relevance_score=1.0) for h in filtered]

    limited = scored[:limit]
    results: List[Dict[str, Any]] = []

    for highlight in limited:
        highlighted_text = str(
            highlight.get("highlighted_text")
            or highlight.get("text")
            or highlight.get("display_text")
            or ""
        )
        embedded_text = str(
            highlight.get("embedded_text")
            or highlight.get("embedding_text")
            or highlighted_text
        )
        match_query = query if query else highlighted_text
        match_context = extract_match_context(match_query, embedded_text)
        if not match_context.get("match") and highlighted_text:
            match_context = extract_match_context(highlighted_text, embedded_text)
        results.append(
            {
                "id": str(highlight.get("id") or ""),
                "match": match_context.get("match", ""),
                "context": match_context.get("context", ""),
                "highlighted_text": highlighted_text,
                "embedded_text": embedded_text,
                "color": highlight.get("color"),
                "color_hex": highlight.get("color_hex"),
                "source": highlight.get("source") or highlight.get("article") or "",
                "page": highlight.get("page"),
                "relevance_score": highlight.get("relevance_score"),
                "upload_date": highlight.get("upload_date")
            }
        )

    grouped_results = group_by_upload_date(results) if group_by == "upload_date" else []
    total = sum(group.get("count", 0) for group in grouped_results)
    query_time_ms = int((time.perf_counter() - start_time) * 1000)

    return {
        "grouped_results": grouped_results,
        "total": total,
        "total_groups": len(grouped_results),
        "filters_applied": {
            "query": query,
            "sources": sources_final,
            "colors": colors_final,
            "fuzzy_threshold": fuzzy_threshold,
            "group_by": group_by,
            "limit": limit,
            "show_all_colors": show_all_colors
        },
        "query_time_ms": query_time_ms
    }





@app.post("/api/clusters")
async def create_cluster(payload: Optional[Dict[str, Any]] = None):
    clusters = load_highlight_clusters()
    name = (payload or {}).get("name")
    if not name:
        name = f"Cluster {len(clusters) + 1}"
    color = (payload or {}).get("color") or "#FFD500"
    existing_ids = {str(cluster.get("id") or "") for cluster in clusters}
    cluster_id = f"cluster_{uuid4().hex[:8]}"

    while cluster_id in existing_ids:
        cluster_id = f"cluster_{uuid4().hex[:8]}"
    cluster = {
        "id": cluster_id,
        "name": str(name).strip() or f"Cluster {len(clusters) + 1}",
        "color": str(color).strip() or "#FFD500",
        "created_at": utc_iso_timestamp(datetime.now(timezone.utc))
    }
    clusters.append(cluster)
    save_highlight_clusters(clusters)
    return cluster


@app.get("/api/clusters")
async def list_clusters():
    clusters = load_highlight_clusters()
    assignments = load_cluster_assignments()
    counts: Dict[str, int] = {}
    for item in assignments:
        cluster_id = item.get("cluster_id")
        if not cluster_id:
            continue
        counts[cluster_id] = counts.get(cluster_id, 0) + 1
    return {
        "clusters": [
            {
                **cluster,
                "count": counts.get(cluster.get("id"), 0)
            }
            for cluster in clusters
        ]
    }


@app.get("/api/clusters/{cluster_id}")
async def get_cluster(cluster_id: str):
    clusters = load_highlight_clusters()
    cluster = next((item for item in clusters if item.get("id") == cluster_id), None)
    if not cluster:
        raise http_error(404, "CLUSTER_NOT_FOUND", "Cluster no encontrado.")
    assignments = load_cluster_assignments()
    highlight_ids: List[str] = []
    seen = set()
    for item in assignments:
        if item.get("cluster_id") != cluster_id:
            continue
        highlight_id = item.get("highlight_id")
        if not highlight_id or highlight_id in seen:
            continue
        seen.add(highlight_id)
        highlight_ids.append(str(highlight_id))
    return {
        "cluster": cluster,
        "highlight_ids": highlight_ids
    }


@app.put("/api/clusters/{cluster_id}")
async def update_cluster(cluster_id: str, payload: Optional[Dict[str, Any]] = None):
    clusters = load_highlight_clusters()
    cluster = next((item for item in clusters if item.get("id") == cluster_id), None)
    if not cluster:
        raise http_error(404, "CLUSTER_NOT_FOUND", "Cluster no encontrado.")
    name = (payload or {}).get("name")
    color = (payload or {}).get("color")
    if name is not None:
        trimmed = str(name).strip()
        if trimmed:
            cluster["name"] = trimmed
    if color is not None:
        trimmed = str(color).strip()
        if trimmed:
            cluster["color"] = trimmed
    save_highlight_clusters(clusters)
    return cluster


@app.delete("/api/clusters/{cluster_id}")
async def delete_cluster(cluster_id: str):
    clusters = load_highlight_clusters()
    if not any(item.get("id") == cluster_id for item in clusters):
        raise http_error(404, "CLUSTER_NOT_FOUND", "Cluster no encontrado.")
    clusters = [item for item in clusters if item.get("id") != cluster_id]
    save_highlight_clusters(clusters)
    assignments = load_cluster_assignments()
    before = len(assignments)
    assignments = [item for item in assignments if item.get("cluster_id") != cluster_id]
    save_cluster_assignments(assignments)
    return {
        "deleted": True,
        "removed_assignments": before - len(assignments)
    }


@app.post("/api/clusters/{cluster_id}/highlights")
async def assign_cluster_highlights(cluster_id: str, payload: Optional[Dict[str, Any]] = None):
    clusters = load_highlight_clusters()
    if not any(item.get("id") == cluster_id for item in clusters):
        raise http_error(404, "CLUSTER_NOT_FOUND", "Cluster no encontrado.")
    highlight_ids_raw = (payload or {}).get("highlight_ids", [])
    if not isinstance(highlight_ids_raw, list):
        highlight_ids_raw = []
    highlight_ids = dedupe_preserve_order(
        [str(hid).strip() for hid in highlight_ids_raw if str(hid).strip()]
    )
    if not highlight_ids:
        return {"cluster_id": cluster_id, "moved_count": 0}
    remove = bool((payload or {}).get("remove"))
    assignments = load_cluster_assignments()
    if remove:
        before = len(assignments)
        assignments = [
            item for item in assignments
            if not (
                item.get("cluster_id") == cluster_id and
                str(item.get("highlight_id") or "") in highlight_ids
            )
        ]
        save_cluster_assignments(assignments)
        return {"cluster_id": cluster_id, "removed_count": before - len(assignments)}
    assignments = [
        item for item in assignments
        if str(item.get("highlight_id") or "") not in highlight_ids
    ]
    for highlight_id in highlight_ids:
        assignments.append({"cluster_id": cluster_id, "highlight_id": highlight_id})
    save_cluster_assignments(assignments)
    return {"cluster_id": cluster_id, "moved_count": len(highlight_ids)}


@app.post("/api/spaces")
async def create_space(payload: Optional[Dict[str, Any]] = None):
    spaces = load_spaces()
    name = (payload or {}).get("name")
    if not name:
        name = f"Space {len(spaces) + 1}"
    space = {
        "id": f"space_{len(spaces) + 1}",
        "name": name,
        "created_at": datetime.utcnow().isoformat() + "Z"
    }
    spaces.append(space)
    save_spaces(spaces)
    return space


@app.post("/api/spaces/{space_id}/highlights")
async def assign_highlights(space_id: str, payload: Optional[Dict[str, Any]] = None):
    spaces = load_spaces()
    if not any(space.get("id") == space_id for space in spaces):
        raise HTTPException(status_code=404, detail="Space not found")
    highlight_ids = (payload or {}).get("highlight_ids", [])
    assignments = load_space_assignments()
    for highlight_id in highlight_ids:
        assignments.append({"space_id": space_id, "highlight_id": highlight_id})
    save_space_assignments(assignments)
    return {"space_id": space_id, "moved_count": len(highlight_ids)}


@app.get("/api/spaces/{space_id}/highlights")
async def list_space_highlights(space_id: str):
    spaces = load_spaces()
    if not any(space.get("id") == space_id for space in spaces):
        raise HTTPException(status_code=404, detail="Space not found")
    assignments = load_space_assignments()
    highlight_ids: List[str] = []
    seen = set()
    for item in assignments:
        if item.get("space_id") != space_id:
            continue
        highlight_id = item.get("highlight_id")
        if not highlight_id or highlight_id in seen:
            continue
        seen.add(highlight_id)
        highlight_ids.append(str(highlight_id))
    return {"space_id": space_id, "highlight_ids": highlight_ids}


@app.get("/api/spaces")
async def list_spaces():
    spaces = load_spaces()
    assignments = load_space_assignments()
    counts: Dict[str, int] = {}
    for item in assignments:
        space_id = item.get("space_id")
        if not space_id:
            continue
        counts[space_id] = counts.get(space_id, 0) + 1
    return {
        "spaces": [
            {
                **space,
                "count": counts.get(space.get("id"), 0)
            }
            for space in spaces
        ]
    }


# ============================================================================
# ARXIV RELATED ARTICLES ENDPOINT (PRD-0905)
# ============================================================================

@app.post("/api/arxiv/related-articles", response_model=ArxivResponse)
async def get_arxiv_related_articles(request: ArxivRequest):
    """
    Busca artículos relacionados en arXiv basándose en textos de highlights.
    
    Usa Phi-4 para generar una query optimizada a partir de los textos,
    luego consulta la API de arXiv y retorna máx 5 papers.
    
    Soporta caching de 24 horas para reducir llamadas a arXiv.
    """
    texts = request.texts or []
    cluster_id = request.cluster_id
    
    # Si se proporciona cluster_id, obtener los textos de ese cluster
    if cluster_id and not texts:
        try:
            all_highlights = load_highlights_from_json(GENERATED_JSON_PATH)
            cluster_highlights = [
                h for h in all_highlights 
                if h.get("cluster_id") == cluster_id
            ]
            texts = [
                h.get("highlighted_text") or h.get("embedded_text", "")
                for h in cluster_highlights
                if h.get("highlighted_text") or h.get("embedded_text")
            ]
        except Exception as e:
            print(f"[arXiv] Error loading cluster highlights: {e}")
            texts = []
    
    if not texts:
        raise http_error(400, "NO_TEXTS", "Se requiere al menos un texto o cluster_id válido")
    
    # Limitar a 10 textos para no sobrecargar el modelo
    texts = texts[:10]
    
    try:
        # 1. Generar query con Phi-4
        search_query = phi4_service.generate_search_query(texts)
        
        if not search_query:
            raise http_error(500, "QUERY_GENERATION_FAILED", "No se pudo generar la query de búsqueda")
        
        # 2. Consultar arXiv
        papers = arxiv_service.query_arxiv(search_query, max_results=5)
        
        # 3. Verificar si los resultados vienen de cache
        cached = arxiv_service._load_from_cache(search_query) is not None
        
        return ArxivResponse(
            papers=[
                ArxivPaper(
                    title=p.title,
                    abstract=p.abstract,
                    authors=p.authors,
                    keywords=p.keywords,
                    url=p.url
                )
                for p in papers
            ],
            query_used=search_query,
            cached=cached
        )
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"[arXiv] Error: {e}")
        raise http_error(500, "ARXIV_ERROR", f"Error buscando en arXiv: {str(e)}")


def load_yellow_highlights_from_generated_excel() -> List[Dict[str, str]]:
    """
    Carga highlights 'Interesante' y 'Ejemplo' para embeddings.
    Lee desde JSON si está disponible, fallback a Excel.
    """
    # Prioridad 1: JSON
    if os.path.isfile(GENERATED_JSON_PATH):
        try:
            all_highlights = load_highlights_from_json(GENERATED_JSON_PATH)
            collected: List[Dict[str, str]] = []
            for h in all_highlights:
                color_val = str(h.get("color") or "").strip().lower()
                # Filtrar solo Interesante y Ejemplo (con aliases)
                if color_val in ("interesante", "amarillo", "ejemplo", "gris"):
                    collected.append({
                        "id": h.get("id", ""),
                        "text": h.get("highlighted_text") or h.get("embedded_text", ""),
                        "color": color_val
                    })
            return collected
        except Exception as exc:
            print(f"[WARN] Error leyendo JSON para embeddings, fallback a Excel: {exc}")
    
    # Fallback: Excel (legacy)
    if not os.path.isfile(GENERATED_EXCEL_PATH):
        raise http_error(404, "NO_DATA", "No hay datos disponibles. Procesa PDFs primero.")
    
    wb = openpyxl.load_workbook(GENERATED_EXCEL_PATH, read_only=True)
    collected: List[Dict[str, str]] = []
    for ws in wb.worksheets:
        headers = [str(cell.value).strip().lower() if cell.value else "" for cell in next(ws.iter_rows(min_row=1, max_row=1))]
        try:
            color_idx = headers.index("color")
            texto_idx = headers.index("texto")
        except ValueError:
            continue
        for row in ws.iter_rows(min_row=2):
            color_val = str(row[color_idx].value or "").strip()
            if color_val.lower() not in ("interesante", "amarillo"):
                continue
            text_raw = str(row[texto_idx].value or "").strip()
            cleaned = re.sub(r"^\s*\[\d+(?:\.\d+)?\]\s*", "", text_raw).strip()
            if cleaned:
                collected.append({"id": f"{ws.title}-{len(collected)}", "text": cleaned, "color": color_val})
    wb.close()
    return collected


def compute_similarity_scores(
    term: str, 
    highlights: List[Dict[str, str]],
    color_filter: Optional[str] = None,  # IMP-BE-0102
    term_embedding: Optional[Any] = None  # IMP-BE-0103
) -> List[Tuple[Dict[str, str], float]]:
    """
    Calcula scores de similitud usando caché de embeddings si existe (PF-0004).
    Fallback a cálculo completo si no hay caché.
    
    color_filter: Filtrar highlights por color antes de calcular (IMP-BE-0102)
    term_embedding: Embedding pre-calculado del término para reutilizar (IMP-BE-0103)
    """
    # Filtrar por color si se especifica (IMP-BE-0102) con alias (amarillo ≡ interesante, gris ≡ ejemplo)
    if color_filter:
        color_filter_lc = color_filter.lower()
        target_colors = {color_filter_lc} | set(COLOR_ALIASES.get(color_filter_lc, set()))
        original_count = len(highlights)
        highlights = [
            h for h in highlights
            if h.get('color', '').lower() in target_colors
        ]
        print(f'[color_filter] Filtrado {color_filter}: {len(highlights)}/{original_count} highlights (aliases={target_colors})')
    
    cache_path_npy = os.path.join(GENERATED_DIR, 'highlights_embeddings.npy')
    cache_path_json = os.path.join(GENERATED_DIR, 'highlights_metadata.json')
    
    # Intentar cargar caché (PF-0004 + PF-0006)
    if os.path.exists(cache_path_npy) and os.path.exists(cache_path_json):
        try:
            print(f'[cache] Cargando embeddings desde caché...')
            embeddings = np.load(cache_path_npy)
            
            # Validar dimensiones (PF-0006)
            if embeddings.ndim != 2:
                raise ValueError(f'Embeddings debe ser matriz 2D, es {embeddings.ndim}D')
            if embeddings.shape[1] != 1024:
                raise ValueError(f'Dimensión incorrecta: {embeddings.shape[1]} (esperado 1024)')
            
            with open(cache_path_json, 'r') as f:
                metadata = json.load(f)
            
            # Validar estructura de metadata (PF-0006)
            if 'highlights' not in metadata:
                raise ValueError('Metadata sin campo highlights')
            
            cached_highlights = metadata['highlights']
            
            # Validar coherencia (PF-0006)
            if len(cached_highlights) != embeddings.shape[0]:
                raise ValueError(f'Incoherencia: {len(cached_highlights)} highlights pero {embeddings.shape[0]} embeddings')
            
            print(f'[cache] Caché cargado con {len(cached_highlights)} highlights')
            
            # Calcular embedding del término (IMP-BE-0103: reutilizar si ya calculado)
            if term_embedding is None:
                encoder = get_encoder()
                
                def term_to_sentence(t: str) -> str:
                    txt = t.strip()
                    if any(p in txt for p in (".", "!", "?")) and len(txt.split()) > 6:
                        return txt[:MAX_TERM_SENTENCE_LEN]
                    return f"{txt}. Describe el concepto y sus usos en contexto."[:MAX_TERM_SENTENCE_LEN]
                
                term_query = term_to_sentence(term)
                term_embedding = encoder.encode(term_query, normalize_embeddings=True)
                print(f'[cache] term_embedding calculado para "{term}"')
            else:
                print(f'[cache] Reutilizando term_embedding pre-calculado')
            
            # Similitud coseno: dot product de embeddings normalizados
            scores = np.dot(embeddings, term_embedding)
            
            # Emparejar highlights con scores
            result = []
            for cached_h, score in zip(cached_highlights, scores):
                # Buscar highlight en la lista original por id
                matching = next((h for h in highlights if h.get('id') == cached_h.get('id')), None)
                if matching:
                    result.append((matching, float(score)))
            
            # Ordenar por score descendente
            result.sort(key=lambda x: x[1], reverse=True)
            return result
            
        except json.JSONDecodeError as e:
            print(f'[cache] ERROR: JSON corrupto ({e}), usando fallback sin caché')
            # Continuar con fallback
        except ValueError as e:
            print(f'[cache] ERROR: Caché inválido ({e}), usando fallback sin caché')
            # Continuar con fallback
        except Exception as e:
            print(f'[cache] ERROR inesperado cargando caché ({e}), usando fallback sin caché')
            # Continuar con fallback
    
    # FALLBACK: comportamiento original sin caché
    print('[cache] Caché no disponible, calculando embeddings...')
    
    try:
        from sentence_transformers import util  # type: ignore
    except Exception:
        print("[group-highlights] fallback=sequence-matcher (sentence_transformers no disponible)")
        return [(h, SequenceMatcher(None, term.lower(), h.get("text", "").lower()).ratio()) for h in highlights]

    try:
        # Usar singletons en vez de crear instancias nuevas (PF-0002)
        encoder = get_encoder()
        reranker = get_reranker()
    except Exception:
        print("[group-highlights] fallback=sequence-matcher (modelos BGE no cargaron)")
        return [(h, SequenceMatcher(None, term.lower(), h.get("text", "").lower()).ratio()) for h in highlights]

    def term_to_sentence(t: str) -> str:
        txt = t.strip()
        # Si ya parece frase, úsala.
        if any(p in txt for p in (".", "!", "?")) and len(txt.split()) > 6:
            return txt[:MAX_TERM_SENTENCE_LEN]
        return f"{txt}. Describe el concepto y sus usos en contexto."[:MAX_TERM_SENTENCE_LEN]

    term_query = term_to_sentence(term)
    
    # IMP-BE-0302: Usar embedding_text con fallback a text/display_text
    passages = []
    for h in highlights:
        text_to_embed = h.get('embedding_text') or h.get('text', '') or h.get('display_text', '')
        passages.append(text_to_embed)
    
    emb_query = encoder.encode(term_query, normalize_embeddings=True, convert_to_tensor=True)
    emb_passages = encoder.encode(passages, normalize_embeddings=True, convert_to_tensor=True)
    hits = util.semantic_search(emb_query, emb_passages, top_k=min(DEFAULT_TOP_K, len(passages)))[0]
    candidates = [(highlights[hit["corpus_id"]], float(hit["score"])) for hit in hits]

    pairs = [[term_query, c[0].get("text", "")] for c in candidates]
    rerank_scores = reranker.predict(pairs)
    reranked = list(zip(candidates, rerank_scores))
    reranked.sort(key=lambda item: float(item[1]), reverse=True)
    final: List[Tuple[Dict[str, str], float]] = []
    for (h, _), rr_score in reranked:
        try:
            score = float(rr_score)
            prob = 1.0 / (1.0 + (2.718281828459045 ** (-score)))  # sigmoid
        except Exception:
            prob = 0.0
        final.append((h, prob))
    return final


def calculate_block_status(highlights: List) -> str:
    """
    Determina status de un bloque según número de highlights (IMP-BE-0103).
    assigned: ≥2 highlights
    empty: <2 highlights
    """
    return 'assigned' if len(highlights) >= 2 else 'empty'


SEARCH_COLOR_ALIASES = {
    "yell": "Interesante",
    "yellow": "Interesante",
    "interesa": "Interesante",
    "interesante": "Interesante",
    "term": "Término clave",
    "green": "Término clave",
    "exam": "Ejemplo",
    "gray": "Ejemplo",
    "search": "Buscar",
    "red": "Buscar"
}


def parse_search_query(q: str) -> Dict[str, Any]:
    if not q:
        return {"query": "", "sources": [], "colors": [], "show_all_colors": False}

    mention_re = re.compile(r"@([^\s]+)")
    sources: List[str] = []
    colors: List[str] = []
    show_all_colors = False
    seen_sources = set()

    for raw in mention_re.findall(q):
        cleaned = raw.strip().strip(".,;:!?()[]{}<>\"'")
        if not cleaned:
            continue
        key = cleaned.lower()
        if key == "color":
            show_all_colors = True
            continue
        color = SEARCH_COLOR_ALIASES.get(key)
        if color:
            if color not in colors:
                colors.append(color)
            continue
        if key not in seen_sources:
            seen_sources.add(key)
            sources.append(cleaned)

    cleaned_query = mention_re.sub("", q)
    cleaned_query = re.sub(r"\s+", " ", cleaned_query).strip()
    return {"query": cleaned_query, "sources": sources, "colors": colors, "show_all_colors": show_all_colors}


def parse_csv_param(value: Optional[str]) -> List[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def normalize_color_key(value: str) -> str:
    import unicodedata

    normalized = unicodedata.normalize("NFD", value.strip().lower())
    return re.sub(r"[\u0300-\u036f]", "", normalized)


def canonicalize_color(value: str) -> str:
    key = normalize_color_key(value)
    alias = SEARCH_COLOR_ALIASES.get(key)
    return alias or value.strip()


def fuzzy_search_highlights(
    query: str,
    highlights: List[Dict[str, Any]],
    threshold: int = 80
) -> List[Dict[str, Any]]:
    if not query:
        return [dict(h, relevance_score=1.0) for h in highlights]

    query_norm = query.strip().lower()
    results: List[Dict[str, Any]] = []

    for highlight in highlights:
        highlight_text = str(
            highlight.get("highlighted_text")
            or highlight.get("text")
            or highlight.get("display_text")
            or ""
        )
        embedded_text = str(
            highlight.get("embedded_text")
            or highlight.get("embedding_text")
            or ""
        )
        candidates = []
        if highlight_text:
            candidates.append(highlight_text)
        if embedded_text and embedded_text != highlight_text:
            candidates.append(embedded_text)

        best_score = 0.0
        for text in candidates:
            score = float(fuzz.partial_ratio(query_norm, text.lower()))
            if score > best_score:
                best_score = score

        if best_score >= threshold:
            item = dict(highlight)
            item["relevance_score"] = best_score / 100.0
            results.append(item)

    results.sort(key=lambda item: item.get("relevance_score", 0), reverse=True)
    return results


def extract_match_context(query: str, embedded_text: str) -> Dict[str, str]:
    if not query or not embedded_text:
        return {"match": "", "context": ""}

    query_clean = query.strip()
    if not query_clean:
        return {"match": "", "context": ""}

    lower_text = embedded_text.lower()
    lower_query = query_clean.lower()
    idx = lower_text.find(lower_query)
    if idx == -1:
        return {"match": "", "context": ""}

    start = idx
    end = idx + len(query_clean)
    while end < len(embedded_text):
        ch = embedded_text[end]
        if ch in ".!?":
            end += 1
            break
        end += 1

    match = embedded_text[start:end].strip()
    context = embedded_text[end:].strip()

    if len(context) > 150:
        cutoff = context[:150]
        last_space = cutoff.rfind(" ")
        if last_space > 0:
            cutoff = cutoff[:last_space]
        context = cutoff.rstrip() + "..."

    return {"match": match, "context": context}


def group_by_upload_date(highlights: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    def parse_upload_date(value: str) -> Optional[datetime]:
        if not value:
            return None
        cleaned = value.strip()
        try:
            if len(cleaned) == 10:
                return datetime.strptime(cleaned, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            cleaned = cleaned.replace("Z", "+00:00")
            parsed = datetime.fromisoformat(cleaned)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except Exception:
            return None

    def score_value(item: Dict[str, Any]) -> float:
        raw = item.get("relevance_score")
        try:
            return float(raw)
        except Exception:
            return 0.0

    def label_for_date(date_value: datetime.date) -> str:
        today = datetime.now(timezone.utc).date()
        delta_days = (today - date_value).days
        if delta_days <= 0:
            return "Added today"
        if delta_days == 1:
            return "Added yesterday"
        if delta_days < 7:
            return f"Added {delta_days} days ago"
        if delta_days < 30:
            weeks = max(1, delta_days // 7)
            return f"Added {weeks} week{'s' if weeks != 1 else ''} ago"
        months = max(1, delta_days // 30)
        return f"Added {months} month{'s' if months != 1 else ''} ago"

    buckets: Dict[str, List[Dict[str, Any]]] = {}
    unknown: List[Dict[str, Any]] = []

    for highlight in highlights:
        upload_date = str(highlight.get("upload_date") or "").strip()
        parsed = parse_upload_date(upload_date)
        if not parsed:
            unknown.append(highlight)
            continue
        date_key = parsed.date().isoformat()
        buckets.setdefault(date_key, []).append(highlight)

    groups: List[Dict[str, Any]] = []
    for date_key in sorted(buckets.keys(), reverse=True):
        items = sorted(buckets[date_key], key=score_value, reverse=True)
        date_obj = datetime.strptime(date_key, "%Y-%m-%d").date()
        groups.append(
            {
                "date_label": label_for_date(date_obj),
                "upload_date": date_key,
                "count": len(items),
                "highlights": items
            }
        )

    if unknown:
        unknown_sorted = sorted(unknown, key=score_value, reverse=True)
        groups.append(
            {
                "date_label": "Unknown date",
                "upload_date": None,
                "count": len(unknown_sorted),
                "highlights": unknown_sorted
            }
        )

    return groups


@app.post("/api/group-highlights")
async def group_highlights(payload: Request):
    try:
        body = await payload.json()
        data = GroupHighlightsPayload(**body)
    except ValidationError as exc:
        raise http_error(400, "INVALID_INPUT", exc.errors().__str__())
    except Exception:
        raise http_error(400, "INVALID_INPUT", "Cuerpo JSON inválido.")

    term = data.term.strip()
    format_ver = data.format
    
    # IMP-BE-0103: Bifurcación v1/v2
    if format_ver == 'v2':
        # === FORMATO V2: Definitions + Examples separados ===
        
        # Cargar TODOS los highlights (amarillos + grises)
        if data.highlights is None:
            all_highlights = load_highlights_by_colors(['interesante', 'ejemplo'])
        else:
            all_highlights = [
                {
                    "id": str(h.get("id") or idx),
                    "text": str(h.get("text") or "").strip(),
                    "color": str(h.get("color") or "").strip(),
                }
                for idx, h in enumerate(data.highlights)
                if str(h.get("text") or "").strip()
            ]
        
        if not all_highlights:
            return {
                "term": term,
                "definitions": [],
                "examples": [],
                "status_definitions": "empty",
                "status_examples": "empty",
                "description": None,
                "matched_count": {"definitions": 0, "examples": 0, "total": 0},
                "message": "No hay highlights disponibles"
            }
        
        # Calcular term_embedding UNA SOLA VEZ (IMP-BE-0103 optimization)
        encoder = get_encoder()
        def term_to_sentence(t: str) -> str:
            txt = t.strip()
            if any(p in txt for p in (".", "!", "?")) and len(txt.split()) > 6:
                return txt[:MAX_TERM_SENTENCE_LEN]
            return f"{txt}. Describe el concepto y sus usos en contexto."[:MAX_TERM_SENTENCE_LEN]
        
        term_query = term_to_sentence(term)
        term_embedding = encoder.encode(term_query, normalize_embeddings=True)
        print(f'[group_highlights] term_embedding calculado UNA vez para "{term}"')
        
        # Calcular DEFINITIONS (reutilizando term_embedding)
        defs_scored = compute_similarity_scores(term, all_highlights, color_filter='interesante', term_embedding=term_embedding)
        defs_filtered = [(h, s) for h, s in defs_scored if s >= DEFAULT_THRESHOLD_DEFINITIONS]
        defs_filtered.sort(key=lambda x: x[1], reverse=True)
        # IMP-UI-0303: Incluir embedding_text si existe
        definitions = [
            {
                "id": h["id"], 
                "text": h["text"], 
                "color": h["color"], 
                "score": float(s),
                "embedding_text": h.get("embedding_text")  # IMP-UI-0303
            } 
            for h, s in defs_filtered[:DEFAULT_TOP_K_DEFINITIONS]
        ]
        
        # Calcular EXAMPLES (reutilizando term_embedding)
        exs_scored = compute_similarity_scores(term, all_highlights, color_filter='ejemplo', term_embedding=term_embedding)
        exs_filtered = [(h, s) for h, s in exs_scored if s >= DEFAULT_THRESHOLD_EXAMPLES]
        exs_filtered.sort(key=lambda x: x[1], reverse=True)
        # IMP-UI-0303: Incluir embedding_text si existe
        examples = [
            {
                "id": h["id"], 
                "text": h["text"], 
                "color": h["color"], 
                "score": float(s),
                "embedding_text": h.get("embedding_text")  # IMP-UI-0303
            } 
            for h, s in exs_filtered[:DEFAULT_TOP_K_EXAMPLES]
        ]
        
        # Calcular status por bloque
        status_defs = calculate_block_status(definitions)
        status_exs = calculate_block_status(examples)
        
        # Generar description solo si definitions assigned
        description = None
        if status_defs == 'assigned' and definitions:
            joined = " ".join(item["text"].rstrip(".") for item in definitions)
            description = joined if joined.endswith(".") else f"{joined}."
        
        # Construir response v2
        response = {
            "term": term,
            "definitions": definitions,
            "examples": examples,
            "status_definitions": status_defs,
            "status_examples": status_exs,
            "description": description,
            "matched_count": {
                "definitions": len(definitions),
                "examples": len(examples),
                "total": len(definitions) + len(examples)
            }
        }
        
        # Message solo si ambos bloques vacíos
        if status_defs == 'empty' and status_exs == 'empty':
            response['message'] = 'Sin coincidencias para este término'
        
        return response
    
    else:
        # === FORMATO V1: Retrocompatibilidad (comportamiento original) ===
        highlights_input = data.highlights

        if highlights_input is None:
            highlights = load_yellow_highlights_from_generated_excel()
        else:
            highlights = [
                {
                    "id": str(h.get("id") or idx),
                    "text": str(h.get("text") or "").strip(),
                    "color": str(h.get("color") or "").strip(),
                }
                for idx, h in enumerate(highlights_input)
                if str(h.get("text") or "").strip()
            ]

        if not highlights:
            return {
                "term": term,
                "highlights": [],
                "description": "",
                "scores": [],
                "matched_count": 0,
                "message": "No hay highlights amarillos disponibles."
            }

        scored = compute_similarity_scores(term, highlights)
        threshold = DEFAULT_THRESHOLD_EMBED if "sentence_transformers" in sys.modules else DEFAULT_THRESHOLD_FALLBACK
        matches = [(h, s) for h, s in scored if s >= threshold]
        matches.sort(key=lambda pair: pair[1], reverse=True)
        selected = [{"id": h["id"], "text": h["text"], "color": h["color"], "score": score} for h, score in matches[: data.top_k]]
        description = ""
        if selected:
            joined = " ".join(item["text"].rstrip(".") for item in selected)
            description = joined if joined.endswith(".") else f"{joined}."

        return {
            "term": term,
            "highlights": selected,
            "description": description,
            "scores": [item["score"] for item in selected],
            "matched_count": len(selected),
            "message": "OK" if selected else "Sin coincidencias por encima del umbral."
        }


@app.put("/api/keyterms/{term_id}")
async def save_keyterm(term_id: str, payload: Request):
    try:
        body = await payload.json()
        data = KeyTermSavePayload(**body)
    except ValidationError as exc:
        raise http_error(400, "INVALID_INPUT", exc.errors().__str__())
    except Exception:
        raise http_error(400, "INVALID_INPUT", "Cuerpo JSON inválido.")

    state = load_keyterms_state()
    entry = state.get(term_id, {})
    if data.description is not None:
        entry["description"] = data.description
    if data.highlights is not None:
        entry["highlights"] = data.highlights
    entry["updated_at"] = entry.get("updated_at") or ""
    state[term_id] = entry
    save_keyterms_state(state)

    return {"id": term_id, "description": entry.get("description", ""), "highlights": entry.get("highlights", [])}


@app.get("/api/download-excel")
async def download_excel():
    if not os.path.isfile(GENERATED_EXCEL_PATH):
        raise http_error(404, "EXCEL_NOT_FOUND", "No hay Excel disponible. Procesa PDFs primero.")
    enriched_path = build_traceability_export(GENERATED_EXCEL_PATH)
    return FileResponse(
        enriched_path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename="resumen_highlights_trazabilidad.xlsx",
    )


@app.get(
    "/api/source/list",
    tags=["Sources"],
    summary="Listar sources procesados",
    description="""
    Devuelve la lista de PDFs procesados con su hash y número de highlights.

    ### Respuesta:
    - `pdf_hash`: Hash MD5 del PDF (si está disponible)
    - `source`: Nombre del PDF
    - `highlight_count`: Cantidad de highlights asociados
    """,
    response_model=SourceListResponse
)
async def list_sources():
    try:
        highlights = await list_highlights(allow_cached=True)
    except HTTPException as exc:
        if exc.status_code == 404:
            return {"sources": []}
        raise

    sources_map: Dict[str, Dict[str, Any]] = {}
    for highlight in highlights:
        source_name = str(highlight.get("source") or highlight.get("article") or "").strip()
        if not source_name:
            continue
        pdf_hash = highlight.get("pdf_hash")
        entry = sources_map.get(source_name)
        if not entry:
            entry = {
                "pdf_hash": pdf_hash,
                "source": source_name,
                "highlight_count": 0
            }
            sources_map[source_name] = entry
        if not entry.get("pdf_hash") and pdf_hash:
            entry["pdf_hash"] = pdf_hash
        entry["highlight_count"] += 1

    sources_list = sorted(
        sources_map.values(),
        key=lambda item: str(item.get("source") or "").lower()
    )

    return {"sources": sources_list}


@app.get('/api/document/{pdf_hash}/full-structure')
async def get_document_structure(pdf_hash: str):
    """
    Retorna estructura completa del PDF identificado por hash.
    
    Args:
        pdf_hash: MD5 hash del PDF
    
    Returns:
        JSON con estructura completa (pages, blocks, lines, spans)
    
    Raises:
        404: Si PDF no existe
        500: Si extracción falla
    """
    try:
        from extraer_subrayados import extract_full_text_structure, get_pdf_hash
        
        # Buscar PDF en temp_pdfs que coincida con hash
        temp_dir = 'temp_pdfs'
        pdf_path = None
        
        if os.path.exists(temp_dir):
            for filename in os.listdir(temp_dir):
                filepath = os.path.join(temp_dir, filename)
                if os.path.isfile(filepath):
                    file_hash = get_pdf_hash(filepath)
                    if file_hash == pdf_hash:
                        pdf_path = filepath
                        break
        
        if not pdf_path:
            raise HTTPException(
                status_code=404,
                detail=f'PDF not found for hash: {pdf_hash}'
            )
        
        # Extraer estructura (usa cache si existe)
        structure = extract_full_text_structure(pdf_path, use_cache=True)
        
        return structure
        
    except HTTPException:
        raise
    except Exception as e:
        print(f'[ERROR] Failed to extract structure: {e}')
        raise HTTPException(
            status_code=500,
            detail=f'Failed to extract document structure: {str(e)}'
        )


# ========== Funciones para contenido completo del PDF ==========

def get_pdf_content_hash(pdf_hash: str) -> str:
    """
    Genera hash del contenido del PDF para caché.
    """
    return f"{pdf_hash}_content"


def get_pdf_cache_path(pdf_hash: str) -> str:
    """
    Retorna path del archivo de caché para un PDF.
    """
    content_hash = get_pdf_content_hash(pdf_hash)
    return os.path.join(GENERATED_DIR, f"{content_hash}.json")


def check_pdf_cache_exists(pdf_hash: str) -> bool:
    """
    Verifica si existe caché para el PDF.
    """
    cache_path = get_pdf_cache_path(pdf_hash)
    return os.path.exists(cache_path)


def save_pdf_content_cache(pdf_hash: str, content: Dict[str, Any]) -> None:
    """
    Guarda contenido del PDF en caché.
    """
    cache_path = get_pdf_cache_path(pdf_hash)
    os.makedirs(GENERATED_DIR, exist_ok=True)
    
    cache_data = {
        "pdf_hash": pdf_hash,
        "content": content,
        "cached_at": datetime.now(timezone.utc).isoformat()
    }
    
    save_json_atomic(cache_path, cache_data, ensure_ascii=False, indent=2)
    print(f"[cache] Contenido PDF guardado: {pdf_hash[:8]}...")


def load_pdf_content_cache(pdf_hash: str) -> Optional[Dict[str, Any]]:
    """
    Carga contenido del PDF desde caché.
    Retorna None si no existe o está corrupto.
    """
    cache_path = get_pdf_cache_path(pdf_hash)
    
    if not os.path.exists(cache_path):
        return None
    
    try:
        with open(cache_path, 'r', encoding='utf-8') as f:
            cache_data = json.load(f)
        
        # Validar estructura
        if 'content' not in cache_data:
            print(f"[cache] WARN: Caché corrupto para {pdf_hash[:8]}...")
            return None
        
        print(f"[cache] Contenido PDF cargado desde caché: {pdf_hash[:8]}...")
        return cache_data['content']
        
    except json.JSONDecodeError as e:
        print(f"[cache] ERROR: JSON corrupto para {pdf_hash[:8]}: {e}")
        return None
    except Exception as e:
        print(f"[cache] ERROR cargando caché para {pdf_hash[:8]}: {e}")
        return None


def extract_pdf_full_content(pdf_path: str) -> Dict[str, Any]:
    """
    Extrae contenido completo del PDF con estructura semántica.
    
    Detecta:
    - Títulos (font size grande)
    - Subtítulos (font size intermedio)
    - Párrafos normales
    - Listas/bullets
    - Páginas
    
    Returns:
        {
            "pages": [
                {
                    "page_number": 1,
                    "blocks": [
                        {"type": "title", "text": "...", "level": 1},
                        {"type": "paragraph", "text": "..."},
                        {"type": "list_item", "text": "..."}
                    ]
                },
                ...
            ],
            "total_pages": N
        }
    """
    try:
        import fitz  # PyMuPDF
        
        doc = fitz.open(pdf_path)
        pages = []
        
        # Calcular tamaño de fuente promedio del documento para detectar títulos
        all_sizes = []
        for page_num in range(len(doc)):
            page = doc[page_num]
            page_dict = page.get_text("dict")
            for block in page_dict.get("blocks", []):
                if block.get("type") != 0:  # Solo text blocks
                    continue
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        size = span.get("size", 0)
                        if size > 0:
                            all_sizes.append(size)
        
        # Calcular umbrales
        if all_sizes:
            avg_size = sum(all_sizes) / len(all_sizes)
            title_threshold = avg_size * 1.3  # 30% más grande = título
            subtitle_threshold = avg_size * 1.15  # 15% más grande = subtítulo
        else:
            avg_size = 12
            title_threshold = 15
            subtitle_threshold = 13
        
        # Calcular interlineado promedio del documento para fusión dinámica
        all_vertical_distances = []
        for page_num in range(len(doc)):
            page = doc[page_num]
            page_dict = page.get_text("dict")
            page_blocks = []
            
            for block in page_dict.get("blocks", []):
                if block.get("type") == 0:  # Solo text blocks
                    bbox = block.get("bbox", [0, 0, 0, 0])
                    if bbox[3] > 0:  # Tiene altura válida
                        page_blocks.append(bbox)
            
            # Calcular distancias entre bloques consecutivos
            for i in range(len(page_blocks) - 1):
                distance = page_blocks[i + 1][1] - page_blocks[i][3]  # y0_next - y1_current
                if 0 < distance < 100:  # Filtrar outliers
                    all_vertical_distances.append(distance)
        
        # Calcular mediana del interlineado
        if all_vertical_distances:
            all_vertical_distances.sort()
            median_idx = len(all_vertical_distances) // 2
            median_spacing = all_vertical_distances[median_idx]
            
            # Definir thresholds dinámicos basados en interlineado
            threshold_merge_always = median_spacing * 0.8  # Fusionar siempre
            threshold_merge_conditional = median_spacing * 2.0  # Fusionar si cumple condiciones (aumentado de 1.2x)
            threshold_never_merge = median_spacing * 3.0  # Nunca fusionar (aumentado de 1.8x)
            
            print(f"[PDF] Interlineado mediano: {median_spacing:.1f}pt")
            print(f"[PDF] Thresholds: always<{threshold_merge_always:.1f}, conditional<{threshold_merge_conditional:.1f}, never>{threshold_never_merge:.1f}")
        else:
            # Fallback a valores fijos
            threshold_merge_always = 10
            threshold_merge_conditional = 20
            threshold_never_merge = 30
        
        # Procesar cada página
        for page_num in range(len(doc)):
            page = doc[page_num]
            page_dict = page.get_text("dict")
            blocks = []
            
            for block in page_dict.get("blocks", []):
                if block.get("type") != 0:  # Solo text blocks
                    continue
                
                # Extraer texto y metadata del block
                block_lines = []
                max_size = 0
                is_bold = False
                block_bbox = block.get("bbox", [0, 0, 0, 0])  # (x0, y0, x1, y1)
                
                for line in block.get("lines", []):
                    line_text = ""
                    for span in line.get("spans", []):
                        text = span.get("text", "").strip()
                        if text:
                            line_text += text + " "
                            size = span.get("size", 0)
                            if size > max_size:
                                max_size = size
                            # Detectar bold (flag 16)
                            flags = span.get("flags", 0)
                            if flags & 16:
                                is_bold = True
                    
                    if line_text.strip():
                        block_lines.append(line_text.strip())
                
                if not block_lines:
                    continue
                
                # Unir líneas del block
                full_text = " ".join(block_lines)
                
                # Detectar tipo de block
                block_type = "paragraph"
                level = None
                
                # Detectar bullets/listas
                if full_text.startswith(("•", "-", "*", "◦", "▪", "○")) or \
                   (len(full_text) > 2 and full_text[0].isdigit() and full_text[1] in ".):"):
                    block_type = "list_item"
                # Detectar títulos por tamaño de fuente
                elif max_size >= title_threshold:
                    block_type = "title"
                    level = 1
                elif max_size >= subtitle_threshold:
                    block_type = "subtitle"
                    level = 2
                # Párrafos cortos en negrita también pueden ser subtítulos
                elif is_bold and len(full_text) < 100:
                    block_type = "subtitle"
                    level = 2
                
                block_data = {
                    "type": block_type,
                    "text": full_text,
                    "_bbox": block_bbox,  # Temporal para fusión
                    "_size": max_size  # Temporal para fusión
                }
                
                if level is not None:
                    block_data["level"] = level
                
                blocks.append(block_data)
            
            # Fusionar bloques consecutivos del mismo tipo que están cerca verticalmente
            merged_blocks = []
            i = 0
            
            while i < len(blocks):
                current = blocks[i]
                
                # Intentar fusionar con todos los bloques siguientes que cumplan condiciones
                while i < len(blocks) - 1:
                    next_block = blocks[i + 1]
                    
                    # Verificar condiciones para fusionar
                    current_bbox = current.get("_bbox", [0, 0, 0, 0])
                    next_bbox = next_block.get("_bbox", [0, 0, 0, 0])
                    
                    vertical_distance = next_bbox[1] - current_bbox[3]
                    
                    current_size = current.get("_size", 0)
                    next_size = next_block.get("_size", 0)
                    size_diff = abs(current_size - next_size) / max(current_size, 1)
                    
                    current_text = current["text"].rstrip()
                    ends_with_punctuation = current_text and current_text[-1] in '.!?'
                    
                    # Detectar si el bloque actual es un título numerado de sección
                    # Formato: "número palabra_capitalizada" (ej: "7 Towards", "12 References")
                    import re
                    is_section_heading = bool(re.match(r'^\d+\s+[A-Z][a-zA-Z]+', current_text))
                    
                    # Detectar si es una lista numerada simple (ej: "1. ", "2) ")
                    is_numbered_list = bool(re.match(r'^\d+[\.)]\s+', current_text)) and not is_section_heading
                    
                    # Regla de fusión simplificada (como funcionaba antes):
                    should_merge = False
                    
                    if current["type"] == next_block["type"] and size_diff < 0.1:
                        # Listas numeradas: fusionar si mismo estilo y no muy lejos
                        if is_numbered_list:
                            should_merge = vertical_distance < threshold_never_merge
                        # Resto: fusionar si NO termina en punto O distancia muy pequeña
                        else:
                            should_merge = not ends_with_punctuation or vertical_distance < threshold_merge_conditional
                    
                    if should_merge:
                        # Fusionar textos
                        current["text"] = current["text"] + " " + next_block["text"]
                        # Actualizar bbox al combinado
                        current["_bbox"] = [
                            min(current_bbox[0], next_bbox[0]),
                            current_bbox[1],
                            max(current_bbox[2], next_bbox[2]),
                            next_bbox[3]
                        ]
                        # Eliminar el siguiente bloque de la lista
                        blocks.pop(i + 1)
                    else:
                        # No se puede fusionar más, salir del bucle interno
                        break
                
                # Limpiar campos temporales antes de añadir
                clean_block = {
                    "type": current["type"],
                    "text": current["text"]
                }
                if "level" in current:
                    clean_block["level"] = current["level"]
                
                merged_blocks.append(clean_block)
                i += 1
            
            pages.append({
                "page_number": page_num + 1,  # 1-indexed
                "blocks": merged_blocks
            })
        
        doc.close()
        
        return {
            "pages": pages,
            "total_pages": len(pages)
        }
        
    except Exception as e:
        raise http_error(500, "PDF_EXTRACT_ERROR", f"Error extrayendo contenido: {e}")


@app.get(
    '/api/source/{source_hash}',
    tags=["PDF Content"],
    summary="Obtener contenido completo del source",
    description="""
    Obtiene el contenido completo del source (PDF) por hash.
    
    ### Flujo:
    1. Verifica caché en `/generated/{hash}_content.json`
    2. Si existe caché → retorna desde caché
    3. Si no existe → busca PDF en `temp_pdfs/` por hash
    4. Extrae contenido (texto plano por página)
    5. Guarda en caché
    6. Retorna contenido
    
    ### Parámetros:
    - **source_hash**: MD5 hash del PDF (se asigna al procesar PDFs)
    
    ### Response:
    Retorna texto plano del PDF organizado por páginas.
    """,
    responses={
        200: {
            "description": "Contenido del PDF extraído exitosamente",
            "content": {
                "application/json": {
                    "example": {
                        "source_hash": "a7f3e2b9c4d1f8e3",
                        "content": {
                            "pages": [
                                {
                                    "page_number": 1,
                                    "blocks": [
                                        {
                                            "type": "title",
                                            "text": "Introduction",
                                            "level": 1
                                        },
                                        {
                                            "type": "paragraph",
                                            "text": "This document presents the main findings of our research."
                                        },
                                        {
                                            "type": "subtitle",
                                            "text": "Background",
                                            "level": 2
                                        },
                                        {
                                            "type": "list_item",
                                            "text": "• First key point about methodology"
                                        }
                                    ]
                                },
                                {
                                    "page_number": 2,
                                    "blocks": [
                                        {
                                            "type": "title",
                                            "text": "Chapter 1: Methodology",
                                            "level": 1
                                        },
                                        {
                                            "type": "paragraph",
                                            "text": "The field of artificial intelligence has grown rapidly."
                                        }
                                    ]
                                }
                            ],
                            "total_pages": 2
                        },
                        "cached": True
                    }
                }
            }
        },
        404: {
            "description": "PDF no encontrado",
            "content": {
                "application/json": {
                    "example": {
                        "detail": {
                            "error": {
                                "code": "PDF_NOT_FOUND",
                                "message": "PDF no encontrado para hash: a7f3e2b9c4d1f8e3"
                            }
                        }
                    }
                }
            }
        },
        500: {
            "description": "Error extrayendo contenido",
            "model": ErrorResponse
        }
    }
)
async def get_source_content(source_hash: str):
    try:
        import sys
        from pathlib import Path
        
        # Añadir scripts/ al path para importar
        scripts_dir = Path(__file__).parent / 'scripts'
        if str(scripts_dir) not in sys.path:
            sys.path.insert(0, str(scripts_dir))
        
        from extraer_subrayados import get_pdf_hash
        
        # 1. Verificar caché
        cached_content = load_pdf_content_cache(source_hash)
        if cached_content is not None:
            return {
                "source_hash": source_hash,
                "content": cached_content,
                "cached": True
            }
        
        # 2. Buscar PDF en temp_pdfs/
        temp_dir = 'temp_pdfs'
        pdf_path = None
        
        if os.path.exists(temp_dir):
            for filename in os.listdir(temp_dir):
                filepath = os.path.join(temp_dir, filename)
                if os.path.isfile(filepath):
                    file_hash = get_pdf_hash(filepath)
                    if file_hash == source_hash:
                        pdf_path = filepath
                        break
        
        if not pdf_path:
            raise http_error(
                404, 
                "PDF_NOT_FOUND",
                f'PDF no encontrado para hash: {source_hash}'
            )
        
        # 3. Extraer contenido
        content = extract_pdf_full_content(pdf_path)
        
        # 4. Guardar en caché
        save_pdf_content_cache(source_hash, content)
        
        # 5. Retornar
        return {
            "source_hash": source_hash,
            "content": content,
            "cached": False
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f'[ERROR] Failed to get PDF content: {e}')
        raise http_error(
            500,
            "PDF_CONTENT_ERROR",
            f'Error obteniendo contenido del PDF: {str(e)}'
        )

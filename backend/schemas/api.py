"""
API Models - Pydantic schemas para request/response de la API
Documentación completa de todos los payloads y respuestas
"""
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any, Union
from datetime import datetime


# ============================================================================
# HIGHLIGHT MODELS
# ============================================================================

class HighlightResponse(BaseModel):
    """Modelo de respuesta para un highlight individual"""
    id: str = Field(..., description="UUID único del highlight")
    highlighted_text: str = Field(..., description="Texto resaltado extraído del PDF")
    embedded_text: str = Field(..., description="Contexto ampliado alrededor del highlight")
    color: str = Field(..., description="Nombre del color del highlight", example="interesante")
    color_hex: Optional[str] = Field(None, description="Color en formato hexadecimal", example="#FFD400")
    source: str = Field(..., description="Nombre del PDF fuente")
    page: Optional[int] = Field(None, description="Número de página (0-indexed)")
    line_start: Optional[int] = Field(None, description="Línea inicial del highlight")
    line_end: Optional[int] = Field(None, description="Línea final del highlight")
    position_confidence: Optional[Union[float, str]] = Field(
        None,
        description="Confianza en la posición (0.0-1.0) o etiqueta ('linea_unica', 'multilinea', etc.)"
    )
    is_paragraph_start: bool = Field(False, description="Si el highlight inicia un párrafo")
    paragraph: Optional[int] = Field(None, description="Índice de párrafo asignado")
    upload_date: Optional[str] = Field(None, description="Fecha de carga del PDF")
    pdf_hash: Optional[str] = Field(None, description="Hash MD5 del PDF")
    cluster_id: Optional[str] = Field(None, description="ID del cluster al que pertenece")
    cluster_name: Optional[str] = Field(None, description="Nombre del cluster")
    cluster_color: Optional[str] = Field(None, description="Color representativo del cluster")

    class Config:
        json_schema_extra = {
            "example": {
                "id": "550e8400-e29b-41d4-a716-446655440000",
                "highlighted_text": "Design justice is a field of theory and practice",
                "embedded_text": "justice: Design justice is a field of theory and practice that is concerned with how the design",
                "color": "interesante",
                "color_hex": "#FFD400",
                "source": "Design_Justice.pdf",
                "page": 5,
                "line_start": 120,
                "line_end": 121,
                "position_confidence": 0.95,
                "is_paragraph_start": True,
                "upload_date": "2026-01-19T12:00:00Z",
                "pdf_hash": "3d64cbfe8a7b2c1d9e4f5a6b7c8d9e0f"
            }
        }


class CreateHighlightRequest(BaseModel):
    """Request para crear un nuevo highlight manualmente"""
    highlighted_text: str = Field(..., description="Texto a resaltar")
    embedded_text: str = Field(..., description="Contexto completo del texto")
    line: int = Field(..., description="Número de línea en el PDF")
    source: str = Field(..., description="Nombre del PDF fuente")
    color: Optional[str] = Field(None, description="Nombre del color", example="interesante")
    pdf_hash: Optional[str] = Field(None, description="Hash MD5 del PDF")
    page: Optional[int] = Field(None, description="Número de página (0-indexed)")
    space_id: Optional[str] = Field(None, description="ID de espacio (opcional)")
    space_ids: Optional[List[str]] = Field(None, description="IDs de espacios (opcional)")

    class Config:
        json_schema_extra = {
            "example": {
                "highlighted_text": "algorithmic bias",
                "embedded_text": "systems can perpetuate algorithmic bias if not carefully designed",
                "line": 45,
                "source": "Design_Justice.pdf",
                "color": "buscar",
                "pdf_hash": "3d64cbfe8a7b2c1d9e4f5a6b7c8d9e0f",
                "page": 5,
                "space_ids": ["space-123", "space-456"]
            }
        }


class UpdateHighlightColorRequest(BaseModel):
    """Request para actualizar el color de un highlight"""
    color: str = Field(..., description="Nuevo nombre del color", example="término clave")

    class Config:
        json_schema_extra = {
            "example": {
                "color": "término clave"
            }
        }


# ============================================================================
# CLUSTER MODELS
# ============================================================================

class ClusterResponse(BaseModel):
    """Modelo de respuesta para un cluster"""
    id: str = Field(..., description="UUID único del cluster")
    name: str = Field(..., description="Nombre descriptivo del cluster")
    count: int = Field(..., description="Número de highlights en el cluster")
    color: Optional[str] = Field(None, description="Color representativo del cluster")

    class Config:
        json_schema_extra = {
            "example": {
                "id": "cluster-001",
                "name": "Algorithmic Justice",
                "count": 12,
                "color": "término clave"
            }
        }


class CreateClusterRequest(BaseModel):
    """Request para crear un nuevo cluster"""
    name: Optional[str] = Field(None, description="Nombre del cluster (auto-generado si se omite)")

    class Config:
        json_schema_extra = {
            "example": {
                "name": "Design Ethics"
            }
        }


class AssignHighlightsToClusterRequest(BaseModel):
    """Request para asignar highlights a un cluster"""
    highlightIds: List[str] = Field(..., description="Lista de IDs de highlights a asignar")

    class Config:
        json_schema_extra = {
            "example": {
                "highlightIds": [
                    "550e8400-e29b-41d4-a716-446655440000",
                    "660e8400-e29b-41d4-a716-446655440001"
                ]
            }
        }


# ============================================================================
# SPACE MODELS
# ============================================================================

class SpaceResponse(BaseModel):
    """Modelo de respuesta para un espacio"""
    id: str = Field(..., description="UUID único del espacio")
    name: str = Field(..., description="Nombre del espacio")
    count: Optional[int] = Field(None, description="Número de highlights en el espacio")

    class Config:
        json_schema_extra = {
            "example": {
                "id": "space-research",
                "name": "Research Papers",
                "count": 45
            }
        }


class CreateSpaceRequest(BaseModel):
    """Request para crear un nuevo espacio"""
    name: str = Field(..., description="Nombre del espacio")

    class Config:
        json_schema_extra = {
            "example": {
                "name": "PhD Thesis"
            }
        }


class MoveHighlightsToSpaceRequest(BaseModel):
    """Request para mover highlights a un espacio"""
    highlightIds: List[str] = Field(..., description="Lista de IDs de highlights a mover")

    class Config:
        json_schema_extra = {
            "example": {
                "highlightIds": [
                    "550e8400-e29b-41d4-a716-446655440000",
                    "660e8400-e29b-41d4-a716-446655440001"
                ]
            }
        }


# ============================================================================
# SOURCE MODELS
# ============================================================================

class SourceListItem(BaseModel):
    """Modelo de respuesta para un source (PDF)"""
    pdf_hash: Optional[str] = Field(None, description="Hash MD5 del PDF")
    source: str = Field(..., description="Nombre del PDF fuente")
    highlight_count: int = Field(..., description="Número de highlights en el PDF")

    class Config:
        json_schema_extra = {
            "example": {
                "pdf_hash": "3d64cbfe8a7b2c1d9e4f5a6b7c8d9e0f",
                "source": "Design_Justice.pdf",
                "highlight_count": 42
            }
        }


class SourceListResponse(BaseModel):
    """Respuesta con la lista de sources procesados"""
    sources: List[SourceListItem]



# ============================================================================
# PDF PROCESSING MODELS
# ============================================================================

class ProcessPDFsResponse(BaseModel):
    """Respuesta después de procesar PDFs"""
    message: str = Field(..., description="Mensaje de éxito")
    pdfs_processed: int = Field(..., description="Número de PDFs procesados")
    highlights_extracted: int = Field(..., description="Total de highlights extraídos")
    unique_colors: int = Field(..., description="Colores únicos detectados")
    colors: List[str] = Field(..., description="Lista de colores detectados")
    excel_path: Optional[str] = Field(None, description="Ruta del Excel generado")
    json_path: Optional[str] = Field(None, description="Ruta del JSON generado")

    class Config:
        json_schema_extra = {
            "example": {
                "message": "PDFs procesados exitosamente",
                "pdfs_processed": 3,
                "highlights_extracted": 142,
                "unique_colors": 4,
                "colors": ["interesante", "término clave", "buscar", "ejemplo"],
                "excel_path": "/generated/highlights.xlsx",
                "json_path": "/generated/highlights.json"
            }
        }


class DocumentStructureResponse(BaseModel):
    """Estructura completa de un documento PDF"""
    pages: List[Dict[str, Any]] = Field(..., description="Lista de páginas con bloques de texto")

    class Config:
        json_schema_extra = {
            "example": {
                "pages": [
                    {
                        "blocks": [
                            {
                                "lines": [
                                    {
                                        "spans": [
                                            {"text": "Design Justice"}
                                        ]
                                    }
                                ]
                            }
                        ]
                    }
                ]
            }
        }


# ============================================================================
# SEARCH MODELS
# ============================================================================

class SearchHighlightsRequest(BaseModel):
    """Request para búsqueda semántica de highlights"""
    query: str = Field(..., description="Texto de búsqueda")
    limit: int = Field(10, description="Número máximo de resultados", ge=1, le=100)
    threshold: float = Field(0.5, description="Umbral de similitud (0.0-1.0)", ge=0.0, le=1.0)

    class Config:
        json_schema_extra = {
            "example": {
                "query": "algorithmic bias in design",
                "limit": 10,
                "threshold": 0.7
            }
        }


class SearchResultResponse(BaseModel):
    """Resultado de búsqueda con score de similitud"""
    highlight: HighlightResponse
    similarity_score: float = Field(..., description="Score de similitud semántica (0.0-1.0)")

    class Config:
        json_schema_extra = {
            "example": {
                "highlight": {
                    "id": "550e8400-e29b-41d4-a716-446655440000",
                    "highlighted_text": "algorithmic bias",
                    "color": "buscar"
                },
                "similarity_score": 0.87
            }
        }


# ============================================================================
# ARXIV MODELS (PRD-0905)
# ============================================================================

class ArxivRequest(BaseModel):
    """Request para buscar artículos relacionados en arXiv"""
    texts: Optional[List[str]] = Field(None, description="Lista de textos de highlights para buscar")
    cluster_id: Optional[str] = Field(None, description="ID del cluster para buscar sus highlights")

    class Config:
        json_schema_extra = {
            "example": {
                "texts": [
                    "The impact of transformer models on natural language processing.",
                    "Attention mechanisms in neural networks."
                ]
            }
        }


class ArxivPaper(BaseModel):
    """Modelo de un paper de arXiv"""
    title: str = Field(..., description="Título del paper")
    abstract: str = Field(..., description="Abstract/resumen del paper")
    authors: List[str] = Field(..., description="Lista de autores")
    keywords: List[str] = Field(default_factory=list, description="Palabras clave (categorías arXiv)")
    url: str = Field(..., description="URL del paper en arXiv")

    class Config:
        json_schema_extra = {
            "example": {
                "title": "Attention Is All You Need",
                "abstract": "The dominant sequence transduction models are based on complex recurrent or convolutional neural networks...",
                "authors": ["Ashish Vaswani", "Noam Shazeer", "Niki Parmar"],
                "keywords": ["cs.CL", "cs.LG"],
                "url": "https://arxiv.org/abs/1706.03762"
            }
        }


class ArxivResponse(BaseModel):
    """Respuesta con lista de papers relacionados de arXiv"""
    papers: List[ArxivPaper] = Field(..., description="Lista de papers encontrados (máx 5)")
    query_used: str = Field(..., description="Query generada por el modelo IA")
    cached: bool = Field(False, description="Si el resultado viene de cache")

    class Config:
        json_schema_extra = {
            "example": {
                "papers": [
                    {
                        "title": "Attention Is All You Need",
                        "abstract": "The dominant sequence transduction models...",
                        "authors": ["Ashish Vaswani", "Noam Shazeer"],
                        "keywords": ["cs.CL", "cs.LG"],
                        "url": "https://arxiv.org/abs/1706.03762"
                    }
                ],
                "query_used": "transformer attention neural network NLP",
                "cached": False
            }
        }


# ============================================================================
# ERROR MODELS
# ============================================================================

class ErrorResponse(BaseModel):
    """Modelo estándar de respuesta de error"""
    error: Dict[str, Any] = Field(..., description="Detalles del error")

    class Config:
        json_schema_extra = {
            "example": {
                "error": {
                    "code": "NO_DATA",
                    "message": "No hay datos disponibles",
                    "details": "Procesa PDFs primero"
                }
            }
        }

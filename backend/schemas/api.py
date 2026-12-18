"""
API Models - Pydantic schemas para request/response de la API
Documentación completa de todos los payloads y respuestas
"""
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any, Union, Literal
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
    # Zotero-specific fields
    zotero_item_key: Optional[str] = Field(None, description="Zotero item key (si el highlight viene de Zotero)")
    zotero_attachment_key: Optional[str] = Field(None, description="Zotero attachment key (si el highlight viene de Zotero)")

    model_config = {
        'json_schema_extra': {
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
    title: Optional[str] = Field(None, description="Título bibliográfico canónico si existe")
    year: Optional[int] = Field(None, description="Año bibliográfico si existe")
    metadata_status: Optional[str] = Field(None, description="Estado de extracción de metadata si existe")

    class Config:
        json_schema_extra = {
            "example": {
                "pdf_hash": "3d64cbfe8a7b2c1d9e4f5a6b7c8d9e0f",
                "source": "Design_Justice.pdf",
                "highlight_count": 42,
                "title": "Design Justice: Community-Led Practices to Build the Worlds We Need",
                "year": 2020,
                "metadata_status": "complete",
            }
        }


class SourceListResponse(BaseModel):
    """Respuesta con la lista de sources procesados"""
    sources: List[SourceListItem]


class SourceMetadataCreator(BaseModel):
    """Autor/creator normalizado para metadata bibliográfica"""
    family: Optional[str] = Field(None, description="Apellido/family name")
    given: Optional[str] = Field(None, description="Nombre/given name")
    literal: Optional[str] = Field(None, description="Nombre literal no estructurado")


class SourceMetadataRecord(BaseModel):
    """Metadata bibliográfica canónica de un source"""
    metadata_id: str = Field(..., description="ID estable del registro de metadata")
    source_id: str = Field(..., description="ID interno del source")
    pdf_hash: str = Field(..., description="Hash MD5 del PDF")
    source: Optional[str] = Field(None, description="Label o filename del source")
    title: Optional[str] = Field(None, description="Título bibliográfico canónico")
    creators: List[SourceMetadataCreator] = Field(default_factory=list, description="Autores normalizados")
    year: Optional[int] = Field(None, description="Año de publicación")
    publication_title: Optional[str] = Field(None, description="Revista, proceedings o contenedor")
    publisher: Optional[str] = Field(None, description="Publisher/editorial")
    volume: Optional[str] = Field(None, description="Volumen")
    issue: Optional[str] = Field(None, description="Número")
    pages: Optional[str] = Field(None, description="Páginas")
    doi: Optional[str] = Field(None, description="DOI")
    isbn: Optional[str] = Field(None, description="ISBN")
    pmid: Optional[str] = Field(None, description="PMID")
    url: Optional[str] = Field(None, description="URL canónica")
    item_type: Optional[str] = Field(None, description="Tipo bibliográfico")
    language: Optional[str] = Field(None, description="Idioma")
    abstract: Optional[str] = Field(None, description="Resumen si existe")
    csl_json: Optional[Dict[str, Any]] = Field(None, description="Representación CSL JSON")
    extraction_source: Optional[str] = Field(None, description="Fuente o estrategia ganadora para la metadata")
    zotero_item_key: Optional[str] = Field(None, description="Zotero item key si aplica")
    zotero_attachment_key: Optional[str] = Field(None, description="Zotero attachment key si aplica")
    created_at: str = Field(..., description="Fecha de creación del registro")
    updated_at: str = Field(..., description="Última actualización del registro")


class SourceMetadataJob(BaseModel):
    """Estado del job de extracción de metadata para un source"""
    job_id: str = Field(..., description="ID estable del job")
    pdf_hash: str = Field(..., description="Hash MD5 del PDF")
    source: Optional[str] = Field(None, description="Label del source")
    status: str = Field(..., description="Estado del job")
    started_at: Optional[str] = Field(None, description="Inicio del job")
    completed_at: Optional[str] = Field(None, description="Fin del job")
    error: Optional[str] = Field(None, description="Error si falló")
    resolver_attempts: List[Dict[str, Any]] = Field(default_factory=list, description="Intentos de resolución")
    selected_strategy: Optional[str] = Field(None, description="Estrategia final elegida")


class SourceMetadataResponse(BaseModel):
    """Respuesta canónica de metadata para un source"""
    source_hash: str = Field(..., description="Hash del source solicitado")
    source: Optional[str] = Field(None, description="Label o filename del source")
    status: str = Field(..., description="Estado actual de metadata")
    metadata: Optional[SourceMetadataRecord] = Field(None, description="Metadata canónica del source")
    job: Optional[SourceMetadataJob] = Field(None, description="Estado del job de extracción")


class DocumentOutlineNode(BaseModel):
    """Nodo normalizado del esquema de un documento"""
    label: str = Field(..., description="Etiqueta visible de la sección")
    level: int = Field(..., description="Nivel jerárquico del nodo")
    page_number: int = Field(..., description="Página de origen")
    document_pdf_hash: str = Field(..., description="Hash del PDF de origen")
    source_label: Optional[str] = Field(None, description="Label o título del documento de origen")
    confidence: Union[str, float] = Field(..., description="Confianza de la detección")
    approximate: bool = Field(False, description="Si la sección es aproximada")


class DocumentOutlineResponse(BaseModel):
    """Respuesta de esquema para un documento o carpeta"""
    scope_type: Literal["document", "folder"] = Field(..., description="Tipo de scope")
    scope_key: str = Field(..., description="Clave del scope")
    scope_label: str = Field(..., description="Label visible del scope")
    approximate: bool = Field(False, description="Si el esquema global es aproximado")
    source_document_count: Optional[int] = Field(None, description="Número de documentos fuente en el scope")
    items: List[DocumentOutlineNode] = Field(default_factory=list, description="Leyenda de secciones detectadas")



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
    pdf_hash: Optional[str] = Field(None, description="Hash MD5 del primer PDF procesado")
    pdf_hashes: List[Dict[str, str]] = Field(
        default_factory=list,
        description="Lista de archivos procesados con su hash MD5",
    )

    class Config:
        json_schema_extra = {
            "example": {
                "message": "PDFs procesados exitosamente",
                "pdfs_processed": 3,
                "highlights_extracted": 142,
                "unique_colors": 4,
                "colors": ["interesante", "término clave", "buscar", "ejemplo"],
                "excel_path": "/generated/highlights.xlsx",
                "json_path": "/generated/highlights.json",
                "pdf_hash": "3d64cbfe8a7b2c1d9e4f5a6b7c8d9e0f",
                "pdf_hashes": [
                    {
                        "filename": "Design_Justice.pdf",
                        "hash": "3d64cbfe8a7b2c1d9e4f5a6b7c8d9e0f",
                    }
                ],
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
# UNIFIED SEARCH MODELS (PRD-0001)
# ============================================================================

class SearchBlockResult(BaseModel):
    """Resultado de búsqueda para un block de contenido"""
    id: str = Field(..., description="ID único del block")
    text: str = Field(..., description="Texto del block")
    source_type: Literal["block"] = Field("block", description="Tipo de fuente")
    is_highlighted: Literal[False] = Field(False, description="Siempre False para blocks")
    page: int = Field(..., description="Número de página (1-indexed)")
    source: str = Field(..., description="Nombre del PDF fuente")
    pdf_hash: str = Field(..., description="Hash MD5 del PDF")
    similarity_score: float = Field(..., description="Score de similitud semántica")
    block_type: Optional[str] = Field(None, description="Tipo de block semántico")

    class Config:
        json_schema_extra = {
            "example": {
                "id": "block-001",
                "text": "The concept of accountability refers to...",
                "source_type": "block",
                "is_highlighted": False,
                "page": 8,
                "source": "Design_Justice.pdf",
                "pdf_hash": "3d64cbfe8a7b2c1d9e4f5a6b7c8d9e0f",
                "similarity_score": 0.85,
                "block_type": "paragraph",
            }
        }


class UnifiedSearchResult(BaseModel):
    """Resultado individual de búsqueda (highlight o block)"""
    id: str = Field(..., description="ID único")
    text: str = Field(..., description="Texto del resultado")
    source_type: Literal["highlight", "block"] = Field(..., description="Tipo de fuente")
    is_highlighted: bool = Field(..., description="True si es highlight, False si es block")
    page: int = Field(..., description="Número de página")
    source: str = Field(..., description="Nombre del PDF fuente")
    similarity_score: float = Field(..., description="Score de similitud semántica")
    color: Optional[str] = Field(None, description="Color del highlight (solo highlights)")
    color_hex: Optional[str] = Field(None, description="Color hex (solo highlights)")
    pdf_hash: str = Field(..., description="Hash MD5 del PDF")
    block_type: Optional[str] = Field(None, description="Tipo de block semántico")
    embedding_score: Optional[float] = Field(None, description="Score de retrieval por embeddings")
    reranker_score: Optional[float] = Field(None, description="Score final del reranker en escala 0-1")
    reranker_score_raw: Optional[float] = Field(None, description="Score raw del cross-encoder reranker")
    retrieval_query: Optional[str] = Field(None, description="Query usada en retrieval inicial")

    class Config:
        json_schema_extra = {
            "example": {
                "id": "550e8400-e29b-41d4-a716-446655440000",
                "text": "accountability in design practices",
                "source_type": "highlight",
                "is_highlighted": True,
                "page": 12,
                "source": "Design_Justice.pdf",
                "similarity_score": 0.92,
                "color": "interesante",
                "color_hex": "#FFD400",
                "pdf_hash": "3d64cbfe8a7b2c1d9e4f5a6b7c8d9e0f",
                "embedding_score": 0.71,
                "reranker_score": 0.92,
                "reranker_score_raw": 2.41,
                "retrieval_query": "corporate accountability",
            }
        }


class UnifiedSearchResponse(BaseModel):
    """Respuesta unificada de búsqueda con resultados separados"""
    results: Dict[str, List[UnifiedSearchResult]] = Field(
        ...,
        description="Resultados separados por tipo: {highlights: [], blocks: []}",
    )
    highlights_count: int = Field(..., description="Cantidad de highlights encontrados")
    blocks_count: int = Field(..., description="Cantidad de blocks encontrados")
    total: int = Field(..., description="Total de resultados")
    query_time_ms: int = Field(..., description="Tiempo de búsqueda en milisegundos")
    filters_applied: Dict[str, Any] = Field(default_factory=dict, description="Filtros aplicados")

    class Config:
        json_schema_extra = {
            "example": {
                "results": {
                    "highlights": [
                        {
                            "id": "550e8400-e29b-41d4-a716-446655440000",
                            "text": "accountability in design practices",
                            "source_type": "highlight",
                            "is_highlighted": True,
                            "page": 12,
                            "source": "Design_Justice.pdf",
                            "similarity_score": 0.92,
                            "color": "interesante",
                        }
                    ],
                    "blocks": [
                        {
                            "id": "block-001",
                            "text": "The concept of accountability refers to...",
                            "source_type": "block",
                            "is_highlighted": False,
                            "page": 8,
                            "source": "Design_Justice.pdf",
                            "similarity_score": 0.85,
                        }
                    ],
                },
                "highlights_count": 1,
                "blocks_count": 1,
                "total": 2,
                "query_time_ms": 145,
            }
        }


# ============================================================================
# SEARCH SCOPE MODELS
# ============================================================================

class SearchScopeOptionResponse(BaseModel):
    """Scope seleccionable para búsquedas con @"""
    key: str = Field(..., description="Clave estable del scope, p.ej. folder:XYZ o file:<pdf_hash>")
    type: Literal["folder", "file"] = Field(..., description="Tipo de scope")
    label: str = Field(..., description="Texto visible para el usuario")
    item_count: Optional[int] = Field(None, description="Cantidad de items en la carpeta, si aplica")
    highlight_count: Optional[int] = Field(None, description="Cantidad de highlights del archivo, si aplica")
    pdf_hash: Optional[str] = Field(None, description="pdf_hash del archivo si el scope es file")


class SearchScopeListResponse(BaseModel):
    """Listado de scopes disponibles para autocompletar con @"""
    scopes: List[SearchScopeOptionResponse] = Field(default_factory=list)
    total: int = Field(..., description="Cantidad de scopes devueltos")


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
# ZOTERO MODELS (PRD-0909)
# ============================================================================

class ZoteroConnectRequest(BaseModel):
    """Request para conectar una librería Zotero mediante API key"""
    api_key: str = Field(..., description="API key de Zotero con acceso de lectura")

    class Config:
        json_schema_extra = {
            "example": {
                "api_key": "P9NiFoyLeZu2bZNvvuQPDWsd"
            }
        }


class ZoteroStatusResponse(BaseModel):
    """Estado de la conexión Zotero actual"""
    provider: Literal["zotero"] = Field("zotero", description="Proveedor de la integración")
    status: Literal["disconnected", "syncing", "processing", "connected", "degraded", "error"] = Field(
        ...,
        description="Estado: disconnected, syncing, processing, connected, degraded o error",
    )
    library_id: Optional[str] = Field(None, description="ID de la librería Zotero conectada")
    username: Optional[str] = Field(None, description="Username de Zotero asociado a la API key")
    permission_scope: Literal["read"] = Field("read", description="Permisos efectivos usados por la integración")
    last_synced_at: Optional[str] = Field(None, description="Última sincronización exitosa")
    last_error: Optional[str] = Field(None, description="Último error conocido")
    pdfs_queued: int = Field(0, description="Cantidad de items con carga on-demand en curso")
    pdfs_processed: int = Field(0, description="Cantidad de PDFs ya materializados localmente")
    pdfs_failed: int = Field(0, description="Cantidad de items con fallo en annotations o materialización")
    highlights_extracted: int = Field(0, description="Cantidad total de highlights cacheados desde Zotero")
    processing_in_progress: bool = Field(False, description="Si hay cargas on-demand activas")

    class Config:
        json_schema_extra = {
            "example": {
                "provider": "zotero",
                "status": "connected",
                "library_id": "123456",
                "username": "research-user",
                "permission_scope": "read",
                "last_synced_at": "2026-04-24T12:00:00Z",
                "last_error": None,
                "pdfs_queued": 0,
                "pdfs_processed": 12,
                "pdfs_failed": 1,
                "highlights_extracted": 320,
                "processing_in_progress": False,
            }
        }


class ZoteroSyncResponse(BaseModel):
    """Resultado de sincronizar una librería Zotero"""
    provider: Literal["zotero"] = Field("zotero", description="Proveedor de la integración")
    status: Literal["disconnected", "syncing", "processing", "connected", "degraded", "error"] = Field(
        ...,
        description="Estado resultante tras la sincronización",
    )
    library_id: str = Field(..., description="ID de la librería Zotero")
    last_synced_at: Optional[str] = Field(None, description="Timestamp de la sincronización exitosa")
    collections_synced: int = Field(..., description="Cantidad de colecciones sincronizadas")
    items_synced: int = Field(..., description="Cantidad de items sincronizados")
    pdfs_queued: int = Field(0, description="Cantidad de items con carga on-demand en curso")
    pdfs_processed: int = Field(0, description="Cantidad de PDFs ya materializados localmente")
    pdfs_failed: int = Field(0, description="Cantidad de items con fallo")
    highlights_extracted: int = Field(0, description="Cantidad total de highlights cacheados desde Zotero")
    processing_in_progress: bool = Field(False, description="Si hay cargas on-demand activas")

    class Config:
        json_schema_extra = {
            "example": {
                "provider": "zotero",
                "status": "connected",
                "library_id": "123456",
                "last_synced_at": "2026-04-24T12:00:00Z",
                "collections_synced": 12,
                "items_synced": 184,
                "pdfs_queued": 0,
                "pdfs_processed": 12,
                "pdfs_failed": 1,
                "highlights_extracted": 320,
                "processing_in_progress": False,
            }
        }


class ZoteroTreeResponse(BaseModel):
    """Árbol de artículos y carpetas para el sidebar de Zotero"""
    status: str = Field(..., description="Estado actual de la integración")
    last_synced_at: Optional[str] = Field(None, description="Última sincronización exitosa")
    nodes: List[Dict[str, Any]] = Field(default_factory=list, description="Nodos jerárquicos del árbol")

    class Config:
        json_schema_extra = {
            "example": {
                "status": "connected",
                "last_synced_at": "2026-04-24T12:00:00Z",
                "nodes": [
                    {
                        "type": "collection",
                        "key": "COLL1234",
                        "name": "AI Papers",
                        "item_count": 2,
                        "processed_item_count": 1,
                        "processing_item_count": 1,
                        "highlight_count": 24,
                        "children": [
                            {
                                "type": "item",
                                "key": "ITEM1234",
                                "title": "Attention Is All You Need",
                                "has_pdf_attachment": True,
                                "attachment_key": "ATTACH1234",
                                "processing_status": "materialized",
                                "pdf_hash": "3d64cbfe8a7b2c1d9e4f5a6b7c8d9e0f",
                                "highlight_count": 24,
                            }
                        ]
                    }
                ]
            }
        }


class ZoteroItemMetadataRecord(BaseModel):
    """Metadata bibliográfica liviana de un item Zotero"""
    title: Optional[str] = Field(None, description="Título del item")
    creators: List[SourceMetadataCreator] = Field(default_factory=list, description="Autores normalizados")
    year: Optional[int] = Field(None, description="Año bibliográfico si existe")
    publication_title: Optional[str] = Field(None, description="Revista, proceedings o libro")
    doi: Optional[str] = Field(None, description="DOI del item si existe")
    isbn: Optional[str] = Field(None, description="ISBN del item si existe")
    pmid: Optional[str] = Field(None, description="PMID del item si existe")
    url: Optional[str] = Field(None, description="URL fuente del item si existe")

    class Config:
        json_schema_extra = {
            "example": {
                "title": "When Teams Embrace AI",
                "creators": [{"family": "Han", "given": "Xiao"}],
                "year": 2024,
                "publication_title": "CHI Conference Proceedings",
                "doi": "10.1145/0000000.0000000",
                "isbn": None,
                "pmid": None,
                "url": "https://doi.org/10.1145/0000000.0000000",
            }
        }


class ZoteroItemMetadataResponse(BaseModel):
    """Metadata bibliográfica de un item Zotero sin materializar el PDF"""
    item_key: str = Field(..., description="Key del item Zotero")
    attachment_key: Optional[str] = Field(None, description="Key del attachment PDF si existe")
    metadata: Optional[ZoteroItemMetadataRecord] = Field(None, description="Metadata bibliográfica liviana")

    class Config:
        json_schema_extra = {
            "example": {
                "item_key": "ITEM1234",
                "attachment_key": "ATTACH1234",
                "metadata": {
                    "title": "When Teams Embrace AI",
                    "creators": [{"family": "Han", "given": "Xiao"}],
                    "year": 2024,
                    "publication_title": "CHI Conference Proceedings",
                    "doi": "10.1145/0000000.0000000",
                    "isbn": None,
                    "pmid": None,
                    "url": "https://doi.org/10.1145/0000000.0000000",
                }
            }
        }


class ZoteroMaterializeResponse(BaseModel):
    """Resultado de materializar localmente un attachment Zotero"""
    item_key: str = Field(..., description="Key del item Zotero")
    attachment_key: str = Field(..., description="Key del attachment PDF")
    pdf_hash: str = Field(..., description="Hash MD5 del PDF una vez materializado")
    highlight_count: int = Field(0, description="Cantidad de highlights normalizados para ese attachment")
    source: Optional[str] = Field(None, description="Título usado como label local del source")

    class Config:
        json_schema_extra = {
            "example": {
                "item_key": "ITEM1234",
                "attachment_key": "ATTACH1234",
                "pdf_hash": "3d64cbfe8a7b2c1d9e4f5a6b7c8d9e0f",
                "highlight_count": 24,
                "source": "When Teams Embrace AI",
            }
        }


class ZoteroCollectionHighlightsResponse(BaseModel):
    """Highlights cargados on-demand para una colección Zotero"""
    collection_key: str = Field(..., description="Key de la colección solicitada")
    item_count: int = Field(..., description="Número de items con attachment PDF dentro de la colección")
    items_loaded: int = Field(..., description="Número de items cuyas annotations quedaron disponibles")
    highlight_count: int = Field(..., description="Número total de highlights devueltos")
    highlights: List[HighlightResponse] = Field(default_factory=list, description="Highlights agregados de la colección")

    class Config:
        json_schema_extra = {
            "example": {
                "collection_key": "COLL1234",
                "item_count": 2,
                "items_loaded": 2,
                "highlight_count": 24,
                "highlights": [
                    {
                        "id": "zotero-ATTACH1234-1",
                        "highlighted_text": "AI adoption reshapes collaboration routines",
                        "embedded_text": "Teams reported that AI adoption reshapes collaboration routines across design reviews.",
                        "color": "interesante",
                        "color_hex": "#FFD400",
                        "source": "When Teams Embrace AI",
                        "page": 3,
                        "line_start": None,
                        "line_end": None,
                        "position_confidence": "annotation",
                        "is_paragraph_start": False,
                        "paragraph": None,
                        "upload_date": None,
                        "pdf_hash": None,
                        "cluster_id": None,
                        "cluster_name": None,
                        "cluster_color": None,
                        "zotero_item_key": "ITEM1234",
                        "zotero_attachment_key": "ATTACH1234",
                    }
                ],
            }
        }


# ============================================================================
# SEMANTIC SEARCH MODELS
# ============================================================================

class SemanticSearchIngestRequest(BaseModel):
    source_ids: Optional[List[str]] = Field(
        None,
        description="Lista opcional de source_id/pdf_hash para reingesta parcial",
    )
    scope_keys: Optional[List[str]] = Field(
        None,
        description="Scopes opcionales para limitar la ingesta a carpetas o archivos concretos",
    )
    force_rebuild: bool = Field(
        False,
        description="Si es true, rehace corpus e índice ignorando el estado incremental",
    )


class SemanticSearchJobStatus(BaseModel):
    job_id: str = Field(..., description="Identificador del job de ingesta")
    status: Literal["queued", "running", "completed", "failed"] = Field(..., description="Estado del job")
    job_type: Literal["prefetch", "on_demand"] = Field(..., description="Tipo de job semántico")
    phase: Optional[str] = Field(None, description="Fase interna del job")
    force_rebuild: bool = Field(..., description="Indica si el job rehace el corpus completo solicitado")
    requested_source_count: int = Field(..., description="Cantidad de fuentes objetivo del job")
    processed_sources: int = Field(..., description="Fuentes procesadas en la fase actual")
    total_sources: int = Field(..., description="Cantidad total de fuentes del job")
    completed_batches: int = Field(..., description="Batches de embeddings completados")
    total_batches: int = Field(..., description="Cantidad total de batches de embeddings")
    progress: float = Field(..., description="Progreso estimado entre 0 y 1")
    source_ids: List[str] = Field(default_factory=list, description="source_ids solicitados explícitamente")
    scope_keys: List[str] = Field(default_factory=list, description="scope_keys solicitados explícitamente")
    completed_scopes: List[str] = Field(default_factory=list, description="Scopes ya completados por el job")
    pending_scopes: List[str] = Field(default_factory=list, description="Scopes todavía pendientes en el job")
    current_scope_key: Optional[str] = Field(None, description="Scope que se está procesando en este instante")
    device: Optional[str] = Field(None, description="Device de cómputo preferido para embeddings")
    accepted_at: str = Field(..., description="Fecha de aceptación del job")
    started_at: Optional[str] = Field(None, description="Fecha de inicio real")
    finished_at: Optional[str] = Field(None, description="Fecha de finalización")
    error: Optional[Dict[str, Any]] = Field(None, description="Error estructurado si el job falla")
    result: Optional[Dict[str, Any]] = Field(None, description="Resumen final cuando el job termina")


class SemanticSearchIngestResponse(BaseModel):
    job_id: str = Field(..., description="Identificador del trabajo de ingesta")
    status: Literal["queued", "running", "completed", "failed"] = Field(..., description="Estado inicial del trabajo")
    job_type: Literal["prefetch", "on_demand"] = Field(..., description="Tipo de job semántico")
    requested_source_count: int = Field(..., description="Cantidad total de fuentes objetivo del job")
    scope_keys: List[str] = Field(default_factory=list, description="Scopes que limitan la ingesta")
    source_ids: List[str] = Field(default_factory=list, description="source_ids solicitados explícitamente")
    force_rebuild: bool = Field(..., description="Indica si se rehace el corpus del alcance solicitado")
    active_index_version: Optional[str] = Field(None, description="Versión del índice activo mientras corre el job")
    accepted_at: str = Field(..., description="Fecha de aceptación del trabajo")


class SemanticFolderIndexStatus(BaseModel):
    scope_key: str = Field(..., description="Scope key de carpeta")
    label: str = Field(..., description="Nombre visible de la carpeta")
    status: Literal["idle", "queued", "running", "ready", "failed"] = Field(..., description="Estado del índice de la carpeta")
    ready: bool = Field(..., description="Indica si la carpeta ya puede responder búsquedas semánticas")
    chunk_count: int = Field(..., description="Cantidad de chunks persistidos para la carpeta")
    window_count: int = Field(..., description="Cantidad de ventanas precomputadas para la carpeta")
    source_count: int = Field(..., description="Cantidad de PDFs materializados de la carpeta")
    index_version: Optional[str] = Field(None, description="Versión activa del índice de la carpeta")
    corpus_version: Optional[str] = Field(None, description="Versión activa del corpus de la carpeta")
    last_build_at: Optional[str] = Field(None, description="Fecha del último build exitoso")
    error: Optional[Dict[str, Any]] = Field(None, description="Último error estructurado si falló la ingesta")


class SemanticSearchLocation(BaseModel):
    page: Optional[int] = Field(None, description="Página asociada al chunk si existe")
    section: Optional[str] = Field(None, description="Sección semántica del chunk si existe")
    position: Dict[str, Any] = Field(
        default_factory=dict,
        description="Posición textual estable del chunk dentro de la fuente",
    )


class SemanticSearchExcerpt(BaseModel):
    excerpt_text: str = Field(..., description="Excerpt corto y query-aware derivado del chunk")
    excerpt_score: float = Field(..., description="Score semántico local del excerpt dentro del chunk")
    start_char: Optional[int] = Field(None, description="Offset inicial del excerpt dentro del chunk padre")
    end_char: Optional[int] = Field(None, description="Offset final del excerpt dentro del chunk padre")
    parent_chunk_id: Optional[str] = Field(None, description="ID del chunk padre del excerpt")
    window_rank: Optional[int] = Field(None, description="Ranking del window seleccionado")


class SemanticSearchResult(BaseModel):
    result_id: str = Field(..., description="ID estable del resultado")
    score: float = Field(..., description="Score híbrido final del mejor excerpt del resultado")
    excerpts: List[SemanticSearchExcerpt] = Field(default_factory=list, description="Excerpts query-aware derivados del chunk")
    chunk_text: Optional[str] = Field(None, description="Texto completo del chunk recuperado si se solicita")
    source_title: str = Field(..., description="Título o label de la fuente")
    location: SemanticSearchLocation = Field(..., description="Localización trazable del chunk")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Metadatos del chunk")
    debug: Optional[Dict[str, Any]] = Field(None, description="Señales internas de scoring si se solicitan en debug")
    confidence_warning: Optional[str] = Field(
        None,
        description="Advertencia opcional cuando la búsqueda tenga baja confianza",
    )


class SemanticSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Consulta de búsqueda en lenguaje natural")
    top_k: int = Field(10, ge=1, le=50, description="Cantidad máxima de resultados")
    scope_keys: Optional[List[str]] = Field(
        None,
        description="Scopes opcionales reutilizando el sistema actual de scope keys",
    )
    source_ids: Optional[List[str]] = Field(
        None,
        description="Filtro opcional por source_id o pdf_hash del corpus semántico",
    )
    include_full_chunk: bool = Field(
        False,
        description="Si es true, incluye el chunk completo además de los excerpts",
    )
    excerpt_mode: Literal["query_aware"] = Field(
        "query_aware",
        description="Modo de excerpting a aplicar sobre cada chunk recuperado",
    )
    excerpt_max_chars: int = Field(
        500,
        ge=120,
        le=1200,
        description="Longitud máxima de cada excerpt devuelto",
    )
    excerpt_count: int = Field(
        2,
        ge=1,
        le=3,
        description="Cantidad máxima de excerpts por resultado",
    )
    debug_signals: bool = Field(
        False,
        description="Si es true, expone señales internas de scoring para depuración",
    )


class SemanticSearchResponse(BaseModel):
    results: List[SemanticSearchResult] = Field(default_factory=list, description="Resultados top-k")
    total: int = Field(..., description="Total de resultados devueltos")
    index_version: str = Field(..., description="Versión activa del índice")
    corpus_version: str = Field(..., description="Versión activa del corpus")
    query_time_ms: int = Field(..., description="Latencia total de búsqueda")


class SemanticIndexStatusResponse(BaseModel):
    ready: bool = Field(..., description="Indica si el índice semántico está listo")
    active_index_version: Optional[str] = Field(None, description="Versión activa del índice")
    corpus_version: Optional[str] = Field(None, description="Versión activa del corpus")
    chunking_version: Optional[str] = Field(None, description="Versión activa de chunking")
    windowing_version: Optional[str] = Field(None, description="Versión activa del windowing precomputado")
    embedding_model_version: Optional[str] = Field(None, description="Versión activa del modelo")
    chunk_count: int = Field(0, description="Cantidad total de chunks indexados")
    window_count: int = Field(0, description="Cantidad total de ventanas precomputadas")
    source_count: int = Field(0, description="Cantidad total de fuentes indexadas")
    pending_sources: int = Field(0, description="Cantidad de fuentes pendientes de reindexar")
    last_build_at: Optional[str] = Field(None, description="Fecha del último build exitoso")
    compute_device: Optional[str] = Field(None, description="Device preferido para cálculo de embeddings")
    ingest_job: Optional[SemanticSearchJobStatus] = Field(None, description="Job activo o último job conocido")
    folders: List[SemanticFolderIndexStatus] = Field(default_factory=list, description="Estado por carpeta del índice semántico")


class SemanticEvaluationRequest(BaseModel):
    eval_set_id: Optional[str] = Field(
        None,
        description="Eval set a ejecutar; si se omite se usa el default",
    )
    top_k: int = Field(10, ge=1, le=50, description="Top-k a evaluar")
    include_baseline: bool = Field(True, description="Si es true, compara contra baseline BM25")


class SemanticEvaluationResponse(BaseModel):
    run_id: str = Field(..., description="Identificador del run de evaluación")
    status: Literal["complete", "incomplete", "failed"] = Field(..., description="Estado del run")
    metrics: Dict[str, Any] = Field(default_factory=dict, description="Métricas calculadas")
    comparisons: Dict[str, Any] = Field(default_factory=dict, description="Comparativas y agregados")


class SemanticSourceJobStatus(BaseModel):
    job_id: str = Field(..., description="Identificador del job")
    status: Literal["queued", "running", "completed", "failed", "partial"] = Field(..., description="Estado del job")
    job_type: Literal["prefetch", "on_demand"] = Field(..., description="Tipo de job")
    phase: Optional[str] = Field(None, description="Fase actual del job")
    requested_source_count: int = Field(..., description="Cantidad total de fuentes solicitadas")
    processed_sources: int = Field(..., description="Cantidad de fuentes ya procesadas")
    progress: float = Field(..., description="Progreso estimado entre 0 y 1")
    source_hashes: List[str] = Field(default_factory=list, description="Fuentes incluidas en el job")
    scope_keys: List[str] = Field(default_factory=list, description="Scopes solicitados si aplica")
    pending_source_hashes: List[str] = Field(default_factory=list, description="Fuentes pendientes")
    completed_source_hashes: List[str] = Field(default_factory=list, description="Fuentes completadas")
    current_source_hash: Optional[str] = Field(None, description="Fuente actualmente en proceso")
    accepted_at: str = Field(..., description="Fecha de aceptación")
    started_at: Optional[str] = Field(None, description="Fecha de inicio")
    finished_at: Optional[str] = Field(None, description="Fecha de finalización")
    error: Optional[Dict[str, Any]] = Field(None, description="Error estructurado si falla")
    result: Optional[Dict[str, Any]] = Field(None, description="Último resultado relevante del job")


class SemanticSourceSummaryStatus(BaseModel):
    source_hash: str = Field(..., description="Hash del source")
    source_id: str = Field(..., description="ID del source")
    source_title: str = Field(..., description="Título visible del source")
    ready: bool = Field(..., description="Indica si el summary ya está listo")
    summary_updated_at: Optional[str] = Field(None, description="Fecha de última actualización del summary")
    has_toc: bool = Field(..., description="Indica si el summary incluye ToC embebido")
    has_abstract: bool = Field(..., description="Indica si se detectó abstract")
    has_conclusions: bool = Field(..., description="Indica si se detectaron conclusiones")
    figure_count: int = Field(..., description="Cantidad de figuras detectadas")


class SemanticSourceSummaryStatusResponse(BaseModel):
    summary_version: str = Field(..., description="Versión del summary estructurado")
    embedding_model_version: Optional[str] = Field(None, description="Versión del modelo usado para embeddings")
    source_count: int = Field(..., description="Cantidad total de fuentes en el alcance")
    ready_source_count: int = Field(..., description="Cantidad de fuentes con summary listo")
    pending_source_count: int = Field(..., description="Cantidad de fuentes pendientes de summary")
    last_build_at: Optional[str] = Field(None, description="Fecha del último build exitoso")
    ingest_job: Optional[SemanticSourceJobStatus] = Field(None, description="Job activo o más reciente de summary ingest")
    sources: List[SemanticSourceSummaryStatus] = Field(default_factory=list, description="Estado por source")


class SemanticSourceExpansionStatus(BaseModel):
    source_hash: str = Field(..., description="Hash del source")
    source_id: str = Field(..., description="ID del source")
    source_title: str = Field(..., description="Título visible del source")
    ready: bool = Field(..., description="Indica si la expansión del source ya está lista")
    chunk_count: int = Field(..., description="Cantidad de chunks generados")
    window_count: int = Field(..., description="Cantidad de ventanas generadas")
    last_build_at: Optional[str] = Field(None, description="Fecha de último build exitoso")


class SemanticSourceExpansionStatusResponse(BaseModel):
    expansion_version: str = Field(..., description="Versión del pipeline de expansión por source")
    source_count: int = Field(..., description="Cantidad total de fuentes en el alcance")
    ready_source_count: int = Field(..., description="Cantidad de fuentes ya expandidas")
    pending_source_count: int = Field(..., description="Cantidad de fuentes pendientes")
    expand_job: Optional[SemanticSourceJobStatus] = Field(None, description="Job activo o más reciente de expansión")
    sources: List[SemanticSourceExpansionStatus] = Field(default_factory=list, description="Estado por source")


class SemanticSourceSummaryIngestResponse(BaseModel):
    job_id: str = Field(..., description="Identificador del job")
    status: Literal["queued", "running", "completed", "failed"] = Field(..., description="Estado inicial del job")
    job_type: Literal["prefetch", "on_demand"] = Field(..., description="Tipo de job")
    requested_source_count: int = Field(..., description="Cantidad de fuentes objetivo")
    source_hashes: List[str] = Field(default_factory=list, description="Hashes de fuentes incluidas")
    scope_keys: List[str] = Field(default_factory=list, description="Scopes incluidos")
    accepted_at: str = Field(..., description="Fecha de aceptación")


class SemanticSummarySearchHit(BaseModel):
    source_hash: str = Field(..., description="Hash del source")
    source_id: Optional[str] = Field(None, description="ID del source")
    source_title: str = Field("", description="Título visible del source")
    score: float = Field(..., description="Score final del match de summary")
    dense_score: Optional[float] = Field(None, description="Score denso del match de summary")
    summary_preview: Optional[str] = Field(None, description="Preview útil del summary")
    coverage: Dict[str, Any] = Field(default_factory=dict, description="Cobertura estructural del summary")
    summary: Dict[str, Any] = Field(default_factory=dict, description="Summary estructurado del source")


class SemanticSearchV2Request(BaseModel):
    query: str = Field(..., min_length=1, description="Consulta de búsqueda en lenguaje natural")
    scope_keys: Optional[List[str]] = Field(None, description="Scopes opcionales para limitar la búsqueda")
    source_ids: Optional[List[str]] = Field(None, description="IDs de fuente opcionales")
    source_top_k: int = Field(5, ge=1, le=20, description="Cantidad máxima de matches de summary")
    top_k: int = Field(10, ge=1, le=50, description="Cantidad máxima de excerpts finales")
    excerpt_count: int = Field(2, ge=1, le=3, description="Cantidad máxima de excerpts por resultado")
    excerpt_max_chars: int = Field(500, ge=120, le=1200, description="Longitud máxima de cada excerpt")


class SemanticSearchV2Response(BaseModel):
    phase: str = Field(..., description="Fase actual del flujo v2")
    status: str = Field(..., description="Estado visible del flujo")
    current_stage: Optional[str] = Field(None, description="Etapa interna actual del pipeline")
    query: str = Field(..., description="Query normalizada ejecutada")
    matched_sources: List[SemanticSummarySearchHit] = Field(default_factory=list, description="Fuentes que matchearon en la búsqueda")
    matched_source_count: int = Field(..., description="Cantidad de fuentes relevantes identificadas hasta ahora")
    results: List[SemanticSearchResult] = Field(default_factory=list, description="Resultados finales o parciales por excerpts")
    total: int = Field(..., description="Cantidad de resultados actualmente disponibles")
    excerpt_count: int = Field(..., description="Cantidad de excerpts actualmente disponibles")
    sources_started: int = Field(0, description="Cantidad de fuentes cuya extracción ya comenzó")
    sources_completed: int = Field(..., description="Cantidad de fuentes completamente procesadas")
    current_source_hash: Optional[str] = Field(None, description="Hash de la fuente en proceso, si existe")
    current_source_title: Optional[str] = Field(None, description="Título de la fuente en proceso, si existe")
    is_partial: bool = Field(False, description="Indica si la respuesta aún es parcial y seguirá creciendo")
    summary_job: Optional[SemanticSourceSummaryIngestResponse] = Field(None, description="Job de summary ingest si la fase actual lo requiere")
    expansion_job: Optional[SemanticSourceJobStatus] = Field(None, description="Job de expansión si la fase actual lo requiere")
    summary_status: Optional[SemanticSourceSummaryStatusResponse] = Field(None, description="Estado agregado del summary index")
    expansion_status: Optional[SemanticSourceExpansionStatusResponse] = Field(None, description="Estado agregado de expansiones por source")
    query_time_ms: int = Field(..., description="Latencia total de la orquestación")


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

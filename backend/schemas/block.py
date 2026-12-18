"""
Block Models - Pydantic schemas para blocks de contenido completo
"""
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any, Literal


class Block(BaseModel):
    """Modelo de un bloque de texto semántico del contenido de un PDF"""
    text: str = Field(..., description="Texto del bloque")
    page: int = Field(..., description="Número de página (1-indexed)")
    block_type: Literal["paragraph", "title", "subtitle", "list_item"] = Field(
        ...,
        description="Tipo de bloque semántico",
    )
    pdf_hash: str = Field(..., description="Hash MD5 del PDF")
    embedding: Optional[List[float]] = Field(None, description="Embedding vector (1024 dims)")

    class Config:
        json_schema_extra = {
            "example": {
                "text": "Design justice is a field of theory and practice",
                "page": 5,
                "block_type": "paragraph",
                "pdf_hash": "3d64cbfe8a7b2c1d9e4f5a6b7c8d9e0f",
                "embedding": None,
            }
        }


class BlockWithScore(BaseModel):
    """Modelo de un bloque con score de relevancia"""
    text: str = Field(..., description="Texto del bloque")
    page: int = Field(..., description="Número de página (1-indexed)")
    block_type: str = Field(..., description="Tipo de bloque semántico")
    pdf_hash: str = Field(..., description="Hash MD5 del PDF")
    similarity_score: float = Field(..., description="Score de similitud semántica (0.0-1.0)")
    source: str = Field(..., description="Nombre del PDF fuente")
    source_type: Literal["block"] = Field("block", description="Tipo de fuente")
    is_highlighted: Literal[False] = Field(False, description="Siempre False para blocks")

    class Config:
        json_schema_extra = {
            "example": {
                "text": "The concept of accountability refers to...",
                "page": 8,
                "block_type": "paragraph",
                "pdf_hash": "3d64cbfe8a7b2c1d9e4f5a6b7c8d9e0f",
                "similarity_score": 0.85,
                "source": "Design_Justice.pdf",
                "source_type": "block",
                "is_highlighted": False,
            }
        }


class SearchBlockResponse(BaseModel):
    """Respuesta de búsqueda para un bloque individual"""
    id: str = Field(..., description="ID único del bloque")
    text: str = Field(..., description="Texto del bloque")
    source_type: Literal["block"] = Field("block", description="Tipo de fuente")
    is_highlighted: Literal[False] = Field(False, description="Siempre False para blocks")
    page: int = Field(..., description="Número de página (1-indexed)")
    source: str = Field(..., description="Nombre del PDF fuente")
    pdf_hash: str = Field(..., description="Hash MD5 del PDF")
    similarity_score: float = Field(..., description="Score de similitud semántica")
    block_type: Optional[str] = Field(None, description="Tipo de bloque semántico")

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

"""Highlight domain entity"""
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
import numpy as np
from uuid import uuid4


@dataclass
class Highlight:
    """Representa un highlight extraído de un PDF"""
    
    # Identidad
    id: str = field(default_factory=lambda: str(uuid4()))
    
    # Atributos core
    text: str = ""
    color: str = ""
    page_num: int = 0
    pdf_name: str = ""
    
    # Atributos opcionales
    embedding: Optional[np.ndarray] = None
    cluster_id: Optional[int] = None
    embedding_text: Optional[str] = None
    full_context: Optional[str] = None
    examples: Optional[List[str]] = None
    upload_date: Optional[str] = None
    page_line: Optional[str] = None
    
    def __post_init__(self):
        """Validaciones post-inicialización"""
        if not self.text:
            raise ValueError("Highlight must have text")
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Highlight':
        """Factory method: crear desde dict"""
        # Extraer embedding si existe (puede ser lista o None)
        embedding_data = data.get('embedding')
        embedding = None
        if embedding_data is not None:
            if isinstance(embedding_data, list):
                embedding = np.array(embedding_data)
            elif isinstance(embedding_data, np.ndarray):
                embedding = embedding_data
        
        return cls(
            id=data.get('id', str(uuid4())),
            text=data.get('text', ''),
            color=data.get('color', ''),
            page_num=data.get('page_num', 0),
            pdf_name=data.get('pdf_name', ''),
            embedding=embedding,
            cluster_id=data.get('cluster_id'),
            embedding_text=data.get('embedding_text'),
            full_context=data.get('full_context'),
            examples=data.get('examples'),
            upload_date=data.get('upload_date'),
            page_line=data.get('page_line')
        )
    
    def to_dict(self, include_embedding: bool = False) -> Dict[str, Any]:
        """Serialización a dict"""
        result = {
            'id': self.id,
            'text': self.text,
            'color': self.color,
            'page_num': self.page_num,
            'pdf_name': self.pdf_name,
        }
        
        # Atributos opcionales
        if self.cluster_id is not None:
            result['cluster_id'] = self.cluster_id
        if self.embedding_text:
            result['embedding_text'] = self.embedding_text
        if self.full_context:
            result['full_context'] = self.full_context
        if self.examples:
            result['examples'] = self.examples
        if self.upload_date:
            result['upload_date'] = self.upload_date
        if self.page_line:
            result['page_line'] = self.page_line
        
        # Embedding solo si se solicita explícitamente
        if include_embedding and self.embedding is not None:
            result['embedding'] = self.embedding.tolist()
        
        return result
    
    def is_valid(self) -> bool:
        """Validación de negocio"""
        return bool(self.text and self.text.strip())
    
    def calculate_similarity(self, other: 'Highlight') -> float:
        """Similitud coseno entre embeddings"""
        if self.embedding is None or other.embedding is None:
            return 0.0
        
        # Normalizar vectores
        norm_self = np.linalg.norm(self.embedding)
        norm_other = np.linalg.norm(other.embedding)
        
        if norm_self == 0 or norm_other == 0:
            return 0.0
        
        return float(np.dot(self.embedding, other.embedding) / (norm_self * norm_other))
    
    def __repr__(self) -> str:
        text_preview = self.text[:50] + '...' if len(self.text) > 50 else self.text
        return f"Highlight(id='{self.id[:8]}...', text='{text_preview}', pdf='{self.pdf_name}')"

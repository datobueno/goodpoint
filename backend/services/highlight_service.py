"""Highlight Service - Business logic for highlights"""
from typing import List, Optional, Dict, Any
from backend.models.highlight import Highlight
from backend.repositories.json_storage import JsonStorage


class HighlightService:
    """Servicio de lógica de negocio para highlights"""
    
    def __init__(self, storage: JsonStorage):
        self.storage = storage
    
    def get_all_highlights(self) -> List[Highlight]:
        """Obtiene todos los highlights válidos"""
        return self.storage.load_highlights_objects()
    
    def get_by_pdf(self, pdf_name: str) -> List[Highlight]:
        """Filtra highlights por nombre de PDF"""
        all_highlights = self.get_all_highlights()
        return [h for h in all_highlights if h.pdf_name == pdf_name]
    
    def get_by_cluster(self, cluster_id: int) -> List[Highlight]:
        """Filtra highlights por cluster"""
        all_highlights = self.get_all_highlights()
        return [h for h in all_highlights if h.cluster_id == cluster_id]
    
    def get_by_color(self, color: str) -> List[Highlight]:
        """Filtra highlights por color"""
        all_highlights = self.get_all_highlights()
        return [h for h in all_highlights if h.color.lower() == color.lower()]
    
    def save_highlights(self, highlights: List[Highlight], metadata: Optional[Dict[str, Any]] = None):
        """Guarda highlights con metadata opcional"""
        self.storage.save(highlights, metadata)
    
    def get_count(self) -> int:
        """Cuenta total de highlights"""
        return len(self.get_all_highlights())
    
    def get_pdf_names(self) -> List[str]:
        """Lista de nombres únicos de PDFs"""
        highlights = self.get_all_highlights()
        return list(set(h.pdf_name for h in highlights))
    
    def get_colors(self) -> List[str]:
        """Lista de colores únicos"""
        highlights = self.get_all_highlights()
        return list(set(h.color for h in highlights if h.color))

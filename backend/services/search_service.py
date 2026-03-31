"""Search Service - Fuzzy search and filtering for highlights"""
from typing import List, Set, Optional
from backend.models.highlight import Highlight
from rapidfuzz import fuzz


class SearchService:
    """Servicio para búsqueda y filtrado de highlights"""
    
    def __init__(self, default_fuzzy_threshold: int = 80):
        self.default_fuzzy_threshold = default_fuzzy_threshold
    
    def search_highlights(
        self,
        highlights: List[Highlight],
        query: str = "",
        sources: Optional[List[str]] = None,
        colors: Optional[List[str]] = None,
        pages: Optional[List[int]] = None,
        fuzzy_threshold: Optional[int] = None
    ) -> List[Highlight]:
        """
        Busca y filtra highlights
        
        Args:
            highlights: Lista de highlights a buscar
            query: Texto de búsqueda (fuzzy match)
            sources: Filtro por nombres de PDF
            colors: Filtro por colores
            pages: Filtro por números de página
            fuzzy_threshold: Umbral para fuzzy matching (0-100)
            
        Returns:
            Lista filtrada de highlights
        """
        threshold = fuzzy_threshold or self.default_fuzzy_threshold
        results = highlights
        
        # Filtro por query (fuzzy match)
        if query:
            results = self._fuzzy_filter(results, query, threshold)
        
        # Filtro por sources (PDF names)
        if sources:
            sources_set = set(sources)
            results = [h for h in results if h.pdf_name in sources_set]
        
        # Filtro por colors
        if colors:
            colors_set = set(c.lower() for c in colors)
            results = [h for h in results if h.color.lower() in colors_set]
        
        # Filtro por pages
        if pages:
            pages_set = set(pages)
            results = [h for h in results if h.page_num in pages_set]
        
        return results
    
    def _fuzzy_filter(
        self,
        highlights: List[Highlight],
        query: str,
        threshold: int
    ) -> List[Highlight]:
        """Filtra highlights usando fuzzy matching"""
        query_lower = query.lower()
        matched = []
        
        for h in highlights:
            # Fuzzy match en el texto del highlight
            score = fuzz.partial_ratio(query_lower, h.text.lower())
            
            if score >= threshold:
                matched.append(h)
        
        return matched
    
    def get_unique_sources(self, highlights: List[Highlight]) -> List[str]:
        """Extrae lista única de PDFs"""
        return sorted(list(set(h.pdf_name for h in highlights)))
    
    def get_unique_colors(self, highlights: List[Highlight]) -> List[str]:
        """Extrae lista única de colores"""
        return sorted(list(set(h.color for h in highlights if h.color)))
    
    def get_unique_pages(self, highlights: List[Highlight]) -> List[int]:
        """Extrae lista única de páginas"""
        return sorted(list(set(h.page_num for h in highlights)))
    
    def group_by_pdf(
        self,
        highlights: List[Highlight]
    ) -> dict[str, List[Highlight]]:
        """Agrupa highlights por PDF"""
        grouped = {}
        for h in highlights:
            if h.pdf_name not in grouped:
                grouped[h.pdf_name] = []
            grouped[h.pdf_name].append(h)
        return grouped
    
    def group_by_color(
        self,
        highlights: List[Highlight]
    ) -> dict[str, List[Highlight]]:
        """Agrupa highlights por color"""
        grouped = {}
        for h in highlights:
            color = h.color or "sin_color"
            if color not in grouped:
                grouped[color] = []
            grouped[color].append(h)
        return grouped

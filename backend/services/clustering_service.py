"""Clustering Service - Semantic grouping of highlights"""
import logging
import numpy as np
from typing import List, Dict, Any, Optional, Tuple
from backend.models.highlight import Highlight
from sklearn.cluster import AgglomerativeClustering


logger = logging.getLogger(__name__)


class ClusteringService:
    """Servicio para clustering semántico de highlights"""
    
    def __init__(
        self,
        default_threshold: float = 0.5,
        min_cluster_size: int = 2
    ):
        self.default_threshold = default_threshold
        self.min_cluster_size = min_cluster_size
    
    def cluster_highlights(
        self,
        highlights: List[Highlight],
        threshold: Optional[float] = None
    ) -> List[Highlight]:
        """
        Agrupa highlights por similitud semántica usando embeddings
        
        Args:
            highlights: Lista de highlights con embeddings
            threshold: Umbral de similitud (0-1). Usa default si None
            
        Returns:
            Lista de highlights con cluster_id asignado
        """
        threshold = threshold or self.default_threshold
        
        # Filtrar highlights con embedding válido
        valid_highlights = [h for h in highlights if h.embedding is not None]
        
        if len(valid_highlights) < self.min_cluster_size:
            logger.info("[Clustering] No hay suficientes highlights con embeddings (%s)", len(valid_highlights))
            return highlights
        
        # Extraer embeddings como matriz
        embeddings_matrix = np.array([h.embedding for h in valid_highlights])
        
        # Clustering aglomerativo
        clustering = AgglomerativeClustering(
            n_clusters=None,
            distance_threshold=1 - threshold,  # Convertir similitud a distancia
            metric='cosine',
            linkage='average'
        )
        
        cluster_labels = clustering.fit_predict(embeddings_matrix)
        
        # Asignar cluster_id a highlights
        for highlight, cluster_id in zip(valid_highlights, cluster_labels):
            highlight.cluster_id = int(cluster_id)
        
        logger.info(
            "[Clustering] %s highlights agrupados en %s clusters",
            len(valid_highlights),
            len(set(cluster_labels)),
        )
        
        return highlights
    
    def get_cluster_statistics(
        self,
        highlights: List[Highlight]
    ) -> Dict[int, Dict[str, Any]]:
        """
        Calcula estadísticas por cluster
        
        Returns:
            {cluster_id: {count, avg_similarity, pdfs, colors}}
        """
        stats = {}
        
        # Agrupar por cluster_id
        clusters: Dict[int, List[Highlight]] = {}
        for h in highlights:
            if h.cluster_id is not None:
                if h.cluster_id not in clusters:
                    clusters[h.cluster_id] = []
                clusters[h.cluster_id].append(h)
        
        # Calcular stats por cluster
        for cluster_id, cluster_highlights in clusters.items():
            pdfs = list(set(h.pdf_name for h in cluster_highlights))
            colors = list(set(h.color for h in cluster_highlights if h.color))
            
            # Calcular similitud promedio intra-cluster
            avg_sim = self._calculate_avg_intracluster_similarity(cluster_highlights)
            
            stats[cluster_id] = {
                'count': len(cluster_highlights),
                'avg_similarity': round(avg_sim, 3),
                'pdfs': pdfs,
                'colors': colors
            }
        
        return stats
    
    def _calculate_avg_intracluster_similarity(
        self,
        highlights: List[Highlight]
    ) -> float:
        """Calcula similitud promedio entre todos los pares en un cluster"""
        if len(highlights) < 2:
            return 1.0
        
        similarities = []
        for i in range(len(highlights)):
            for j in range(i + 1, len(highlights)):
                sim = highlights[i].calculate_similarity(highlights[j])
                similarities.append(sim)
        
        return float(np.mean(similarities)) if similarities else 0.0
    
    def find_similar_highlights(
        self,
        query_highlight: Highlight,
        candidates: List[Highlight],
        top_k: int = 5,
        threshold: float = 0.5
    ) -> List[Tuple[Highlight, float]]:
        """
        Encuentra highlights similares a uno dado
        
        Returns:
            Lista de (highlight, similarity_score) ordenada por similitud
        """
        if query_highlight.embedding is None:
            return []
        
        results = []
        for candidate in candidates:
            if candidate.id == query_highlight.id:
                continue
            
            similarity = query_highlight.calculate_similarity(candidate)
            if similarity >= threshold:
                results.append((candidate, similarity))
        
        # Ordenar por similitud descendente
        results.sort(key=lambda x: x[1], reverse=True)
        
        return results[:top_k]

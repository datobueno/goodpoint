"""Embedding service - Business logic for BGE embeddings"""
import numpy as np
import logging
from typing import Optional, Any


logger = logging.getLogger(__name__)


class EmbeddingService:
    """Service for managing BGE model embeddings"""
    
    def __init__(self):
        self._encoder: Optional[Any] = None
        self._reranker: Optional[Any] = None
    
    def get_encoder(self):
        """
        Lazy-load singleton del encoder BGE-m3.
        Solo carga la primera vez, luego reutiliza instancia.
        """
        if self._encoder is None:
            logger.info("[BGE] Cargando encoder BAAI/bge-m3 (primera vez)")
            from sentence_transformers import SentenceTransformer
            self._encoder = SentenceTransformer('BAAI/bge-m3')
        return self._encoder
    
    def get_reranker(self):
        """
        Lazy-load singleton del reranker BGE-reranker-v2-m3.
        Solo carga la primera vez, luego reutiliza instancia.
        """
        if self._reranker is None:
            logger.info("[BGE] Cargando reranker BAAI/bge-reranker-v2-m3 (primera vez)")
            from sentence_transformers import CrossEncoder
            self._reranker = CrossEncoder('BAAI/bge-reranker-v2-m3')
        return self._reranker
    
    def encode_text(self, text: str, normalize: bool = True) -> np.ndarray:
        """
        Generate embedding for text using BGE-m3
        
        Args:
            text: Text to encode
            normalize: Whether to normalize embeddings
        
        Returns:
            Numpy array with embedding vector
        """
        encoder = self.get_encoder()
        return encoder.encode(text, normalize_embeddings=normalize)
    
    def encode_batch(self, texts: list[str], normalize: bool = True) -> np.ndarray:
        """
        Generate embeddings for multiple texts
        
        Args:
            texts: List of texts to encode
            normalize: Whether to normalize embeddings
        
        Returns:
            Numpy array with embedding vectors
        """
        encoder = self.get_encoder()
        return encoder.encode(texts, normalize_embeddings=normalize)
    
    def calculate_similarity(self, embedding1: np.ndarray, embedding2: np.ndarray) -> float:
        """
        Calculate cosine similarity between two embeddings
        
        Args:
            embedding1: First embedding vector
            embedding2: Second embedding vector
        
        Returns:
            Similarity score (0-1)
        """
        return float(np.dot(embedding1, embedding2))


# Global singleton instance
_embedding_service: Optional[EmbeddingService] = None


def get_embedding_service() -> EmbeddingService:
    """Get global embedding service singleton"""
    global _embedding_service
    if _embedding_service is None:
        _embedding_service = EmbeddingService()
    return _embedding_service

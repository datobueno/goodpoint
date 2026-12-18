"""Embedding service - Business logic for BGE embeddings"""
import logging
import os
import threading
import time
from typing import Optional, Any, Callable

import numpy as np
import requests as _http

from backend.core.config import SEMANTIC_SEARCH_EMBED_BATCH_SIZE

_EMBEDDING_SERVER_URL = os.getenv("EMBEDDING_SERVER_URL", "http://127.0.0.1:8001")
_SERVER_RETRY_INTERVAL = 30.0


logger = logging.getLogger(__name__)


def _patch_huggingface_hub_compat() -> None:
    """
    sentence-transformers 2.2.2 still imports `cached_download`, which no longer
    exists in recent huggingface_hub versions. Patch it to hf_hub_download when
    absent so the existing repo stack can keep working.
    """
    try:
        import huggingface_hub  # type: ignore
    except Exception:
        return

    if hasattr(huggingface_hub, "cached_download"):
        return

    hf_hub_download = getattr(huggingface_hub, "hf_hub_download", None)
    if hf_hub_download is None:
        return

    setattr(huggingface_hub, "cached_download", hf_hub_download)


class EmbeddingService:
    """Service for managing BGE model embeddings"""

    def __init__(self):
        self._encoder: Optional[Any] = None
        self._reranker: Optional[Any] = None
        self._device: Optional[str] = None
        self._encoder_lock = threading.Lock()
        self._reranker_lock = threading.Lock()
        self._preload_thread: Optional[threading.Thread] = None
        self._preload_lock = threading.Lock()
        self._server_url = _EMBEDDING_SERVER_URL
        self._server_available: Optional[bool] = None
        self._server_last_check: float = 0.0

    def get_device(self) -> str:
        if self._device is not None:
            return self._device
        try:
            import torch
        except Exception:
            self._device = "cpu"
            return self._device

        if torch.cuda.is_available():
            self._device = "cuda"
        elif getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
            self._device = "mps"
        else:
            self._device = "cpu"
        return self._device
    
    def get_encoder(self):
        """
        Lazy-load singleton del encoder BGE-m3.
        Solo carga la primera vez, luego reutiliza instancia.
        """
        if self._encoder is None:
            with self._encoder_lock:
                if self._encoder is None:
                    device = self.get_device()
                    logger.info("[BGE] Cargando encoder BAAI/bge-m3 (primera vez) en device=%s", device)
                    _patch_huggingface_hub_compat()
                    from sentence_transformers import SentenceTransformer
                    self._encoder = SentenceTransformer('BAAI/bge-m3', device=device)
        return self._encoder
    
    def get_reranker(self):
        """
        Lazy-load singleton del reranker BGE-reranker-v2-m3.
        Solo carga la primera vez, luego reutiliza instancia.
        """
        if self._reranker is None:
            with self._reranker_lock:
                if self._reranker is None:
                    device = self.get_device()
                    logger.info("[BGE] Cargando reranker BAAI/bge-reranker-v2-m3 (primera vez) en device=%s", device)
                    _patch_huggingface_hub_compat()
                    from sentence_transformers import CrossEncoder
                    self._reranker = CrossEncoder('BAAI/bge-reranker-v2-m3', device=device)
        return self._reranker

    def preload_models(self, warmup: bool = True) -> None:
        """Precargar encoder y reranker fuera del camino crítico de la request."""
        if self._is_server_available():
            logger.info("[BGE] Embedding server disponible, omitiendo precarga de modelos locales")
            return
        encoder = self.get_encoder()
        reranker = self.get_reranker()

        if not warmup:
            return

        try:
            encoder.encode(["warmup"], normalize_embeddings=True)
            reranker.predict([["warmup", "warmup"]])
            logger.info("[BGE] Warmup completado")
        except Exception:
            logger.exception("[BGE] Error durante warmup de modelos")

    def schedule_preload(self, warmup: bool = True) -> bool:
        """Lanzar precarga en background solo una vez por proceso."""
        with self._preload_lock:
            if self._preload_thread and self._preload_thread.is_alive():
                return False

            def runner() -> None:
                try:
                    self.preload_models(warmup=warmup)
                finally:
                    with self._preload_lock:
                        self._preload_thread = None

            self._preload_thread = threading.Thread(
                target=runner,
                daemon=True,
                name="bge-preload",
            )
            self._preload_thread.start()
            return True
    
    def _is_server_available(self) -> bool:
        now = time.monotonic()
        if self._server_available and now - self._server_last_check < _SERVER_RETRY_INTERVAL:
            return True
        if not self._server_available and now - self._server_last_check < _SERVER_RETRY_INTERVAL:
            return False
        self._server_last_check = now
        try:
            resp = _http.get(f"{self._server_url}/health", timeout=2.0)
            self._server_available = resp.ok and resp.json().get("ok")
        except Exception:
            self._server_available = False
        if not self._server_available:
            logger.debug("[embedding] Server unavailable, using local model")
        return bool(self._server_available)

    def _encode_via_server(self, texts: list[str]) -> Optional[np.ndarray]:
        try:
            resp = _http.post(
                f"{self._server_url}/encode",
                json={"texts": texts},
                timeout=300.0,
            )
            resp.raise_for_status()
            data = resp.json()
            matrix = np.array(data["embeddings"], dtype=np.float32)
            if matrix.ndim == 1:
                matrix = matrix.reshape(1, -1)
            self._server_available = True
            self._server_last_check = time.monotonic()
            return matrix
        except Exception as exc:
            logger.warning("[embedding] Server encode failed, falling back to local: %s", exc)
            self._server_available = False
            self._server_last_check = time.monotonic()
            return None

    def encode_text(self, text: str, normalize: bool = True) -> np.ndarray:
        if self._is_server_available():
            result = self._encode_via_server([text])
            if result is not None:
                return result[0]
        encoder = self.get_encoder()
        return encoder.encode(text, normalize_embeddings=normalize)

    def encode_batch(
        self,
        texts: list[str],
        normalize: bool = True,
        *,
        batch_size: int = SEMANTIC_SEARCH_EMBED_BATCH_SIZE,
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> np.ndarray:
        if not texts:
            return np.array([]).reshape(0, 1024).astype(np.float32)

        normalized_batch_size = max(1, int(batch_size or SEMANTIC_SEARCH_EMBED_BATCH_SIZE))
        total = len(texts)
        vectors: list[np.ndarray] = []
        done = 0
        fallback_start = 0

        if self._is_server_available():
            for start in range(0, total, normalized_batch_size):
                chunk = texts[start:start + normalized_batch_size]
                result = self._encode_via_server(chunk)
                if result is None:
                    raise RuntimeError(f"Embedding server failed at batch starting at index {start}. Restart the embedding server and retry.")
                vectors.append(result)
                done += len(chunk)
                if progress_callback is not None:
                    progress_callback(done, total)
            return np.vstack(vectors).astype(np.float32)

        # Fallback: local sentence-transformers model (only for texts not yet encoded)
        encoder = self.get_encoder()
        for start in range(fallback_start, total, normalized_batch_size):
            batch = texts[start:start + normalized_batch_size]
            encoded = encoder.encode(
                batch,
                normalize_embeddings=normalize,
                show_progress_bar=False,
            )
            encoded_array = np.asarray(encoded, dtype=np.float32)
            if encoded_array.ndim == 1:
                encoded_array = encoded_array.reshape(1, -1)
            vectors.append(encoded_array)
            done += len(batch)
            if progress_callback is not None:
                progress_callback(done, total)
            try:
                import torch
                if torch.backends.mps.is_available():
                    torch.mps.empty_cache()
            except Exception:
                pass
        return np.vstack(vectors).astype(np.float32)
    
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

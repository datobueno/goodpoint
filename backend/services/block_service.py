"""Block service - Extraer blocks semánticos del contenido completo de PDFs y generar embeddings."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import numpy as np

from backend.core.paths import GENERATED_DIR
from backend.services.embedding_service import get_embedding_service
from backend.services.pdf_content import find_pdf_path_by_hash
from backend.services.pdf_content_cache_service import pdf_content_cache_service


logger = logging.getLogger(__name__)


class Block:
    """Representa un bloque de texto semántico del contenido de un PDF."""

    __slots__ = ["text", "page", "block_type", "pdf_hash", "embedding"]

    def __init__(
        self,
        text: str,
        page: int,
        block_type: str,
        pdf_hash: str,
        embedding: Optional[List[float]] = None,
    ):
        self.text = text
        self.page = page
        self.block_type = block_type
        self.pdf_hash = pdf_hash
        self.embedding = embedding or []

    def to_dict(self) -> Dict[str, Any]:
        """Convertir a diccionario para serialización JSON."""
        return {
            "text": self.text,
            "page": self.page,
            "block_type": self.block_type,
            "pdf_hash": self.pdf_hash,
            "embedding": self.embedding,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Block":
        """Crear Block desde diccionario JSON."""
        return cls(
            text=data.get("text", ""),
            page=data.get("page", 1),
            block_type=data.get("block_type", "paragraph"),
            pdf_hash=data.get("pdf_hash", ""),
            embedding=data.get("embedding", []),
        )

    def __repr__(self) -> str:
        return f"Block(page={self.page}, type={self.block_type}, len={len(self.text)})"


class BlockService:
    """Servicio para extraer blocks semánticos y generar embeddings."""

    def __init__(
        self,
        min_block_length: int = 2,
        max_block_length: int = 500,
        batch_size: int = 100,
    ):
        self.min_block_length = min_block_length
        self.max_block_length = max_block_length
        self.batch_size = batch_size
        self._embedding_service = get_embedding_service()

    def get_indexed_pdf_hashes(self) -> set[str]:
        """Obtener hashes de PDFs que ya tienen blocks indexados."""
        cache_path_json = os.path.join(GENERATED_DIR, "highlights_metadata.json")
        if not os.path.exists(cache_path_json):
            return set()

        try:
            with open(cache_path_json, "r", encoding="utf-8") as file:
                metadata = json.load(file)
        except Exception as exc:
            logger.warning("[BlockService] Error leyendo metadata de blocks: %s", exc)
            return set()

        return {
            str(item.get("pdf_hash") or "").strip()
            for item in metadata.get("highlights", [])
            if item.get("source_type") == "block" and str(item.get("pdf_hash") or "").strip()
        }

    def ensure_pdf_indexed(self, pdf_hash: str) -> int:
        """Indexar blocks de un PDF solo si todavía no existen en caché."""
        normalized_hash = str(pdf_hash or "").strip()
        if not normalized_hash:
            return 0

        if normalized_hash in self.get_indexed_pdf_hashes():
            return 0

        blocks = self.process_pdf(normalized_hash)
        return len(blocks)

    def extract_blocks_from_content(
        self,
        content: Dict[str, Any],
        pdf_hash: str,
    ) -> List[Block]:
        """
        Extraer blocks semánticos del contenido completo de un PDF.

        Args:
            content: Contenido extraído con estructura {pages: [{page_number, blocks: [...]}]}
            pdf_hash: Hash MD5 del PDF

        Returns:
            Lista de Block objects
        """
        blocks: List[Block] = []
        pages = content.get("pages", [])

        for page_data in pages:
            page_num = page_data.get("page_number", 1)
            page_blocks = page_data.get("blocks", [])

            for block_data in page_blocks:
                block_type = block_data.get("type", "paragraph")
                text = block_data.get("text", "").strip()

                if not self._is_valid_block(text):
                    continue

                if len(text) > self.max_block_length:
                    split_blocks = self._split_long_block(text, page_num, block_type, pdf_hash)
                    blocks.extend(split_blocks)
                else:
                    blocks.append(
                        Block(
                            text=text,
                            page=page_num,
                            block_type=block_type,
                            pdf_hash=pdf_hash,
                        )
                    )

        logger.info(
            "[BlockService] Extraídos %d blocks válidos de PDF %s",
            len(blocks),
            pdf_hash[:8],
        )
        return blocks

    def generate_block_embeddings(self, blocks: List[Block]) -> np.ndarray:
        """
        Generar embeddings para una lista de blocks.

        Args:
            blocks: Lista de Block objects

        Returns:
            Numpy array [N, 1024] con embeddings normalizados
        """
        if not blocks:
            return np.array([]).reshape(0, 1024)

        texts = [block.text for block in blocks]
        encoder = self._embedding_service.get_encoder()

        logger.info(
            "[BlockService] Generando embeddings para %d blocks (batch_size=%d)",
            len(texts),
            self.batch_size,
        )

        embeddings = encoder.encode(
            texts,
            normalize_embeddings=True,
            batch_size=self.batch_size,
            show_progress_bar=len(texts) > 50,
        )

        if embeddings.ndim != 2:
            raise ValueError(f"Embeddings debe ser matriz 2D, es {embeddings.ndim}D")

        if embeddings.shape[1] != 1024:
            raise ValueError(f"Dimensión incorrecta: {embeddings.shape[1]} (esperado 1024)")

        logger.info(
            "[BlockService] Embeddings generados: shape=%s",
            embeddings.shape,
        )
        return embeddings

    def update_embeddings_cache(
        self,
        blocks: List[Block],
        embeddings: np.ndarray,
    ) -> None:
        """
        Actualizar caché de embeddings con nuevos blocks.

        Args:
            blocks: Lista de Block objects
            embeddings: Numpy array [N, 1024] con embeddings
        """
        if len(blocks) != embeddings.shape[0]:
            raise ValueError(
                f"Incoherencia: {len(blocks)} blocks pero {embeddings.shape[0]} embeddings"
            )

        cache_path_npy = os.path.join(GENERATED_DIR, "highlights_embeddings.npy")
        cache_path_json = os.path.join(GENERATED_DIR, "highlights_metadata.json")

        os.makedirs(GENERATED_DIR, exist_ok=True)

        existing_embeddings = np.array([]).reshape(0, 1024)
        existing_metadata: List[Dict[str, Any]] = []

        if os.path.exists(cache_path_json):
            try:
                with open(cache_path_json, "r", encoding="utf-8") as file:
                    metadata = json.load(file)
                existing_metadata = metadata.get("highlights", [])
                existing_metadata.extend(
                    [
                        {"text": block.text, "page": block.page, "block_type": block.block_type, "pdf_hash": block.pdf_hash, "source_type": "block"}
                        for block in blocks
                    ]
                )
            except Exception as exc:
                logger.warning("[BlockService] Error cargando metadata existente: %s", exc)
                existing_metadata = [
                    {"text": block.text, "page": block.page, "block_type": block.block_type, "pdf_hash": block.pdf_hash, "source_type": "block"}
                    for block in blocks
                ]
        else:
            existing_metadata = [
                {"text": block.text, "page": block.page, "block_type": block.block_type, "pdf_hash": block.pdf_hash, "source_type": "block"}
                for block in blocks
            ]

        if os.path.exists(cache_path_npy):
            try:
                existing_embeddings = np.load(cache_path_npy)
                if existing_embeddings.ndim == 2 and existing_embeddings.shape[1] == 1024:
                    embeddings = np.vstack([existing_embeddings, embeddings])
                else:
                    logger.warning(
                        "[BlockService] Caché embeddings inválido (shape=%s), usando solo nuevos",
                        existing_embeddings.shape,
                    )
            except Exception as exc:
                logger.warning("[BlockService] Error cargando embeddings existente: %s", exc)

        np.save(cache_path_npy, embeddings)

        with open(cache_path_json, "w", encoding="utf-8") as file:
            json.dump(
                {
                    "highlights": existing_metadata,
                    "model_version": "BAAI/bge-m3",
                    "generated_at": __import__("datetime").datetime.now().isoformat(),
                },
                file,
                ensure_ascii=False,
                indent=2,
            )

        logger.info(
            "[BlockService] Caché actualizada: %d embeddings totales",
            embeddings.shape[0],
        )

    def process_pdf(self, pdf_hash: str) -> List[Block]:
        """
        Procesar un PDF completo y extraer blocks con embeddings.

        Args:
            pdf_hash: Hash MD5 del PDF

        Returns:
            Lista de Block objects con embeddings generados
        """
        pdf_path = find_pdf_path_by_hash(pdf_hash)
        if not pdf_path:
            logger.warning("[BlockService] PDF no encontrado para hash: %s", pdf_hash)
            return []

        content_result = pdf_content_cache_service.get_or_build_content(pdf_hash, pdf_path=pdf_path)
        content = content_result.content
        if not content_result.cached:
            logger.info("[BlockService] Extrayendo contenido completo de PDF %s", pdf_hash[:8])

        try:
            from backend.services.document_outline_service import document_outline_service

            document_outline_service.prime_document_outline(pdf_hash, content)
        except Exception as exc:
            logger.warning(
                "[BlockService] No se pudo preparar el outline cache para %s: %s",
                pdf_hash[:8],
                exc,
            )

        blocks = self.extract_blocks_from_content(content, pdf_hash)

        if not blocks:
            logger.info("[BlockService] No hay blocks válidos en PDF %s", pdf_hash[:8])
            return []

        embeddings = self.generate_block_embeddings(blocks)
        self.update_embeddings_cache(blocks, embeddings)

        for block, embedding in zip(blocks, embeddings):
            block.embedding = embedding.tolist()

        return blocks

    def process_all_pending(self, pdf_hashes: List[str]) -> int:
        """
        Procesar múltiples PDFs y extraer todos los blocks.

        Args:
            pdf_hashes: Lista de hashes de PDFs a procesar

        Returns:
            Cantidad total de blocks extraídos
        """
        total_blocks = 0

        for pdf_hash in pdf_hashes:
            total_blocks += self.ensure_pdf_indexed(pdf_hash)

        return total_blocks

    def _is_valid_block(self, text: str) -> bool:
        """Validar que un block tenga contenido significativo."""
        if not text:
            return False

        words = text.split()
        if len(words) < self.min_block_length:
            return False

        return True

    def _split_long_block(
        self,
        text: str,
        page: int,
        block_type: str,
        pdf_hash: str,
    ) -> List[Block]:
        """Dividir un block muy largo en chunks más pequeños."""
        blocks: List[Block] = []
        words = text.split()

        for i in range(0, len(words), self.max_block_length):
            chunk_words = words[i : i + self.max_block_length]
            chunk_text = " ".join(chunk_words)
            blocks.append(
                Block(
                    text=chunk_text,
                    page=page,
                    block_type=block_type,
                    pdf_hash=pdf_hash,
                )
            )

        return blocks


block_service = BlockService()

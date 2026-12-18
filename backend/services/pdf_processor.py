"""Shared PDF processing service for manual uploads and Zotero imports."""

import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
from fastapi import HTTPException, UploadFile

from backend.core import runtime
from backend.core.config import GENERATED_EXCEL_PATH
from backend.core.errors import http_error
from backend.core.paths import GENERATED_DIR, SCRIPTS_DIR, TEMP_PDFS_DIR
from backend.repositories.workspace_state import GENERATED_JSON_PATH, utc_iso_timestamp
from backend.services.highlight_normalization import normalize_highlight_for_api
from backend.services.highlight_store import (
    assign_paragraphs,
    expand_multi_highlight,
    extract_highlights_from_excel,
    load_highlights_from_json,
    load_highlights_store,
    save_highlights_store,
)
from backend.services.pdf_content import (
    register_pdf_path,
)
from backend.services.pdf_content_cache_service import pdf_content_cache_service
from backend.services.source_metadata_extraction import source_metadata_extraction_service
from backend.services.source_metadata_service import source_metadata_service
from scripts.extraer_subrayados import get_pdf_hash

# Lazy import to avoid circular dependency with supabase_repository
# These are imported only when _upsert_supabase is called


logger = logging.getLogger(__name__)


@dataclass
class PdfBatchFile:
    source_path: str
    processing_filename: str
    storage_filename: str
    display_name: Optional[str] = None
    upload_date: Optional[str] = None
    stable_id_prefix: Optional[str] = None
    zotero_item_key: Optional[str] = None
    zotero_attachment_key: Optional[str] = None


class PdfProcessorService:
    """Business logic shared by manual PDF uploads and Zotero PDF ingestion."""

    def __init__(
        self,
        max_files: int = 10,
        max_size_bytes: int = 25 * 1024 * 1024,
        temp_pdfs_dir: str = "temp_pdfs",
    ):
        self.max_files = max_files
        self.max_size_bytes = max_size_bytes
        self.temp_pdfs_dir = temp_pdfs_dir
        os.makedirs(self.temp_pdfs_dir, exist_ok=True)
        self._process_lock = threading.Lock()

    def validate_uploads(self, files: List[UploadFile]) -> None:
        if not files:
            raise HTTPException(
                status_code=400,
                detail={"error": "INVALID_FILE", "message": "No se enviaron archivos."},
            )

        if len(files) > self.max_files:
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "LIMIT_EXCEEDED",
                    "message": f"Máximo {self.max_files} PDFs permitidos.",
                },
            )

        for upload in files:
            if not (upload.filename and upload.filename.lower().endswith(".pdf")):
                raise HTTPException(
                    status_code=400,
                    detail={"error": "INVALID_FILE", "message": "Solo se permiten archivos PDF."},
                )

    async def process_uploads(self, files: List[UploadFile]) -> Dict[str, Any]:
        self.validate_uploads(files)
        staged_specs: List[PdfBatchFile] = []
        tmpdir = tempfile.mkdtemp()

        try:
            base = datetime.now(timezone.utc)
            for index, upload in enumerate(files):
                file_name = upload.filename or f"file_{index}.pdf"
                content = await upload.read()
                self._validate_local_file(file_name=file_name, file_size=len(content))

                source_path = os.path.join(tmpdir, file_name)
                with open(source_path, "wb") as output_file:
                    output_file.write(content)

                staged_specs.append(
                    PdfBatchFile(
                        source_path=source_path,
                        processing_filename=file_name,
                        storage_filename=file_name,
                        display_name=file_name,
                        upload_date=utc_iso_timestamp(base + timedelta(seconds=index)),
                    )
                )

            return self.process_local_pdfs(staged_specs)
        finally:
            self.cleanup_temp_directory(tmpdir)

    def register_local_pdfs(
        self,
        files: List[PdfBatchFile],
        *,
        prewarm_content_cache: bool = False,
        ensure_block_index: bool = False,
        prime_outline: bool = False,
        zotero_items_by_item_key: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Persist PDFs and register their hashes without running the heavy PDF-highlights extractor.

        This is intended for ingestion paths such as Zotero, where highlights come from an
        external annotations API rather than from embedded PDF highlight extraction.
        """
        if not files:
            raise http_error(400, "INVALID_FILE", "No se enviaron archivos.")
        if len(files) > self.max_files:
            raise http_error(400, "LIMIT_EXCEEDED", f"Máximo {self.max_files} PDFs permitidos.")

        with self._process_lock:
            with tempfile.TemporaryDirectory() as stage_dir:
                staged_files = self._stage_files(stage_dir, files)
                processed_files = self._persist_pdfs(
                    stage_dir,
                    staged_files,
                    prewarm_content_cache=prewarm_content_cache,
                )
                self._prepare_processed_files(
                    processed_files,
                    ensure_block_index=ensure_block_index,
                    prime_outline=prime_outline,
                    zotero_items_by_item_key=zotero_items_by_item_key,
                )
                runtime.HAS_PROCESSED_PDFS = runtime.HAS_PROCESSED_PDFS or bool(processed_files)
                self._upsert_supabase(processed_files, [])

                return {
                    "message": "PDFs registrados exitosamente",
                    "pdfs_processed": len(processed_files),
                    "highlights_extracted": 0,
                    "processed_pdfs": processed_files,
                    "pdf_hash": processed_files[0]["pdf_hash"] if processed_files else None,
                    "pdf_hashes": [
                        {"filename": file_info["display_name"], "hash": file_info["pdf_hash"]}
                        for file_info in processed_files
                    ],
                }

    def process_local_pdfs(self, files: List[PdfBatchFile]) -> Dict[str, Any]:
        if not files:
            raise http_error(400, "INVALID_FILE", "No se enviaron archivos.")
        if len(files) > self.max_files:
            raise http_error(400, "LIMIT_EXCEEDED", f"Máximo {self.max_files} PDFs permitidos.")

        with self._process_lock:
            with tempfile.TemporaryDirectory() as stage_dir:
                staged_files = self._stage_files(stage_dir, files)
                excel_path = self.run_extractor_over_folder(stage_dir)
                extracted_highlights = self._load_stage_highlights(stage_dir, excel_path)
                processed_files = self._persist_pdfs(stage_dir, staged_files, prewarm_content_cache=True)
                self._prepare_processed_files(
                    processed_files,
                    ensure_block_index=False,
                    prime_outline=True,
                )
                enriched_highlights = self._enrich_highlights(extracted_highlights, processed_files)
                merged_highlights = self._merge_highlights_store(enriched_highlights, processed_files)

                self.persist_generated_excel(excel_path)
                colors, _ = self.extract_unique_colors_from_excel(excel_path)
                normalized_highlights = [
                    normalize_highlight_for_api(highlight)
                    for highlight in enriched_highlights
                ]

                runtime.HAS_PROCESSED_PDFS = bool(merged_highlights)
                self._upsert_supabase(processed_files, normalized_highlights)

                return {
                    "message": (
                        "PDFs procesados exitosamente"
                        if normalized_highlights
                        else "No se encontraron highlights en los PDFs."
                    ),
                    "pdfs_processed": len(processed_files),
                    "highlights_extracted": len(normalized_highlights),
                    "unique_colors": len(colors),
                    "colors": colors,
                    "excel_path": (
                        "/generated/resumen_highlights.xlsx"
                        if os.path.isfile(GENERATED_EXCEL_PATH)
                        else None
                    ),
                    "json_path": (
                        "/generated/highlights.json"
                        if os.path.isfile(GENERATED_JSON_PATH)
                        else None
                    ),
                    "pdf_hash": processed_files[0]["pdf_hash"] if processed_files else None,
                    "pdf_hashes": [
                        {"filename": file_info["display_name"], "hash": file_info["pdf_hash"]}
                        for file_info in processed_files
                    ],
                    "processed_pdfs": processed_files,
                }

    def run_extractor_over_folder(self, folder: str) -> str:
        script_path = str(SCRIPTS_DIR / "extraer_subrayados.py")
        excel_path = os.path.join(folder, "resumen_highlights.xlsx")
        cmd = [sys.executable, script_path, folder]
        try:
            subprocess.run(cmd, check=True, capture_output=True)
        except subprocess.CalledProcessError as exc:
            output = exc.stderr.decode() if exc.stderr else exc.stdout.decode() if exc.stdout else str(exc)
            raise http_error(500, "EXTRACTOR_ERROR", f"Error al ejecutar extractor: {output}") from exc
        if not os.path.exists(excel_path):
            raise http_error(500, "EXTRACTOR_ERROR", "No se generó el Excel de highlights.")
        return excel_path

    def persist_generated_excel(self, source_path: str) -> None:
        os.makedirs(GENERATED_DIR, exist_ok=True)
        try:
            shutil.copyfile(source_path, GENERATED_EXCEL_PATH)
        except Exception as exc:
            raise http_error(500, "EXCEL_PERSIST_ERROR", f"No se pudo guardar el Excel: {exc}") from exc

    def extract_unique_colors_from_excel(self, excel_path: str) -> Tuple[List[str], int]:
        wb = openpyxl.load_workbook(excel_path, read_only=True)
        colors: List[str] = []
        rows_with_color = 0
        found_color_column = False
        try:
            for worksheet in wb.worksheets:
                headers = [
                    str(cell.value).strip().lower() if cell.value else ""
                    for cell in next(worksheet.iter_rows(min_row=1, max_row=1))
                ]
                try:
                    color_idx = headers.index("color")
                except ValueError:
                    continue
                found_color_column = True
                for row in worksheet.iter_rows(min_row=2):
                    color_val = str(row[color_idx].value or "").strip()
                    if not color_val:
                        continue
                    rows_with_color += 1
                    colors.append(color_val)
        finally:
            wb.close()

        if not found_color_column:
            raise http_error(400, "MISSING_COLOR", "No se encontró la columna 'color' en el Excel generado.")

        return self._dedupe_preserve_order(colors), rows_with_color

    def cleanup_temp_directory(self, tmpdir: str) -> None:
        if os.path.exists(tmpdir):
            try:
                shutil.rmtree(tmpdir)
            except Exception as exc:
                logger.warning("[PdfProcessor] No se pudo limpiar %s: %s", tmpdir, exc)

    def _stage_files(self, stage_dir: str, files: List[PdfBatchFile]) -> List[PdfBatchFile]:
        staged_files: List[PdfBatchFile] = []
        for file_info in files:
            processing_filename = file_info.processing_filename or os.path.basename(file_info.source_path)
            if not processing_filename.lower().endswith(".pdf"):
                raise http_error(400, "INVALID_FILE", "Solo se permiten archivos PDF.")
            if not os.path.isfile(file_info.source_path):
                raise http_error(404, "PDF_NOT_FOUND", f"No se encontró el PDF local: {file_info.source_path}")

            file_size = os.path.getsize(file_info.source_path)
            self._validate_local_file(file_name=processing_filename, file_size=file_size)

            staged_path = os.path.join(stage_dir, processing_filename)
            shutil.copyfile(file_info.source_path, staged_path)
            staged_files.append(
                PdfBatchFile(
                    source_path=staged_path,
                    processing_filename=processing_filename,
                    storage_filename=file_info.storage_filename or processing_filename,
                    display_name=file_info.display_name or processing_filename,
                    upload_date=file_info.upload_date,
                    stable_id_prefix=file_info.stable_id_prefix,
                    zotero_item_key=file_info.zotero_item_key,
                    zotero_attachment_key=file_info.zotero_attachment_key,
                )
            )

        return staged_files

    def _load_stage_highlights(self, stage_dir: str, excel_path: str) -> List[Dict[str, Any]]:
        json_source = os.path.join(stage_dir, "highlights.json")
        if os.path.isfile(json_source):
            return load_highlights_from_json(json_source)

        raw_highlights = extract_highlights_from_excel(excel_path)
        expanded: List[Dict[str, Any]] = []
        for highlight in raw_highlights:
            expanded.extend(expand_multi_highlight(highlight))
        return assign_paragraphs(expanded)

    def _persist_pdfs(
        self,
        stage_dir: str,
        files: List[PdfBatchFile],
        *,
        prewarm_content_cache: bool,
    ) -> List[Dict[str, Any]]:
        os.makedirs(TEMP_PDFS_DIR, exist_ok=True)
        os.makedirs(GENERATED_DIR, exist_ok=True)

        processed_files: List[Dict[str, Any]] = []
        for file_info in files:
            source_path = os.path.join(stage_dir, file_info.processing_filename)
            if not os.path.exists(source_path):
                logger.warning("[PdfProcessor] source_path no existe: %s", source_path)
                continue

            destination_path = os.path.join(self.temp_pdfs_dir, file_info.storage_filename)
            shutil.copyfile(source_path, destination_path)
            pdf_hash = get_pdf_hash(destination_path)
            register_pdf_path(pdf_hash, destination_path)

            if prewarm_content_cache:
                pdf_content_cache_service.prime_content(pdf_hash, pdf_path=destination_path)

            processed_files.append(
                {
                    "processing_filename": file_info.processing_filename,
                    "storage_filename": file_info.storage_filename,
                    "storage_path": destination_path,
                    "display_name": file_info.display_name or file_info.processing_filename,
                    "upload_date": file_info.upload_date,
                    "stable_id_prefix": file_info.stable_id_prefix,
                    "zotero_item_key": file_info.zotero_item_key,
                    "zotero_attachment_key": file_info.zotero_attachment_key,
                    "pdf_hash": pdf_hash,
                    "highlight_count": 0,
                }
            )

        return processed_files

    def _extract_source_metadata(self, processed_files: List[Dict[str, Any]]) -> None:
        for file_info in processed_files:
            pdf_hash = str(file_info.get("pdf_hash") or "").strip()
            if not pdf_hash:
                continue

            display_name = str(file_info.get("display_name") or file_info.get("processing_filename") or "").strip() or None
            source_metadata_service.start_job(pdf_hash, source=display_name)
            try:
                extraction_result = source_metadata_extraction_service.extract_source_metadata(
                    pdf_hash=pdf_hash,
                    pdf_path=str(file_info.get("storage_path") or "").strip() or None,
                    display_name=display_name,
                )
                source_metadata_service.persist_extraction_result(
                    pdf_hash=pdf_hash,
                    source=display_name,
                    extraction_result=extraction_result,
                    zotero_item_key=str(file_info.get("zotero_item_key") or "").strip() or None,
                    zotero_attachment_key=str(file_info.get("zotero_attachment_key") or "").strip() or None,
                )
            except Exception as exc:
                logger.warning("[PdfProcessor] Error extrayendo metadata para %s: %s", pdf_hash, exc)
                source_metadata_service.complete_job(
                    pdf_hash,
                    status="failed",
                    source=display_name,
                    selected_strategy="processing_error",
                    error=str(exc),
                )

    def _prepare_processed_files(
        self,
        processed_files: List[Dict[str, Any]],
        *,
        ensure_block_index: bool,
        prime_outline: bool,
        zotero_items_by_item_key: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> None:
        if not processed_files:
            return

        self._extract_source_metadata(processed_files)

        if zotero_items_by_item_key:
            for file_info in processed_files:
                pdf_hash = str(file_info.get("pdf_hash") or "").strip()
                zotero_item_key = str(file_info.get("zotero_item_key") or "").strip()
                zotero_item = zotero_items_by_item_key.get(zotero_item_key)
                if not pdf_hash or not zotero_item:
                    continue
                try:
                    source_metadata_service.apply_zotero_item(pdf_hash=pdf_hash, zotero_item=zotero_item)
                except Exception as exc:
                    logger.warning(
                        "[PdfProcessor] Error fusionando metadata Zotero para %s: %s",
                        pdf_hash[:8],
                        exc,
                    )

        if ensure_block_index:
            from backend.services.block_service import block_service

            for file_info in processed_files:
                pdf_hash = str(file_info.get("pdf_hash") or "").strip()
                if not pdf_hash:
                    continue
                try:
                    indexed_blocks = block_service.ensure_pdf_indexed(pdf_hash)
                    logger.info(
                        "[PdfProcessor] Indexed %d blocks for %s",
                        indexed_blocks,
                        pdf_hash[:8],
                    )
                except Exception as exc:
                    logger.warning(
                        "[PdfProcessor] Error indexando blocks para %s: %s",
                        pdf_hash[:8],
                        exc,
                    )

        if prime_outline:
            from backend.services.document_outline_service import document_outline_service

            for file_info in processed_files:
                pdf_hash = str(file_info.get("pdf_hash") or "").strip()
                display_name = str(file_info.get("display_name") or "").strip() or None
                if not pdf_hash:
                    continue
                document_outline_service.prime_document_outline(
                    pdf_hash,
                    source_label=display_name,
                )

    def _enrich_highlights(
        self,
        highlights: List[Dict[str, Any]],
        processed_files: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        records_by_alias: Dict[str, Dict[str, Any]] = {}
        counters: Dict[str, int] = {}

        for file_info in processed_files:
            for alias in self._build_processing_aliases(file_info["processing_filename"]):
                records_by_alias.setdefault(alias, file_info)
            counters[file_info["processing_filename"]] = 0

        for highlight in highlights:
            source_value = str(highlight.get("source") or highlight.get("article") or "").strip()
            record = self._match_processed_file(source_value, records_by_alias)
            if not record:
                continue

            record["highlight_count"] += 1
            highlight["pdf_hash"] = record["pdf_hash"]
            highlight["source"] = record["display_name"]
            highlight["article"] = record["display_name"]
            if record.get("upload_date"):
                highlight["upload_date"] = record["upload_date"]
            if record.get("zotero_item_key"):
                highlight["zotero_item_key"] = record["zotero_item_key"]
            if record.get("zotero_attachment_key"):
                highlight["zotero_attachment_key"] = record["zotero_attachment_key"]
            if record.get("stable_id_prefix"):
                counters[record["processing_filename"]] += 1
                highlight["id"] = f"{record['stable_id_prefix']}-{counters[record['processing_filename']]}"

        return highlights

    def _merge_highlights_store(
        self,
        highlights: List[Dict[str, Any]],
        processed_files: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        store_path, existing_highlights = load_highlights_store()
        processed_hashes = {
            file_info["pdf_hash"]
            for file_info in processed_files
            if str(file_info.get("pdf_hash") or "").strip()
        }
        processed_attachment_keys = {
            str(file_info.get("zotero_attachment_key") or "").strip()
            for file_info in processed_files
            if str(file_info.get("zotero_attachment_key") or "").strip()
        }

        def should_replace(highlight: Dict[str, Any]) -> bool:
            highlight_id = str(highlight.get("id") or "")
            if highlight_id.startswith("manual-"):
                return False

            pdf_hash = str(highlight.get("pdf_hash") or "").strip()
            if pdf_hash and pdf_hash in processed_hashes:
                return True

            attachment_key = str(highlight.get("zotero_attachment_key") or "").strip()
            return bool(attachment_key and attachment_key in processed_attachment_keys)

        merged = [highlight for highlight in existing_highlights if not should_replace(highlight)]
        merged.extend(highlights)
        save_highlights_store(store_path, merged)
        return merged

    def _upsert_supabase(
        self,
        processed_files: List[Dict[str, Any]],
        normalized_highlights: List[Dict[str, Any]],
    ) -> None:
        try:
            # Lazy import to avoid circular dependency
            from backend.repositories.supabase_repository import insert_highlights, insert_source

            for file_info in processed_files:
                insert_source(hash=file_info["pdf_hash"], filename=file_info["display_name"])

            highlights_for_db = [
                {
                    "id": highlight.get("id"),
                    "highlighted_text": highlight.get("highlighted_text") or highlight.get("text", ""),
                    "embedded_text": highlight.get("embedded_text") or highlight.get("embedding_text"),
                    "color_label": highlight.get("color", ""),
                    "color_hex": highlight.get("color_hex"),
                    "source_hash": highlight.get("pdf_hash"),
                    "page": highlight.get("page"),
                    "line_start": highlight.get("line_start") or highlight.get("lineStart"),
                    "line_end": highlight.get("line_end") or highlight.get("lineEnd"),
                    "position_confidence": (
                        highlight.get("position_confidence")
                        or highlight.get("positionConfidence")
                    ),
                    "is_paragraph_start": (
                        highlight.get("is_paragraph_start")
                        or highlight.get("isParagraphStart", False)
                    ),
                    "cluster_id": highlight.get("cluster_id") or highlight.get("clusterId"),
                    "paragraph": highlight.get("paragraph"),
                    "highlight_parts": highlight.get("highlight_parts"),
                }
                for highlight in normalized_highlights
            ]
            if highlights_for_db:
                insert_highlights(highlights_for_db)
        except Exception as exc:
            logger.warning("[PdfProcessor] Error guardando en Supabase: %s", exc)

    def _match_processed_file(
        self,
        source_value: str,
        records_by_alias: Dict[str, Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        normalized_source = self._normalize_processing_name(source_value)
        if not normalized_source:
            return None
        if normalized_source in records_by_alias:
            return records_by_alias[normalized_source]

        for alias, record in records_by_alias.items():
            if normalized_source.startswith(alias) or alias in normalized_source:
                return record
        return None

    def _build_processing_aliases(self, filename: str) -> List[str]:
        basename = os.path.basename(filename)
        stem, _ = os.path.splitext(basename)
        aliases = [basename, stem]
        return [
            alias
            for alias in {self._normalize_processing_name(item) for item in aliases}
            if alias
        ]

    def _normalize_processing_name(self, value: str) -> str:
        cleaned = str(value or "").strip().lower()
        if cleaned.endswith(".pdf"):
            cleaned = cleaned[:-4]
        return cleaned

    def _validate_local_file(self, *, file_name: str, file_size: int) -> None:
        if file_size > self.max_size_bytes:
            raise http_error(
                413,
                "LIMIT_EXCEEDED",
                f"Archivo '{file_name}' excede el límite de 25 MB.",
            )

    def _dedupe_preserve_order(self, items: List[str]) -> List[str]:
        seen = set()
        result: List[str] = []
        for item in items:
            if item in seen:
                continue
            seen.add(item)
            result.append(item)
        return result


pdf_processor_service = PdfProcessorService()

"""PDF Processor Service - Business logic for PDF processing"""
import os
import shutil
import tempfile
import json
import logging
from pathlib import Path
from typing import List, Dict, Any, Tuple
from fastapi import UploadFile, HTTPException


logger = logging.getLogger(__name__)


class PdfProcessorService:
    """Servicio para procesamiento de PDFs"""
    
    def __init__(
        self,
        max_files: int = 10,
        max_size_bytes: int = 25 * 1024 * 1024,
        temp_pdfs_dir: str = "temp_pdfs"
    ):
        self.max_files = max_files
        self.max_size_bytes = max_size_bytes
        self.temp_pdfs_dir = temp_pdfs_dir
        os.makedirs(self.temp_pdfs_dir, exist_ok=True)
    
    def validate_uploads(self, files: List[UploadFile]) -> None:
        """Valida archivos subidos"""
        if not files:
            raise HTTPException(
                status_code=400,
                detail={"error": "INVALID_FILE", "message": "No se enviaron archivos."}
            )
        
        if len(files) > self.max_files:
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "LIMIT_EXCEEDED",
                    "message": f"Máximo {self.max_files} PDFs permitidos."
                }
            )
        
        for f in files:
            if not (f.filename and f.filename.lower().endswith(".pdf")):
                raise HTTPException(
                    status_code=400,
                    detail={"error": "INVALID_FILE", "message": "Solo se permiten archivos PDF."}
                )
    
    async def save_uploads_to_temp(
        self, 
        files: List[UploadFile]
    ) -> Tuple[str, Dict[str, str]]:
        """
        Guarda uploads en directorio temporal y retorna path + mapa filename→hash
        
        Returns:
            (tmpdir_path, filename_to_hash_map)
        """
        tmpdir = tempfile.mkdtemp()
        filename_to_hash = {}
        
        try:
            for idx, upload in enumerate(files):
                file_name = upload.filename or f"file_{idx}.pdf"
                content = await upload.read()
                
                if len(content) > self.max_size_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail={
                            "error": "LIMIT_EXCEEDED",
                            "message": f"Archivo '{file_name}' excede el límite de 25 MB."
                        }
                    )
                
                dest_path = os.path.join(tmpdir, file_name)
                with open(dest_path, "wb") as out:
                    out.write(content)
            
            return tmpdir, filename_to_hash
            
        except Exception as e:
            # Cleanup on error
            if os.path.exists(tmpdir):
                shutil.rmtree(tmpdir)
            raise
    
    def copy_pdfs_to_permanent_storage(
        self,
        tmpdir: str,
        files: List[UploadFile]
    ) -> Dict[str, str]:
        """
        Copia PDFs de temp a storage permanente y calcula hashes
        
        Returns:
            filename_to_hash map
        """
        from scripts.extraer_subrayados import get_pdf_hash
        
        filename_to_hash = {}
        
        for idx, upload in enumerate(files):
            file_name = upload.filename or f"file_{idx}.pdf"
            source_path = os.path.join(tmpdir, file_name)
            
            if os.path.exists(source_path):
                dest_path = os.path.join(self.temp_pdfs_dir, file_name)
                try:
                    shutil.copy(source_path, dest_path)
                    pdf_hash = get_pdf_hash(dest_path)
                    filename_to_hash[file_name] = pdf_hash
                    logger.info("[PdfProcessor] PDF guardado: %s (hash: %s...)", file_name, pdf_hash[:8])
                except Exception as e:
                    logger.warning("[PdfProcessor] No se pudo copiar %s: %s", file_name, e)
        
        return filename_to_hash
    
    def build_upload_date_map(self, files: List[UploadFile]) -> Dict[str, str]:
        """Construye mapa de fechas de upload por filename"""
        from datetime import datetime, timezone
        
        upload_dates = {}
        now_str = datetime.now(timezone.utc).isoformat()
        
        for upload in files:
            if upload.filename:
                # Remove .pdf extension for mapping
                key = upload.filename[:-4] if upload.filename.endswith('.pdf') else upload.filename
                upload_dates[key] = now_str
        
        return upload_dates
    
    def add_pdf_hashes_to_highlights(
        self,
        highlights: List[Dict[str, Any]],
        filename_to_hash: Dict[str, str]
    ) -> List[Dict[str, Any]]:
        """Añade pdf_hash a cada highlight basado en su source"""
        for h in highlights:
            source = h.get('source', '')
            
            # Buscar filename que coincide con source
            for filename, hash_val in filename_to_hash.items():
                if source.startswith(filename) or filename in source:
                    h['pdf_hash'] = hash_val
                    break
        
        return highlights
    
    def cleanup_temp_directory(self, tmpdir: str) -> None:
        """Limpia directorio temporal"""
        if os.path.exists(tmpdir):
            try:
                shutil.rmtree(tmpdir)
            except Exception as e:
                logger.warning("[PdfProcessor] No se pudo limpiar %s: %s", tmpdir, e)

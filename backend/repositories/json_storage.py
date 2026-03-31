"""JSON Storage Repository - Data access layer"""
import json
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from backend.models.highlight import Highlight


logger = logging.getLogger(__name__)


class JsonStorage:
    """Maneja lectura/escritura de highlights en JSON"""
    
    def __init__(self, base_dir: Path):
        path = Path(base_dir)
        if path.suffix == ".json":
            self.base_dir = path.parent
            self.highlights_file = path
        else:
            self.base_dir = path
            self.highlights_file = self.base_dir / "highlights.json"
        self.highlights_api_file = self.base_dir / "highlights_api.json"

    def _extract_highlights(self, data: Any) -> List[Dict[str, Any]]:
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("highlights"), list):
            return data["highlights"]
        return []
    
    def load(self) -> List[Dict[str, Any]]:
        """Lee highlights desde JSON con fallback automático"""
        # Intenta cache primero
        if self.highlights_api_file.exists():
            try:
                data = json.loads(self.highlights_api_file.read_text())
                if self._validate_structure(data):
                    return self._extract_highlights(data)
            except Exception as e:
                logger.warning("Failed to read %s: %s", self.highlights_api_file, e)
        
        # Fallback a source of truth
        if self.highlights_file.exists():
            try:
                data = json.loads(self.highlights_file.read_text())
                if self._validate_structure(data):
                    return self._extract_highlights(data)
            except Exception as e:
                logger.warning("Error reading %s: %s", self.highlights_file, e)
        
        return []
    
    def save(self, highlights: List[Highlight], metadata: Optional[Dict[str, Any]] = None):
        """Guarda highlights con escritura atómica"""
        del metadata
        data = [h.to_dict() for h in highlights]
        
        # Escritura atómica en source of truth
        self._write_atomic(self.highlights_file, data)
        
        # Regenera cache
        self._write_atomic(self.highlights_api_file, data)
    
    def _write_atomic(self, path: Path, data: Any):
        """Escribe JSON sin corrupción (temp + rename)"""
        temp_path = path.with_suffix('.tmp')
        try:
            temp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
            temp_path.replace(path)  # Atómico en POSIX
        except Exception as e:
            if temp_path.exists():
                temp_path.unlink()
            raise e
    
    def _validate_structure(self, data: Dict[str, Any]) -> bool:
        """Valida estructura JSON"""
        return isinstance(data, list) or (
            isinstance(data, dict) and
            'highlights' in data and
            isinstance(data['highlights'], list)
        )
    
    def load_highlights_objects(self) -> List[Highlight]:
        """Carga y convierte a objetos Highlight"""
        raw_data = self.load()
        highlights = []
        
        for item in raw_data:
            try:
                highlight = Highlight.from_dict(item)
                if highlight.is_valid():
                    highlights.append(highlight)
            except Exception as e:
                logger.warning("Skipping invalid highlight: %s", e)
        
        return highlights

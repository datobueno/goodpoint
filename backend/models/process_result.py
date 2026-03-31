"""Process result model"""
from dataclasses import dataclass
from typing import List


@dataclass
class ProcessResult:
    """Result of PDF processing operation"""
    
    highlights_count: int
    clusters_count: int
    processed_files: List[str]
    
    def to_dict(self) -> dict:
        """Convert to dict for JSON serialization"""
        return {
            'highlights_count': self.highlights_count,
            'clusters_count': self.clusters_count,
            'processed_files': self.processed_files
        }

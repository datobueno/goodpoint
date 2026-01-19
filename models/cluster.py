"""Cluster domain model"""
from dataclasses import dataclass
from typing import List


@dataclass
class Cluster:
    """Domain entity representing a semantic cluster of highlights"""
    
    id: int
    title: str
    summary: str
    color: str
    highlight_ids: List[str]
    
    @classmethod
    def from_dict(cls, data: dict) -> 'Cluster':
        """Factory method to create Cluster from dict"""
        return cls(**data)
    
    def to_dict(self) -> dict:
        """Convert to dict for JSON serialization"""
        return {
            'id': self.id,
            'title': self.title,
            'summary': self.summary,
            'color': self.color,
            'highlight_ids': self.highlight_ids
        }
    
    def add_highlight(self, highlight_id: str):
        """Add highlight to cluster"""
        if highlight_id not in self.highlight_ids:
            self.highlight_ids.append(highlight_id)
    
    def remove_highlight(self, highlight_id: str):
        """Remove highlight from cluster"""
        if highlight_id in self.highlight_ids:
            self.highlight_ids.remove(highlight_id)

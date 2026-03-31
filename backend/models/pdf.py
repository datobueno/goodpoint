"""PDF domain model"""
from dataclasses import dataclass
from datetime import datetime


@dataclass
class PDF:
    """Domain entity representing a PDF document"""
    
    filename: str
    upload_date: datetime
    page_count: int
    
    @classmethod
    def from_dict(cls, data: dict) -> 'PDF':
        """Factory method to create PDF from dict"""
        upload_date = data['upload_date']
        if isinstance(upload_date, str):
            upload_date = datetime.fromisoformat(upload_date.replace('Z', '+00:00'))
        
        return cls(
            filename=data['filename'],
            upload_date=upload_date,
            page_count=data['page_count']
        )
    
    def to_dict(self) -> dict:
        """Convert to dict for JSON serialization"""
        return {
            'filename': self.filename,
            'upload_date': self.upload_date.isoformat(),
            'page_count': self.page_count
        }

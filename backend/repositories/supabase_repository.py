"""
Repository for Supabase operations
"""
from typing import List, Dict, Any, Optional
from backend.services.supabase_client import get_supabase

def insert_source(hash: str, filename: str, content_cache: Optional[Dict] = None) -> Dict[str, Any]:
    """Insert or update a source (PDF)"""
    supabase = get_supabase()
    
    data = {
        "hash": hash,
        "filename": filename,
        "content_cache": content_cache
    }
    
    # Upsert: insert or update if exists
    result = supabase.table("sources").upsert(data, on_conflict="hash").execute()
    return result.data[0] if result.data else None

def insert_highlights(highlights: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Insert multiple highlights (batch)"""
    supabase = get_supabase()
    
    if not highlights:
        return []
    
    # Upsert: insert or update if exists
    result = supabase.table("highlights").upsert(highlights, on_conflict="id").execute()
    return result.data

def get_highlights(limit: int = 100, offset: int = 0) -> List[Dict[str, Any]]:
    """Get highlights with pagination"""
    supabase = get_supabase()
    
    result = supabase.table("highlights") \
        .select("*") \
        .order("created_at", desc=True) \
        .range(offset, offset + limit - 1) \
        .execute()
    
    return result.data

def get_source_by_hash(hash: str) -> Optional[Dict[str, Any]]:
    """Get source by hash"""
    supabase = get_supabase()
    
    result = supabase.table("sources") \
        .select("*") \
        .eq("hash", hash) \
        .limit(1) \
        .execute()
    
    return result.data[0] if result.data else None

def update_highlight_color_label(highlight_id: str, color_label: str) -> Optional[Dict[str, Any]]:
    """Update color_label for a highlight"""
    supabase = get_supabase()
    
    result = supabase.table("highlights") \
        .update({"color_label": color_label}) \
        .eq("id", highlight_id) \
        .execute()
    
    return result.data[0] if result.data else None

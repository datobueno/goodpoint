"""
Supabase client singleton.

The public/open-source baseline should boot without requiring Supabase.
This module therefore resolves configuration lazily and only raises when the
optional adapter is actually used.
"""
from __future__ import annotations

import os
from typing import Any

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional dependency
    def load_dotenv(*args: Any, **kwargs: Any) -> bool:
        return False

try:
    from supabase import Client, create_client
except ImportError:  # pragma: no cover - optional dependency
    Client = Any  # type: ignore[misc,assignment]
    create_client = None


SUPABASE_URL = ""
SUPABASE_SERVICE_KEY = ""
_env_loaded = False
_supabase_client: Client | None = None


def _load_supabase_env() -> None:
    global SUPABASE_URL, SUPABASE_SERVICE_KEY, _env_loaded

    if _env_loaded:
        return

    load_dotenv()
    SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
    SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
    _env_loaded = True


def is_supabase_configured() -> bool:
    _load_supabase_env()
    return bool(create_client and SUPABASE_URL and SUPABASE_SERVICE_KEY)


def get_supabase() -> Client:
    """Get the optional Supabase client singleton."""
    global _supabase_client

    _load_supabase_env()

    if create_client is None:
        raise RuntimeError("Supabase adapter requires the optional 'supabase' package.")

    if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
        raise RuntimeError(
            "Supabase adapter is not configured. Define SUPABASE_URL and SUPABASE_SERVICE_KEY."
        )

    if _supabase_client is None:
        _supabase_client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)

    return _supabase_client

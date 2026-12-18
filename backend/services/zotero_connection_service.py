import logging
import os
import threading
from datetime import datetime, timezone
from typing import Any, Dict, Optional

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional dependency
    def load_dotenv(*args: Any, **kwargs: Any) -> bool:
        return False

from backend.core.paths import PROJECT_ROOT
from backend.repositories.workspace_state import (
    get_zotero_processing_summary,
    load_zotero_connection,
    load_zotero_snapshot,
    save_zotero_connection,
    save_zotero_snapshot,
    utc_iso_timestamp,
)
from backend.services.zotero_api import ZoteroApiClient, ZoteroApiError, ZoteroCredentials


logger = logging.getLogger(__name__)

_active_credentials: Optional[ZoteroCredentials] = None
_env_loaded = False
_initialization_lock = threading.Lock()
_initialization_thread: Optional[threading.Thread] = None


def get_active_zotero_credentials() -> Optional[ZoteroCredentials]:
    return _active_credentials


def ensure_active_zotero_credentials() -> Optional[ZoteroCredentials]:
    credentials = get_active_zotero_credentials()
    if credentials:
        return credentials

    api_key = _load_zotero_api_key_from_env()
    if not api_key:
        return None

    try:
        _verify_and_store_credentials(api_key)
    except ZoteroApiError as exc:
        logger.error("[zotero] Failed to lazily initialize credentials: %s", exc.message)
        return None
    return get_active_zotero_credentials()


def set_active_zotero_credentials(credentials: Optional[ZoteroCredentials]) -> None:
    global _active_credentials
    _active_credentials = credentials


def _load_zotero_api_key_from_env() -> Optional[str]:
    """Load Zotero API key from .env/.env.local or the process environment."""
    global _env_loaded
    if not _env_loaded:
        load_dotenv(PROJECT_ROOT / ".env")
        load_dotenv(PROJECT_ROOT / ".env.local", override=True)
        _env_loaded = True

    api_key = os.getenv("ZOTERO_API_KEY", "").strip()
    return api_key if api_key else None


def _verify_and_store_credentials(api_key: str) -> Dict[str, Any]:
    """Verify API key and store credentials. Returns connection info."""
    client = ZoteroApiClient(api_key=api_key)
    key_info = client.verify_key_access()

    user_id = str(key_info.get("userID") or "").strip()
    username = str(key_info.get("username") or "").strip() or None
    access = key_info.get("access") or {}
    user_access = access.get("user") or {}

    if not user_id:
        raise ZoteroApiError(
            502,
            "ZOTERO_INVALID_RESPONSE",
            "Zotero did not return a user ID for the provided API key.",
        )
    if not user_access.get("library"):
        raise ZoteroApiError(
            403,
            "ZOTERO_LIBRARY_ACCESS_REQUIRED",
            "The Zotero API key must have read access to My Library.",
        )
    if user_access.get("write"):
        raise ZoteroApiError(
            400,
            "ZOTERO_READ_ONLY_KEY_REQUIRED",
            "Use a dedicated read-only Zotero API key for this integration.",
        )

    credentials = ZoteroCredentials(user_id=user_id, api_key=api_key)
    set_active_zotero_credentials(credentials)
    
    return {
        "user_id": user_id,
        "username": username,
    }


def initialize_zotero_connection() -> Optional[Dict[str, Any]]:
    """
    Initialize Zotero connection from environment variable on startup.
    Returns connection info if successful, None if no API key configured.
    """
    api_key = _load_zotero_api_key_from_env()
    if not api_key:
        logger.info("[zotero] No ZOTERO_API_KEY configured in environment")
        return None

    try:
        info = _verify_and_store_credentials(api_key)
        
        connection = {
            "provider": "zotero",
            "status": "connected",
            "library_id": info["user_id"],
            "username": info["username"],
            "permission_scope": "read",
            "connected_at": utc_iso_timestamp(datetime.now(timezone.utc)),
            "last_synced_at": None,
            "last_error": None,
        }
        save_zotero_connection(connection)
        
        logger.info("[zotero] Connected to library '%s' (%s)", info["username"], info["user_id"])
        return connection
    except ZoteroApiError as exc:
        logger.error("[zotero] Failed to initialize connection: %s", exc.message)
        return None


def _run_zotero_connection_initialization() -> None:
    global _initialization_thread
    try:
        initialize_zotero_connection()
    except Exception:
        logger.exception("[zotero] Unexpected error during background connection initialization")
    finally:
        with _initialization_lock:
            _initialization_thread = None


def schedule_zotero_connection_initialization() -> bool:
    """
    Start Zotero connection initialization in the background so API startup stays responsive.
    Returns True only when a new worker thread is launched.
    """
    global _initialization_thread

    if not _load_zotero_api_key_from_env():
        return False

    with _initialization_lock:
        if _initialization_thread and _initialization_thread.is_alive():
            return False

        _initialization_thread = threading.Thread(
            target=_run_zotero_connection_initialization,
            daemon=True,
            name="zotero-connection-init",
        )
        _initialization_thread.start()
        return True


def is_zotero_connection_initializing() -> bool:
    thread = _initialization_thread
    return bool(thread and thread.is_alive())


class ZoteroConnectionService:
    def get_status(self) -> Dict[str, Any]:
        connection = load_zotero_connection()
        snapshot = load_zotero_snapshot()
        return self._normalize_connection(connection, snapshot)

    def update_status(
        self,
        *,
        status: str,
        last_error: Optional[str] = None,
        last_synced_at: Optional[str] = None,
        library_id: Optional[str] = None,
        username: Optional[str] = None,
    ) -> Dict[str, Any]:
        connection = load_zotero_connection()
        connection["provider"] = "zotero"
        connection["status"] = status
        connection["permission_scope"] = "read"
        if library_id is not None:
            connection["library_id"] = library_id
        if username is not None:
            connection["username"] = username
        if last_synced_at is not None:
            connection["last_synced_at"] = last_synced_at
        connection["last_error"] = last_error
        save_zotero_connection(connection)
        snapshot = load_zotero_snapshot()
        return self._normalize_connection(connection, snapshot)

    def _normalize_connection(
        self,
        connection: Dict[str, Any],
        snapshot: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        status = str(connection.get("status") or "disconnected")
        if status in {"disconnected", "error"} and is_zotero_connection_initializing():
            status = "syncing"

        resolved_snapshot = snapshot or load_zotero_snapshot()
        last_synced_at = self._optional_string(connection.get("last_synced_at")) or self._optional_string(
            resolved_snapshot.get("synced_at")
        )
        summary = get_zotero_processing_summary(resolved_snapshot)
        return {
            "provider": "zotero",
            "status": status,
            "library_id": self._optional_string(connection.get("library_id")),
            "username": self._optional_string(connection.get("username")),
            "permission_scope": "read",
            "last_synced_at": last_synced_at,
            "last_error": self._optional_string(connection.get("last_error")),
            **summary,
        }

    @staticmethod
    def _optional_string(value: Any) -> Optional[str]:
        cleaned = str(value).strip() if value is not None else ""
        return cleaned or None


zotero_connection_service = ZoteroConnectionService()

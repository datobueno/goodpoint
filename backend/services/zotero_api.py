import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import requests


logger = logging.getLogger(__name__)

ZOTERO_API_BASE = "https://api.zotero.org"
ZOTERO_API_VERSION = "3"
ZOTERO_PAGE_SIZE = 100
ZOTERO_TIMEOUT_SECONDS = 20


class ZoteroApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


@dataclass
class ZoteroCredentials:
    user_id: str
    api_key: str


class ZoteroApiClient:
    def __init__(self, api_key: str, user_id: Optional[str] = None):
        self.api_key = str(api_key or "").strip()
        self.user_id = str(user_id or "").strip() or None

    def verify_key_access(self) -> Dict[str, Any]:
        response = self._request("GET", "/keys/current")
        if not isinstance(response, dict):
            raise ZoteroApiError(
                502,
                "ZOTERO_INVALID_RESPONSE",
                "Unexpected response received while validating the Zotero API key.",
            )
        return response

    def fetch_all_collections(self) -> List[Dict[str, Any]]:
        self._require_user_id()
        return self._request_paginated(f"/users/{self.user_id}/collections")

    def fetch_collection_versions(
        self,
        *,
        since: int = 0,
        if_modified_since_version: Optional[int] = None,
    ) -> Tuple[Dict[str, int], Optional[int], bool]:
        self._require_user_id()
        headers: Optional[Dict[str, str]] = None
        if if_modified_since_version and if_modified_since_version > 0:
            headers = {"If-Modified-Since-Version": str(if_modified_since_version)}

        response = self._request_raw(
            "GET",
            f"/users/{self.user_id}/collections",
            params={
                "format": "versions",
                "since": max(0, int(since or 0)),
            },
            headers=headers,
            allow_not_modified=True,
        )
        last_modified_version = self._parse_last_modified_version(response)
        if response.status_code == 304:
            return {}, last_modified_version, True

        payload = response.json() if response.text.strip() else {}
        if not isinstance(payload, dict):
            raise ZoteroApiError(
                502,
                "ZOTERO_INVALID_RESPONSE",
                "Unexpected collection versions response received from Zotero.",
            )

        versions: Dict[str, int] = {}
        for key, version in payload.items():
            normalized_key = str(key or "").strip()
            if not normalized_key:
                continue
            try:
                versions[normalized_key] = int(version)
            except (TypeError, ValueError):
                continue
        return versions, last_modified_version, False

    def fetch_deleted(self, *, since: int) -> Tuple[Dict[str, Any], Optional[int]]:
        self._require_user_id()
        response = self._request_raw(
            "GET",
            f"/users/{self.user_id}/deleted",
            params={"since": max(0, int(since or 0))},
        )
        payload = response.json() if response.text.strip() else {}
        if not isinstance(payload, dict):
            raise ZoteroApiError(
                502,
                "ZOTERO_INVALID_RESPONSE",
                "Unexpected deleted objects response received from Zotero.",
            )
        return payload, self._parse_last_modified_version(response)

    def fetch_collections_by_keys(self, collection_keys: List[str]) -> List[Dict[str, Any]]:
        self._require_user_id()
        normalized_keys = [str(key or "").strip() for key in collection_keys if str(key or "").strip()]
        if not normalized_keys:
            return []
        response = self._request(
            "GET",
            f"/users/{self.user_id}/collections",
            params={
                "collectionKey": ",".join(normalized_keys),
            },
        )
        if not isinstance(response, list):
            raise ZoteroApiError(
                502,
                "ZOTERO_INVALID_RESPONSE",
                "Unexpected collections-by-key response received from Zotero.",
            )
        return response

    def fetch_all_top_level_items(self) -> List[Dict[str, Any]]:
        self._require_user_id()
        return self._request_paginated(f"/users/{self.user_id}/items/top")

    def fetch_top_level_item_versions(
        self,
        *,
        since: int = 0,
        if_modified_since_version: Optional[int] = None,
    ) -> Tuple[Dict[str, int], Optional[int], bool]:
        self._require_user_id()
        headers: Optional[Dict[str, str]] = None
        if if_modified_since_version and if_modified_since_version > 0:
            headers = {"If-Modified-Since-Version": str(if_modified_since_version)}

        response = self._request_raw(
            "GET",
            f"/users/{self.user_id}/items/top",
            params={
                "format": "versions",
                "since": max(0, int(since or 0)),
            },
            headers=headers,
            allow_not_modified=True,
        )
        last_modified_version = self._parse_last_modified_version(response)
        if response.status_code == 304:
            return {}, last_modified_version, True

        payload = response.json() if response.text.strip() else {}
        if not isinstance(payload, dict):
            raise ZoteroApiError(
                502,
                "ZOTERO_INVALID_RESPONSE",
                "Unexpected item versions response received from Zotero.",
            )

        versions: Dict[str, int] = {}
        for key, version in payload.items():
            normalized_key = str(key or "").strip()
            if not normalized_key:
                continue
            try:
                versions[normalized_key] = int(version)
            except (TypeError, ValueError):
                continue
        return versions, last_modified_version, False

    def fetch_items_by_keys(self, item_keys: List[str]) -> List[Dict[str, Any]]:
        self._require_user_id()
        normalized_keys = [str(key or "").strip() for key in item_keys if str(key or "").strip()]
        if not normalized_keys:
            return []
        response = self._request(
            "GET",
            f"/users/{self.user_id}/items",
            params={
                "itemKey": ",".join(normalized_keys),
            },
        )
        if not isinstance(response, list):
            raise ZoteroApiError(
                502,
                "ZOTERO_INVALID_RESPONSE",
                "Unexpected items-by-key response received from Zotero.",
            )
        return response

    def fetch_collection_top_items(self, collection_key: str) -> List[Dict[str, Any]]:
        self._require_user_id()
        normalized_key = str(collection_key or "").strip()
        if not normalized_key:
            return []
        response = self._request(
            "GET",
            f"/users/{self.user_id}/collections/{normalized_key}/items/top",
        )
        if not isinstance(response, list):
            raise ZoteroApiError(
                502,
                "ZOTERO_INVALID_RESPONSE",
                "Unexpected collection items response received from Zotero.",
            )
        return response

    def fetch_item_children(self, item_key: str) -> List[Dict[str, Any]]:
        self._require_user_id()
        return self._request_paginated(f"/users/{self.user_id}/items/{item_key}/children")

    def fetch_item_annotations(self, item_key: str) -> List[Dict[str, Any]]:
        """Fetch annotation child items for a specific Zotero item."""
        self._require_user_id()
        children = self._request_paginated(f"/users/{self.user_id}/items/{item_key}/children")
        return [
            child for child in children
            if (child.get("data") or child).get("itemType") == "annotation"
        ]

    def fetch_attachment_annotations(self, attachment_key: str) -> List[Dict[str, Any]]:
        """Fetch annotations for a specific attachment (PDF)."""
        self._require_user_id()
        children = self._request_paginated(f"/users/{self.user_id}/items/{attachment_key}/children")
        annotations: List[Dict[str, Any]] = []
        for child in children:
            data = child.get("data") or child
            if data.get("itemType") != "annotation":
                continue

            parent_item = str(data.get("parentItem") or "").strip()
            if parent_item and parent_item != attachment_key:
                continue

            annotations.append(child)

        return annotations

    def download_item_file(self, item_key: str) -> bytes:
        self._require_user_id()
        response = self._request_raw("GET", f"/users/{self.user_id}/items/{item_key}/file")
        if not response.content:
            raise ZoteroApiError(
                502,
                "ZOTERO_EMPTY_FILE",
                "Zotero returned an empty file payload.",
            )
        return response.content

    def _request_paginated(
        self,
        path: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        start = 0

        while True:
            query = {
                "format": "json",
                "limit": ZOTERO_PAGE_SIZE,
                "start": start,
            }
            if params:
                query.update(params)

            batch = self._request("GET", path, params=query)
            if not isinstance(batch, list):
                raise ZoteroApiError(
                    502,
                    "ZOTERO_INVALID_RESPONSE",
                    "Unexpected paginated response received from Zotero.",
                )

            results.extend(batch)
            if len(batch) < ZOTERO_PAGE_SIZE:
                break

            start += len(batch)

        return results

    def _headers(self) -> Dict[str, str]:
        return {
            "Accept": "application/json",
            "Zotero-API-Key": self.api_key,
            "Zotero-API-Version": ZOTERO_API_VERSION,
        }

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Any:
        response = self._request_raw(method, path, params=params)
        if not response.text.strip():
            return {}

        try:
            return response.json()
        except ValueError as exc:
            url = f"{ZOTERO_API_BASE}{path}"
            logger.warning("[zotero] Invalid JSON response from %s", url)
            raise ZoteroApiError(
                502,
                "ZOTERO_INVALID_RESPONSE",
                "Zotero returned an invalid JSON payload.",
            ) from exc

    def _request_raw(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        allow_not_modified: bool = False,
    ) -> requests.Response:
        if not self.api_key:
            raise ZoteroApiError(400, "ZOTERO_API_KEY_REQUIRED", "A Zotero API key is required.")

        url = f"{ZOTERO_API_BASE}{path}"

        try:
            response = requests.request(
                method=method,
                url=url,
                headers={**self._headers(), **(headers or {})},
                params=params,
                timeout=ZOTERO_TIMEOUT_SECONDS,
            )
        except requests.Timeout as exc:
            raise ZoteroApiError(504, "ZOTERO_TIMEOUT", "The Zotero request timed out.") from exc
        except requests.RequestException as exc:
            raise ZoteroApiError(
                502,
                "ZOTERO_NETWORK_ERROR",
                f"Could not reach Zotero: {exc}",
            ) from exc

        if response.status_code == 304 and allow_not_modified:
            return response
        if response.status_code == 403:
            raise ZoteroApiError(
                403,
                "ZOTERO_FORBIDDEN",
                "The Zotero API key is invalid or does not have the required access.",
            )
        if response.status_code == 404:
            raise ZoteroApiError(404, "ZOTERO_NOT_FOUND", "The requested Zotero resource was not found.")
        if response.status_code == 429:
            raise ZoteroApiError(
                429,
                "ZOTERO_RATE_LIMIT",
                "Zotero rate limit exceeded. Try again in a moment.",
            )
        if not response.ok:
            body = response.text.strip()
            detail = f" {body[:200]}" if body else ""
            raise ZoteroApiError(
                502,
                "ZOTERO_REQUEST_FAILED",
                f"Zotero request failed with HTTP {response.status_code}.{detail}",
            )
        return response

    @staticmethod
    def _parse_last_modified_version(response: requests.Response) -> Optional[int]:
        raw_value = str(response.headers.get("Last-Modified-Version") or "").strip()
        if not raw_value:
            return None
        try:
            return int(raw_value)
        except ValueError:
            return None

    def _require_user_id(self) -> None:
        if not self.user_id:
            raise ZoteroApiError(
                400,
                "ZOTERO_USER_ID_REQUIRED",
                "A Zotero user ID is required for this request.",
            )

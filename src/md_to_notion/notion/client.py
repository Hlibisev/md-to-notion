"""Small raw HTTP client for the Notion API."""

from __future__ import annotations

import json
import time
from collections.abc import Iterable
from typing import Any

import httpx

from md_to_notion.errors import NotionApiError

NOTION_BASE_URL = "https://api.notion.com/v1"


class NotionClient:
    """A minimal Notion API client that supports current file upload endpoints."""

    def __init__(
        self,
        *,
        token: str,
        notion_version: str,
        timeout_seconds: float = 120.0,
        retry_attempts: int = 4,
        user_agent: str = "md-to-notion/0.1.0",
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.token = token
        self.notion_version = notion_version
        self.retry_attempts = retry_attempts
        self._client = httpx.Client(
            base_url=NOTION_BASE_URL,
            timeout=timeout_seconds,
            transport=transport,
            headers={
                "Authorization": f"Bearer {token}",
                "Notion-Version": notion_version,
                "User-Agent": user_agent,
            },
        )

    def close(self) -> None:
        """Close the underlying HTTP client."""

        self._client.close()

    def __enter__(self) -> "NotionClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        """Send a request and return the JSON response."""

        last_error: NotionApiError | None = None
        for attempt in range(self.retry_attempts + 1):
            response = self._client.request(method, path, **kwargs)
            if response.status_code < 400:
                if not response.content:
                    return {}
                data = response.json()
                if isinstance(data, dict):
                    return data
                raise NotionApiError("Notion returned a non-object JSON response.")

            retry_after = response.headers.get("Retry-After")
            should_retry = response.status_code == 429 or response.status_code >= 500
            last_error = _build_api_error(response)
            if attempt < self.retry_attempts and should_retry:
                delay = float(retry_after) if retry_after else min(2**attempt, 8)
                time.sleep(delay)
                continue
            raise last_error

        assert last_error is not None
        raise last_error

    def append_children(
        self,
        block_id: str,
        children: list[dict[str, Any]],
        *,
        after: str | None = None,
    ) -> dict[str, Any]:
        """Append up to 100 children to a page or block."""

        if len(children) > 100:
            raise ValueError("Notion accepts at most 100 block children per append request.")
        payload: dict[str, Any] = {"children": children}
        if after:
            payload["after"] = after
        return self.request("PATCH", f"/blocks/{block_id}/children", json=payload)

    def append_children_chunked(
        self,
        block_id: str,
        children: list[dict[str, Any]],
        *,
        chunk_size: int = 100,
    ) -> list[dict[str, Any]]:
        """Append children in API-sized chunks and return all responses."""

        responses: list[dict[str, Any]] = []
        for chunk in _chunks(children, chunk_size):
            responses.append(self.append_children(block_id, list(chunk)))
        return responses

    def retrieve_block_children(self, block_id: str, *, page_size: int = 100) -> list[dict[str, Any]]:
        """Retrieve all direct child blocks of a page or block."""

        results: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            params: dict[str, Any] = {"page_size": page_size}
            if cursor:
                params["start_cursor"] = cursor
            data = self.request("GET", f"/blocks/{block_id}/children", params=params)
            results.extend(data.get("results", []))
            if not data.get("has_more"):
                break
            cursor = data.get("next_cursor")
        return results

    def archive_block(self, block_id: str) -> dict[str, Any]:
        """Move a block to trash."""

        return self.request("PATCH", f"/blocks/{block_id}", json={"in_trash": True})

    def retrieve_page(self, page_id: str) -> dict[str, Any]:
        """Retrieve page metadata."""

        return self.request("GET", f"/pages/{page_id}")

    def search_pages(self, query: str, *, page_size: int = 10) -> list[dict[str, Any]]:
        """Search pages shared with the integration by title."""

        data = self.request(
            "POST",
            "/search",
            json={
                "query": query,
                "filter": {"value": "page", "property": "object"},
                "sort": {"direction": "descending", "timestamp": "last_edited_time"},
                "page_size": page_size,
            },
        )
        return data.get("results", [])

    def create_file_upload(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Create a Notion File Upload object."""

        return self.request("POST", "/file_uploads", json=payload)

    def send_file_upload(
        self,
        file_upload_id: str,
        *,
        filename: str,
        content: bytes,
        content_type: str,
        part_number: int | None = None,
    ) -> dict[str, Any]:
        """Send file bytes to an existing File Upload object."""

        data = {"part_number": str(part_number)} if part_number is not None else None
        files = {"file": (filename, content, content_type)}
        return self.request(
            "POST",
            f"/file_uploads/{file_upload_id}/send",
            data=data,
            files=files,
        )

    def complete_file_upload(self, file_upload_id: str) -> dict[str, Any]:
        """Complete a multi-part File Upload."""

        return self.request("POST", f"/file_uploads/{file_upload_id}/complete", json={})


def _build_api_error(response: httpx.Response) -> NotionApiError:
    try:
        data = response.json()
    except json.JSONDecodeError:
        data = {}
    message = data.get("message") if isinstance(data, dict) else None
    code = data.get("code") if isinstance(data, dict) else None
    detail = f"Notion API error {response.status_code}"
    if code:
        detail += f" ({code})"
    if message:
        detail += f": {message}"
    return NotionApiError(detail, status_code=response.status_code, response_text=response.text)


def _chunks(items: list[dict[str, Any]], size: int) -> Iterable[list[dict[str, Any]]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]

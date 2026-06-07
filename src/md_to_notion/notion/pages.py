"""Notion page resolution helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote, urlparse

from md_to_notion.errors import PageResolutionError
from md_to_notion.notion.client import NotionClient

_UUID_RE = re.compile(
    r"(?P<uuid>[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})"
)
_HEX_32_RE = re.compile(r"(?<![0-9a-fA-F])(?P<hex>[0-9a-fA-F]{32})(?![0-9a-fA-F])")


@dataclass(frozen=True)
class ResolvedPage:
    """Resolved Notion page metadata."""

    id: str
    title: str | None = None


def extract_page_id(value: str) -> str | None:
    """Extract and hyphenate a Notion page ID from a URL or raw ID string."""

    decoded = unquote(value.strip())

    uuid_match = _UUID_RE.search(decoded)
    if uuid_match:
        return uuid_match.group("uuid").lower()

    parsed = urlparse(decoded)
    candidates = [decoded]
    if parsed.query:
        candidates.append(parsed.query)
    if parsed.fragment:
        candidates.append(parsed.fragment)

    for candidate in candidates:
        hex_match = _HEX_32_RE.search(candidate)
        if hex_match:
            raw = hex_match.group("hex").lower()
            return f"{raw[0:8]}-{raw[8:12]}-{raw[12:16]}-{raw[16:20]}-{raw[20:32]}"
    return None


def resolve_page(client: NotionClient, page: str) -> ResolvedPage:
    """Resolve a Notion page by URL/raw ID or by title search."""

    page_id = extract_page_id(page)
    if page_id:
        data = client.retrieve_page(page_id)
        return ResolvedPage(id=page_id, title=extract_page_title(data))

    candidates = client.search_pages(page, page_size=10)
    if not candidates:
        raise PageResolutionError(
            f"No Notion page found for title '{page}'. Make sure the page is shared with the integration."
        )

    exact_matches = [item for item in candidates if (extract_page_title(item) or "").casefold() == page.casefold()]
    selected = exact_matches[0] if exact_matches else candidates[0]
    title = extract_page_title(selected)
    page_id = selected.get("id")
    if not page_id:
        raise PageResolutionError(f"Search result for '{page}' did not contain a page ID.")
    return ResolvedPage(id=str(page_id), title=title)


def extract_page_title(page: dict[str, Any]) -> str | None:
    """Extract a page title from a Notion page object."""

    properties = page.get("properties", {})
    if isinstance(properties, dict):
        for value in properties.values():
            if not isinstance(value, dict):
                continue
            if value.get("type") == "title":
                title_items = value.get("title", []) or []
                text = "".join(str(item.get("plain_text", "")) for item in title_items if isinstance(item, dict))
                return text or None

    title = page.get("title")
    if isinstance(title, list):
        text = "".join(str(item.get("plain_text", "")) for item in title if isinstance(item, dict))
        return text or None
    return None


def block_plain_text(block: dict[str, Any]) -> str:
    """Extract rich text from a block, if the block type supports it."""

    block_type = block.get("type")
    if not block_type:
        return ""
    body = block.get(block_type, {})
    if not isinstance(body, dict):
        return ""
    rich_text = body.get("rich_text", []) or []
    return "".join(str(item.get("plain_text", "")) for item in rich_text if isinstance(item, dict))

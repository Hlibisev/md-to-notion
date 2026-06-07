"""Local media resolution and upload helpers."""

from __future__ import annotations

import math
import mimetypes
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from md_to_notion.errors import MediaError
from md_to_notion.notion.client import NotionClient

IMAGE_EXTENSIONS = {".bmp", ".gif", ".heic", ".jpeg", ".jpg", ".png", ".svg", ".tif", ".tiff", ".webp", ".ico", ".avif", ".apng"}
PDF_EXTENSIONS = {".pdf"}
AUDIO_EXTENSIONS = {".aac", ".adts", ".mid", ".midi", ".mp3", ".mpga", ".m4a", ".m4b", ".oga", ".ogg", ".opus", ".wav", ".wma", ".weba", ".flac"}
VIDEO_EXTENSIONS = {".amv", ".asf", ".wmv", ".avi", ".f4v", ".flv", ".gifv", ".m4v", ".mp4", ".mkv", ".webm", ".mov", ".qt", ".mpeg", ".mpg", ".ogv", ".3gp", ".3g2"}
MEDIA_EXTENSIONS = IMAGE_EXTENSIONS | PDF_EXTENSIONS | AUDIO_EXTENSIONS | VIDEO_EXTENSIONS


@dataclass(frozen=True)
class MediaSource:
    """Resolved media reference from Markdown."""

    kind: str
    original_url: str
    path: Path | None = None
    external_url: str | None = None
    missing: bool = False

    @property
    def key(self) -> str:
        if self.path:
            return str(self.path)
        return self.external_url or self.original_url


class MediaCatalog:
    """Resolve Markdown media URLs relative to an input folder."""

    def __init__(self, *, root: Path, markdown_path: Path, media_dir: Path, strict: bool = True) -> None:
        self.root = root.resolve()
        self.markdown_path = markdown_path.resolve()
        self.media_dir = media_dir.resolve()
        self.strict = strict

    def resolve(self, url: str) -> MediaSource:
        """Resolve a Markdown URL to local or external media."""

        cleaned = _clean_markdown_url(url)
        parsed = urlparse(cleaned)
        if parsed.scheme in {"http", "https"}:
            return MediaSource(kind="external", original_url=url, external_url=cleaned)
        if parsed.scheme in {"data", "mailto", "tel"}:
            return MediaSource(kind="unsupported", original_url=url, external_url=cleaned)

        local_path = self._resolve_local_path(cleaned)
        if local_path is None:
            if self.strict:
                raise MediaError(f"Referenced local media file was not found: {url}")
            return MediaSource(kind="missing", original_url=url, missing=True)

        return MediaSource(kind="local", original_url=url, path=local_path)

    def collect_local_media(self, tokens: list[dict[str, Any]]) -> list[Path]:
        """Collect unique local media paths referenced by image or local media links."""

        paths: dict[str, Path] = {}
        for token in _walk_tokens(tokens):
            token_type = token.get("type")
            if token_type not in {"image", "link"}:
                continue
            url = str(token.get("attrs", {}).get("url", ""))
            if not url:
                continue
            try:
                source = self.resolve(url)
            except MediaError:
                if self.strict:
                    raise
                continue
            if source.path and (token_type == "image" or source.path.suffix.lower() in MEDIA_EXTENSIONS):
                paths[str(source.path)] = source.path
        return list(paths.values())

    def _resolve_local_path(self, raw_url: str) -> Path | None:
        path_part = raw_url.split("#", 1)[0].split("?", 1)[0]
        path_part = unquote(path_part).strip()
        if not path_part:
            return None

        candidates = [
            (self.markdown_path.parent / path_part),
            (self.root / path_part),
            (self.media_dir / Path(path_part).name),
        ]
        for candidate in candidates:
            resolved = candidate.resolve()
            if not _is_relative_to(resolved, self.root):
                continue
            if resolved.exists() and resolved.is_file():
                return resolved
        return None


class NotionMediaUploader:
    """Upload local files to Notion and return File Upload IDs."""

    def __init__(self, *, client: NotionClient, max_part_bytes: int = 20 * 1024 * 1024) -> None:
        self.client = client
        self.max_part_bytes = max_part_bytes

    def upload_many(self, paths: list[Path]) -> dict[str, str]:
        """Upload multiple paths and return a path-to-file-upload-ID map."""

        result: dict[str, str] = {}
        for path in paths:
            result[str(path)] = self.upload(path)
        return result

    def upload(self, path: Path) -> str:
        """Upload one file with single-part or multi-part mode."""

        resolved = path.resolve()
        content_type = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
        size = resolved.stat().st_size
        if size <= self.max_part_bytes:
            return self._upload_single_part(resolved, content_type)
        return self._upload_multi_part(resolved, content_type, size)

    def _upload_single_part(self, path: Path, content_type: str) -> str:
        created = self.client.create_file_upload(
            {
                "mode": "single_part",
                "filename": path.name,
                "content_type": content_type,
            }
        )
        upload_id = str(created["id"])
        content = path.read_bytes()
        sent = self.client.send_file_upload(
            upload_id,
            filename=path.name,
            content=content,
            content_type=content_type,
        )
        return str(sent.get("id", upload_id))

    def _upload_multi_part(self, path: Path, content_type: str, size: int) -> str:
        parts = math.ceil(size / self.max_part_bytes)
        created = self.client.create_file_upload(
            {
                "mode": "multi_part",
                "filename": path.name,
                "content_type": content_type,
                "number_of_parts": parts,
            }
        )
        upload_id = str(created["id"])
        with path.open("rb") as handle:
            for part_number in range(1, parts + 1):
                content = handle.read(self.max_part_bytes)
                self.client.send_file_upload(
                    upload_id,
                    filename=path.name,
                    content=content,
                    content_type=content_type,
                    part_number=part_number,
                )
        completed = self.client.complete_file_upload(upload_id)
        return str(completed.get("id", upload_id))


def media_block_type(path_or_url: str) -> str:
    """Return the best Notion media block type for a path or URL."""

    suffix = Path(urlparse(path_or_url).path).suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        return "image"
    if suffix in PDF_EXTENSIONS:
        return "pdf"
    if suffix in AUDIO_EXTENSIONS:
        return "audio"
    if suffix in VIDEO_EXTENSIONS:
        return "video"
    return "file"


def file_object_for_source(source: MediaSource, upload_ids: dict[str, str]) -> dict[str, Any]:
    """Build a Notion file object for a resolved media source."""

    if source.kind == "external" and source.external_url:
        return {"type": "external", "external": {"url": source.external_url}}
    if source.path:
        upload_id = upload_ids.get(str(source.path))
        if not upload_id:
            raise MediaError(f"No Notion File Upload ID found for media: {source.path}")
        return {"type": "file_upload", "file_upload": {"id": upload_id}}
    raise MediaError(f"Cannot build a Notion file object for media reference: {source.original_url}")


def _clean_markdown_url(url: str) -> str:
    cleaned = url.strip()
    if cleaned.startswith("<") and cleaned.endswith(">"):
        cleaned = cleaned[1:-1]
    return cleaned


def _walk_tokens(tokens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for token in tokens or []:
        result.append(token)
        children = token.get("children")
        if isinstance(children, list):
            result.extend(_walk_tokens(children))
    return result


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False

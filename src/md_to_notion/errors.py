"""Package-specific exceptions."""

from __future__ import annotations


class MdToNotionError(RuntimeError):
    """Base exception for md-to-notion."""


class FolderError(MdToNotionError):
    """Raised when the input folder contract cannot be satisfied."""


class NotionApiError(MdToNotionError):
    """Raised when the Notion API returns an error."""

    def __init__(self, message: str, *, status_code: int | None = None, response_text: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.response_text = response_text


class PageResolutionError(MdToNotionError):
    """Raised when the target page cannot be resolved."""


class MediaError(MdToNotionError):
    """Raised when local media cannot be resolved or uploaded."""

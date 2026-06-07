"""Configuration models for md-to-notion."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

DEFAULT_NOTION_VERSION = "2026-03-11"


class PublishConfig(BaseModel):
    """Runtime configuration for a publish operation."""

    md_name: str | None = None
    toggle_name: str | None = None
    env_file: Path | None = None
    token_env_names: tuple[str, ...] = ("NOTION_TOKEN", "Notion_token", "NOTION_API_KEY", "NOTION_KEY")
    notion_version: str = DEFAULT_NOTION_VERSION
    upload_mode: Literal["auto", "external_only"] = "auto"
    dedupe_toggle: bool = False
    dry_run: bool = False
    dry_run_out: Path | None = None
    strict_media: bool = True
    chunk_size: int = 100
    max_rich_text_content_length: int = 1900
    max_file_part_bytes: int = 20 * 1024 * 1024
    request_timeout_seconds: float = 120.0
    retry_attempts: int = 4
    user_agent: str = "md-to-notion/0.1.0"


class PublishResult(BaseModel):
    """A summary of a publish operation."""

    folder: Path
    markdown_path: Path
    page_id: str | None = None
    page_title: str | None = None
    toggle_name: str
    toggle_block_id: str | None = None
    uploaded_media_count: int = 0
    block_count: int = 0
    dry_run: bool = False
    dry_run_out: Path | None = None
    warnings: list[str] = Field(default_factory=list)

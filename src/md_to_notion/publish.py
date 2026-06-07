"""End-to-end publishing workflow."""

from __future__ import annotations

import json
import os
from hashlib import sha1
from pathlib import Path
from typing import Any

from md_to_notion.config import PublishConfig, PublishResult
from md_to_notion.env import load_notion_token
from md_to_notion.folder import resolve_input_folder
from md_to_notion.markdown.parser import first_heading_text, parse_markdown_file
from md_to_notion.markdown.rich_text import plain_rich_text
from md_to_notion.notion.client import NotionClient
from md_to_notion.notion.media import MediaCatalog, NotionMediaUploader
from md_to_notion.notion.pages import ResolvedPage, block_plain_text, extract_page_id, resolve_page
from md_to_notion.notion.renderer import MarkdownToNotionRenderer


def publish_folder(folder: Path, page: str, config: PublishConfig | None = None) -> PublishResult:
    """Publish a Markdown + media folder into a Notion page as a named toggle."""

    cfg = config or PublishConfig()
    input_folder = resolve_input_folder(folder, cfg.md_name)
    tokens = parse_markdown_file(input_folder.markdown_path)
    toggle_name = _derive_toggle_name(cfg, input_folder.markdown_path, tokens)

    media_catalog = MediaCatalog(
        root=input_folder.root,
        markdown_path=input_folder.markdown_path,
        media_dir=input_folder.media_dir,
        strict=cfg.strict_media,
    )
    local_media = media_catalog.collect_local_media(tokens)

    page_id_from_input = extract_page_id(page)
    if cfg.dry_run:
        upload_ids = _dry_run_upload_ids(local_media)
        renderer = MarkdownToNotionRenderer(
            media_catalog=media_catalog,
            upload_ids=upload_ids,
            max_rich_text_content_length=cfg.max_rich_text_content_length,
        )
        blocks = renderer.render(tokens)
        dry_run_out = cfg.dry_run_out or (input_folder.root / "notion_payload.json")
        _write_dry_run_payload(
            dry_run_out,
            page=page,
            page_id=page_id_from_input,
            toggle_name=toggle_name,
            toggle_block=_toggle_block(toggle_name, cfg.max_rich_text_content_length),
            content_blocks=blocks,
            local_media=local_media,
            upload_ids=upload_ids,
            warnings=renderer.warnings,
        )
        return PublishResult(
            folder=input_folder.root,
            markdown_path=input_folder.markdown_path,
            page_id=page_id_from_input,
            toggle_name=toggle_name,
            uploaded_media_count=len(local_media),
            block_count=len(blocks),
            dry_run=True,
            dry_run_out=dry_run_out,
            warnings=renderer.warnings,
        )

    token = load_notion_token(cfg.env_file, cfg.token_env_names)
    notion_version = os.getenv("NOTION_API_VERSION", cfg.notion_version)

    with NotionClient(
        token=token,
        notion_version=notion_version,
        timeout_seconds=cfg.request_timeout_seconds,
        retry_attempts=cfg.retry_attempts,
        user_agent=cfg.user_agent,
    ) as client:
        resolved_page = resolve_page(client, page)
        if cfg.dedupe_toggle:
            _archive_same_name_toggles(client, resolved_page.id, toggle_name)

        uploader = NotionMediaUploader(client=client, max_part_bytes=cfg.max_file_part_bytes)
        upload_ids = uploader.upload_many(local_media)

        renderer = MarkdownToNotionRenderer(
            media_catalog=media_catalog,
            upload_ids=upload_ids,
            max_rich_text_content_length=cfg.max_rich_text_content_length,
        )
        blocks = renderer.render(tokens)

        toggle_response = client.append_children(
            resolved_page.id,
            [_toggle_block(toggle_name, cfg.max_rich_text_content_length)],
        )
        toggle_block_id = _extract_first_created_block_id(toggle_response)
        if blocks:
            client.append_children_chunked(toggle_block_id, blocks, chunk_size=cfg.chunk_size)

    return PublishResult(
        folder=input_folder.root,
        markdown_path=input_folder.markdown_path,
        page_id=resolved_page.id,
        page_title=resolved_page.title,
        toggle_name=toggle_name,
        toggle_block_id=toggle_block_id,
        uploaded_media_count=len(local_media),
        block_count=len(blocks),
        dry_run=False,
        warnings=renderer.warnings,
    )


def _derive_toggle_name(
    cfg: PublishConfig,
    markdown_path: Path,
    tokens: list[dict[str, Any]],
) -> str:
    if cfg.toggle_name:
        return cfg.toggle_name.strip()
    heading = first_heading_text(tokens)
    if heading:
        return heading[:200].strip()
    return markdown_path.stem.replace("_", " ").replace("-", " ").strip() or markdown_path.stem


def _toggle_block(toggle_name: str, max_rich_text_content_length: int) -> dict[str, Any]:
    return {
        "object": "block",
        "type": "toggle",
        "toggle": {
            "rich_text": plain_rich_text(
                toggle_name, max_content_length=max_rich_text_content_length
            ),
            "color": "default",
        },
    }


def _archive_same_name_toggles(client: NotionClient, page_id: str, toggle_name: str) -> None:
    children = client.retrieve_block_children(page_id)
    for block in children:
        if block.get("type") == "toggle" and block_plain_text(block).strip() == toggle_name:
            block_id = block.get("id")
            if block_id:
                client.archive_block(str(block_id))


def _extract_first_created_block_id(response: dict[str, Any]) -> str:
    results = response.get("results")
    if isinstance(results, list) and results:
        block_id = results[0].get("id")
        if block_id:
            return str(block_id)
    block_id = response.get("id")
    if block_id:
        return str(block_id)
    raise RuntimeError("Notion append response did not contain a created block ID.")


def _dry_run_upload_ids(paths: list[Path]) -> dict[str, str]:
    upload_ids: dict[str, str] = {}
    for path in paths:
        digest = sha1(str(path).encode("utf-8")).hexdigest()[:12]
        upload_ids[str(path)] = f"dry-run-file-upload-{digest}"
    return upload_ids


def _write_dry_run_payload(
    path: Path,
    *,
    page: str,
    page_id: str | None,
    toggle_name: str,
    toggle_block: dict[str, Any],
    content_blocks: list[dict[str, Any]],
    local_media: list[Path],
    upload_ids: dict[str, str],
    warnings: list[str],
) -> None:
    path = path.expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "page": page,
        "page_id": page_id,
        "toggle_name": toggle_name,
        "toggle_block": toggle_block,
        "content_blocks": content_blocks,
        "local_media": [str(item) for item in local_media],
        "upload_ids": upload_ids,
        "warnings": warnings,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

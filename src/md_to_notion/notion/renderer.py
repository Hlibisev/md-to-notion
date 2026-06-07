"""Render Mistune Markdown AST tokens into Notion block objects."""

from __future__ import annotations

from typing import Any

from md_to_notion.markdown.rich_text import (
    plain_rich_text,
    plain_text_from_inline_tokens,
    rich_text_from_inline_tokens,
)
from md_to_notion.notion.media import MediaCatalog, file_object_for_source, media_block_type

SUPPORTED_CODE_LANGUAGES = {
    "abap",
    "arduino",
    "bash",
    "basic",
    "c",
    "clojure",
    "coffeescript",
    "c++",
    "c#",
    "css",
    "dart",
    "diff",
    "docker",
    "elixir",
    "elm",
    "erlang",
    "flow",
    "fortran",
    "f#",
    "gherkin",
    "glsl",
    "go",
    "graphql",
    "groovy",
    "haskell",
    "html",
    "java",
    "javascript",
    "json",
    "julia",
    "kotlin",
    "latex",
    "less",
    "lisp",
    "livescript",
    "lua",
    "makefile",
    "markdown",
    "markup",
    "matlab",
    "mermaid",
    "nix",
    "objective-c",
    "ocaml",
    "pascal",
    "perl",
    "php",
    "plain text",
    "powershell",
    "prolog",
    "protobuf",
    "python",
    "r",
    "reason",
    "ruby",
    "rust",
    "sass",
    "scala",
    "scheme",
    "scss",
    "shell",
    "sql",
    "swift",
    "typescript",
    "vb.net",
    "verilog",
    "vhdl",
    "visual basic",
    "webassembly",
    "xml",
    "yaml",
}

LANGUAGE_ALIASES = {
    "py": "python",
    "js": "javascript",
    "ts": "typescript",
    "sh": "shell",
    "zsh": "shell",
    "yml": "yaml",
    "md": "markdown",
    "text": "plain text",
    "txt": "plain text",
}


class MarkdownToNotionRenderer:
    """Convert Markdown AST tokens into Notion blocks."""

    def __init__(
        self,
        *,
        media_catalog: MediaCatalog,
        upload_ids: dict[str, str],
        max_rich_text_content_length: int = 1900,
    ) -> None:
        self.media_catalog = media_catalog
        self.upload_ids = upload_ids
        self.max_rich_text_content_length = max_rich_text_content_length
        self.warnings: list[str] = []

    def render(self, tokens: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Render top-level tokens."""

        blocks: list[dict[str, Any]] = []
        for token in tokens:
            blocks.extend(self.render_block(token))
        return blocks

    def render_block(self, token: dict[str, Any]) -> list[dict[str, Any]]:
        """Render one block token to zero or more Notion blocks."""

        token_type = token.get("type")
        if token_type == "blank_line":
            return []
        if token_type == "heading":
            return [self._heading(token)]
        if token_type == "paragraph":
            return self._paragraph(token)
        if token_type == "block_text":
            return [self._paragraph_from_children(token.get("children", []))]
        if token_type == "list":
            return self._list(token)
        if token_type == "block_code":
            return [self._code(token)]
        if token_type == "block_quote":
            return [self._quote(token)]
        if token_type == "thematic_break":
            return [{"object": "block", "type": "divider", "divider": {}}]
        if token_type == "table":
            return [self._table(token)]
        if token_type == "block_html":
            return [self._code({"raw": token.get("raw", ""), "attrs": {"info": "html"}})]

        text = self._fallback_text(token)
        if text:
            self.warnings.append(f"Rendered unsupported Markdown token as paragraph: {token_type}")
            return [self._paragraph_text(text)]
        return []

    def _heading(self, token: dict[str, Any]) -> dict[str, Any]:
        level = int(token.get("attrs", {}).get("level", 1))
        block_type = {1: "heading_1", 2: "heading_2", 3: "heading_3"}.get(level, "heading_4")
        return {
            "object": "block",
            "type": block_type,
            block_type: {
                "rich_text": self._rich(token.get("children", [])),
                "color": "default",
                "is_toggleable": False,
            },
        }

    def _paragraph(self, token: dict[str, Any]) -> list[dict[str, Any]]:
        children = token.get("children", []) or []
        if not children:
            return []

        # A paragraph that contains only media should become media blocks, not a text paragraph.
        if all(self._is_media_inline(child) for child in children):
            blocks: list[dict[str, Any]] = []
            for child in children:
                media_block = self._media_from_inline(child)
                if media_block:
                    blocks.append(media_block)
            return blocks

        blocks = []
        pending_inline: list[dict[str, Any]] = []
        deferred_media: list[dict[str, Any]] = []
        for child in children:
            if child.get("type") == "image":
                if pending_inline:
                    blocks.append(self._paragraph_from_children(pending_inline))
                    pending_inline = []
                media_block = self._media_from_inline(child)
                if media_block:
                    blocks.append(media_block)
                continue
            if self._is_local_media_link(child):
                # Keep the visible link text in the paragraph, and also attach the file afterward.
                pending_inline.append(child)
                media_block = self._media_from_inline(child)
                if media_block:
                    deferred_media.append(media_block)
                continue
            pending_inline.append(child)

        if pending_inline:
            blocks.append(self._paragraph_from_children(pending_inline))
        blocks.extend(deferred_media)
        return blocks

    def _paragraph_from_children(self, children: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "object": "block",
            "type": "paragraph",
            "paragraph": {"rich_text": self._rich(children), "color": "default"},
        }

    def _paragraph_text(self, text: str) -> dict[str, Any]:
        return {
            "object": "block",
            "type": "paragraph",
            "paragraph": {
                "rich_text": plain_rich_text(
                    text, max_content_length=self.max_rich_text_content_length
                ),
                "color": "default",
            },
        }

    def _list(self, token: dict[str, Any]) -> list[dict[str, Any]]:
        ordered = bool(token.get("attrs", {}).get("ordered", False))
        blocks: list[dict[str, Any]] = []
        for item in token.get("children", []) or []:
            if item.get("type") == "task_list_item":
                blocks.append(self._list_item(item, block_type="to_do", checked=bool(item.get("attrs", {}).get("checked"))))
            else:
                block_type = "numbered_list_item" if ordered else "bulleted_list_item"
                blocks.append(self._list_item(item, block_type=block_type))
        return blocks

    def _list_item(
        self,
        token: dict[str, Any],
        *,
        block_type: str,
        checked: bool | None = None,
    ) -> dict[str, Any]:
        children = token.get("children", []) or []
        rich_tokens: list[dict[str, Any]] = []
        nested_tokens: list[dict[str, Any]] = []

        for child in children:
            if child.get("type") == "block_text":
                rich_tokens.extend(child.get("children", []) or [])
            elif child.get("type") == "paragraph" and not rich_tokens:
                rich_tokens.extend(child.get("children", []) or [])
            else:
                nested_tokens.append(child)

        body: dict[str, Any] = {
            "rich_text": self._rich(rich_tokens),
            "color": "default",
        }
        if block_type == "to_do":
            body["checked"] = bool(checked)
        nested_blocks: list[dict[str, Any]] = []
        for nested in nested_tokens:
            nested_blocks.extend(self.render_block(nested))
        if nested_blocks:
            body["children"] = nested_blocks

        return {"object": "block", "type": block_type, block_type: body}

    def _code(self, token: dict[str, Any]) -> dict[str, Any]:
        info = str(token.get("attrs", {}).get("info", "") or "").strip().split(" ", 1)[0]
        language = LANGUAGE_ALIASES.get(info.lower(), info.lower() if info else "plain text")
        if language not in SUPPORTED_CODE_LANGUAGES:
            language = "plain text"
        text = str(token.get("raw", ""))
        return {
            "object": "block",
            "type": "code",
            "code": {
                "rich_text": plain_rich_text(
                    text, max_content_length=self.max_rich_text_content_length
                ),
                "caption": [],
                "language": language,
            },
        }

    def _quote(self, token: dict[str, Any]) -> dict[str, Any]:
        children_tokens = token.get("children", []) or []
        if not children_tokens:
            return {
                "object": "block",
                "type": "quote",
                "quote": {"rich_text": [], "color": "default"},
            }

        first = children_tokens[0]
        if first.get("type") in {"paragraph", "block_text"}:
            rich_tokens = first.get("children", []) or []
            remaining = children_tokens[1:]
        else:
            rich_tokens = [{"type": "text", "raw": self._fallback_text(first)}]
            remaining = children_tokens[1:]

        body: dict[str, Any] = {"rich_text": self._rich(rich_tokens), "color": "default"}
        nested_blocks: list[dict[str, Any]] = []
        for nested in remaining:
            nested_blocks.extend(self.render_block(nested))
        if nested_blocks:
            body["children"] = nested_blocks
        return {"object": "block", "type": "quote", "quote": body}

    def _table(self, token: dict[str, Any]) -> dict[str, Any]:
        rows: list[list[list[dict[str, Any]]]] = []
        has_column_header = False
        for section in token.get("children", []) or []:
            section_type = section.get("type")
            if section_type == "table_head":
                has_column_header = True
                rows.append(self._table_row_cells(section.get("children", []) or []))
            elif section_type == "table_body":
                for row in section.get("children", []) or []:
                    rows.append(self._table_row_cells(row.get("children", []) or []))

        width = max((len(row) for row in rows), default=1)
        normalized_rows = [self._normalize_row(row, width) for row in rows]
        if not normalized_rows:
            normalized_rows = [[[]]]

        return {
            "object": "block",
            "type": "table",
            "table": {
                "table_width": width,
                "has_column_header": has_column_header,
                "has_row_header": False,
                "children": [
                    {"object": "block", "type": "table_row", "table_row": {"cells": row}}
                    for row in normalized_rows
                ],
            },
        }

    def _table_row_cells(self, cell_tokens: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
        cells: list[list[dict[str, Any]]] = []
        for cell in cell_tokens:
            cells.append(self._rich(cell.get("children", []) or []))
        return cells

    def _normalize_row(self, row: list[list[dict[str, Any]]], width: int) -> list[list[dict[str, Any]]]:
        if len(row) < width:
            return [*row, *([[]] for _ in range(width - len(row)))]
        return row[:width]

    def _media_from_inline(self, token: dict[str, Any]) -> dict[str, Any] | None:
        token_type = token.get("type")
        if token_type == "image":
            url = str(token.get("attrs", {}).get("url", ""))
            caption_text = plain_text_from_inline_tokens(token.get("children", []))
        elif token_type == "link":
            url = str(token.get("attrs", {}).get("url", ""))
            caption_text = plain_text_from_inline_tokens(token.get("children", []))
        else:
            return None

        source = self.media_catalog.resolve(url)
        if source.missing:
            self.warnings.append(f"Media reference was missing and skipped: {url}")
            return None
        block_type = media_block_type(source.path.name if source.path else source.external_url or url)
        file_object = file_object_for_source(source, self.upload_ids)
        body = {
            **file_object,
            "caption": plain_rich_text(
                caption_text, max_content_length=self.max_rich_text_content_length
            )
            if caption_text
            else [],
        }
        return {"object": "block", "type": block_type, block_type: body}

    def _is_media_inline(self, token: dict[str, Any]) -> bool:
        if token.get("type") == "image":
            return True
        return self._is_local_media_link(token)

    def _is_local_media_link(self, token: dict[str, Any]) -> bool:
        if token.get("type") != "link":
            return False
        url = str(token.get("attrs", {}).get("url", ""))
        if not url:
            return False
        try:
            source = self.media_catalog.resolve(url)
        except Exception:
            return False
        return bool(source.path)

    def _rich(self, tokens: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return rich_text_from_inline_tokens(
            tokens, max_content_length=self.max_rich_text_content_length
        )

    def _fallback_text(self, token: dict[str, Any]) -> str:
        if "raw" in token:
            return str(token.get("raw", ""))
        children = token.get("children")
        if isinstance(children, list):
            parts = []
            for child in children:
                if child.get("type") in {"paragraph", "block_text"}:
                    parts.append(plain_text_from_inline_tokens(child.get("children", []) or []))
                else:
                    parts.append(self._fallback_text(child))
            return "\n".join(part for part in parts if part)
        return ""

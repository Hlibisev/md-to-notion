"""Markdown AST parsing with Mistune."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import mistune


MarkdownToken = dict[str, Any]


def parse_markdown(text: str) -> list[MarkdownToken]:
    """Parse Markdown into a Mistune AST."""

    parser = mistune.create_markdown(
        renderer="ast",
        plugins=["table", "strikethrough", "task_lists", "url"],
    )
    result = parser(text)
    if not isinstance(result, list):
        return []
    return result


def parse_markdown_file(path: Path) -> list[MarkdownToken]:
    """Read and parse a Markdown file as UTF-8."""

    return parse_markdown(path.read_text(encoding="utf-8"))


def first_heading_text(tokens: list[MarkdownToken]) -> str | None:
    """Return the first heading's plain text, if any."""

    from md_to_notion.markdown.rich_text import plain_text_from_inline_tokens

    for token in tokens:
        if token.get("type") == "heading":
            text = plain_text_from_inline_tokens(token.get("children", []))
            text = text.strip()
            if text:
                return text
    return None

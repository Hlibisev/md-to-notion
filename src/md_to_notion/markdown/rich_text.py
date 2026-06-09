"""Convert Markdown inline tokens to Notion rich text objects."""

from __future__ import annotations

from typing import Any

DEFAULT_ANNOTATIONS: dict[str, bool | str] = {
    "bold": False,
    "italic": False,
    "strikethrough": False,
    "underline": False,
    "code": False,
    "color": "default",
}

# Notion rejects rich_text arrays longer than this per block field.
MAX_RICH_TEXT_ITEMS = 100


def plain_text_from_inline_tokens(tokens: list[dict[str, Any]]) -> str:
    """Extract readable text from Mistune inline tokens."""

    parts: list[str] = []
    for token in tokens or []:
        token_type = token.get("type")
        if token_type == "text":
            parts.append(str(token.get("raw", "")))
        elif token_type == "softbreak":
            parts.append("\n")
        elif token_type == "linebreak":
            parts.append("\n")
        elif token_type == "codespan":
            parts.append(str(token.get("raw", "")))
        elif token_type == "image":
            alt = plain_text_from_inline_tokens(token.get("children", []))
            url = token.get("attrs", {}).get("url", "")
            parts.append(alt or str(url))
        elif "children" in token:
            parts.append(plain_text_from_inline_tokens(token.get("children", [])))
        elif "raw" in token:
            parts.append(str(token.get("raw", "")))
    return "".join(parts)


def rich_text_from_inline_tokens(
    tokens: list[dict[str, Any]],
    *,
    max_content_length: int = 1900,
) -> list[dict[str, Any]]:
    """Convert Mistune inline tokens to Notion rich text objects."""

    rich: list[dict[str, Any]] = []
    for token in tokens or []:
        rich.extend(_render_inline(token, annotations={}, max_content_length=max_content_length))
    merged = _merge_compatible_rich_text(rich, max_content_length=max_content_length)
    return _enforce_rich_text_item_limit(merged, max_content_length=max_content_length)


def plain_rich_text(text: str, *, max_content_length: int = 1900) -> list[dict[str, Any]]:
    """Create plain Notion rich text from a string."""

    return _enforce_rich_text_item_limit(
        _text_objects(text, {}, None, max_content_length=max_content_length),
        max_content_length=max_content_length,
    )


def _render_inline(
    token: dict[str, Any],
    *,
    annotations: dict[str, bool],
    link: str | None = None,
    max_content_length: int,
) -> list[dict[str, Any]]:
    token_type = token.get("type")

    if token_type == "text":
        return _text_objects(str(token.get("raw", "")), annotations, link, max_content_length=max_content_length)
    if token_type in {"softbreak", "linebreak"}:
        return _text_objects("\n", annotations, link, max_content_length=max_content_length)
    if token_type == "codespan":
        merged = {**annotations, "code": True}
        return _text_objects(str(token.get("raw", "")), merged, link, max_content_length=max_content_length)
    if token_type == "strong":
        merged = {**annotations, "bold": True}
        return _render_children(token, annotations=merged, link=link, max_content_length=max_content_length)
    if token_type == "emphasis":
        merged = {**annotations, "italic": True}
        return _render_children(token, annotations=merged, link=link, max_content_length=max_content_length)
    if token_type == "strikethrough":
        merged = {**annotations, "strikethrough": True}
        return _render_children(token, annotations=merged, link=link, max_content_length=max_content_length)
    if token_type == "link":
        url = str(token.get("attrs", {}).get("url", "")) or None
        return _render_children(token, annotations=annotations, link=url, max_content_length=max_content_length)
    if token_type == "image":
        alt = plain_text_from_inline_tokens(token.get("children", []))
        url = str(token.get("attrs", {}).get("url", ""))
        label = alt or url or "[image]"
        return _text_objects(label, annotations, link, max_content_length=max_content_length)

    if "children" in token:
        return _render_children(token, annotations=annotations, link=link, max_content_length=max_content_length)

    raw = str(token.get("raw", ""))
    return _text_objects(raw, annotations, link, max_content_length=max_content_length) if raw else []


def _render_children(
    token: dict[str, Any],
    *,
    annotations: dict[str, bool],
    link: str | None,
    max_content_length: int,
) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for child in token.get("children", []) or []:
        output.extend(
            _render_inline(
                child,
                annotations=annotations,
                link=link,
                max_content_length=max_content_length,
            )
        )
    return output


def _text_objects(
    text: str,
    annotations: dict[str, bool],
    link: str | None,
    *,
    max_content_length: int,
) -> list[dict[str, Any]]:
    if not text:
        return []

    result: list[dict[str, Any]] = []
    for chunk in _split_text(text, max_content_length):
        result.append(
            {
                "type": "text",
                "text": {
                    "content": chunk,
                    "link": {"url": link} if link else None,
                },
                "annotations": {**DEFAULT_ANNOTATIONS, **annotations},
                "plain_text": chunk,
                "href": link,
            }
        )
    return result


def _split_text(text: str, max_content_length: int) -> list[str]:
    if len(text) <= max_content_length:
        return [text]
    return [text[i : i + max_content_length] for i in range(0, len(text), max_content_length)]


def _enforce_rich_text_item_limit(
    items: list[dict[str, Any]],
    *,
    max_content_length: int,
) -> list[dict[str, Any]]:
    if len(items) <= MAX_RICH_TEXT_ITEMS:
        return items

    plain = "".join(str(item.get("plain_text", "")) for item in items)
    return _text_objects(plain, {}, None, max_content_length=max_content_length)


def _merge_compatible_rich_text(
    items: list[dict[str, Any]],
    *,
    max_content_length: int,
) -> list[dict[str, Any]]:
    if not items:
        return []

    merged: list[dict[str, Any]] = []
    for item in items:
        if not merged:
            merged.append(item)
            continue
        prev = merged[-1]
        prev_key = (prev.get("annotations"), prev.get("text", {}).get("link"))
        item_key = (item.get("annotations"), item.get("text", {}).get("link"))
        prev_content = str(prev.get("text", {}).get("content", ""))
        item_content = str(item.get("text", {}).get("content", ""))
        if prev_key == item_key and len(prev_content) + len(item_content) <= max_content_length:
            prev["text"]["content"] = prev_content + item_content
            prev["plain_text"] = str(prev.get("plain_text", "")) + str(item.get("plain_text", ""))
        else:
            merged.append(item)
    return merged

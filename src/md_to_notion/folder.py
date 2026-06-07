"""Input folder discovery helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from md_to_notion.errors import FolderError


@dataclass(frozen=True)
class InputFolder:
    """Resolved input folder contents."""

    root: Path
    markdown_path: Path
    media_dir: Path


def resolve_input_folder(folder: Path, md_name: str | None = None) -> InputFolder:
    """Resolve the Markdown file and media directory inside an input folder."""

    root = folder.expanduser().resolve()
    if not root.exists():
        raise FolderError(f"Input folder does not exist: {root}")
    if not root.is_dir():
        raise FolderError(f"Input path is not a folder: {root}")

    if md_name:
        markdown_path = (root / md_name).resolve()
        if not markdown_path.exists():
            raise FolderError(f"Markdown file does not exist: {markdown_path}")
        if markdown_path.suffix.lower() not in {".md", ".markdown"}:
            raise FolderError(f"Expected a Markdown file, got: {markdown_path}")
    else:
        candidates = sorted([*root.glob("*.md"), *root.glob("*.markdown")])
        preferred = [p for p in candidates if p.name == "blabla.md"]
        if preferred:
            markdown_path = preferred[0].resolve()
        elif len(candidates) == 1:
            markdown_path = candidates[0].resolve()
        elif not candidates:
            raise FolderError(f"No Markdown files found in input folder: {root}")
        else:
            names = ", ".join(p.name for p in candidates)
            raise FolderError(
                f"Multiple Markdown files found ({names}). Pass --md to choose one."
            )

    media_dir = (root / "media").resolve()
    return InputFolder(root=root, markdown_path=markdown_path, media_dir=media_dir)

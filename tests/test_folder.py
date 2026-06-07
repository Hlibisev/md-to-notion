from pathlib import Path

import pytest

from md_to_notion.errors import FolderError
from md_to_notion.folder import resolve_input_folder


def test_resolve_prefers_blabla(tmp_path: Path):
    (tmp_path / "blabla.md").write_text("# Main", encoding="utf-8")
    (tmp_path / "other.md").write_text("# Other", encoding="utf-8")
    resolved = resolve_input_folder(tmp_path)
    assert resolved.markdown_path.name == "blabla.md"


def test_resolve_requires_md_when_multiple_without_blabla(tmp_path: Path):
    (tmp_path / "a.md").write_text("a", encoding="utf-8")
    (tmp_path / "b.md").write_text("b", encoding="utf-8")
    with pytest.raises(FolderError):
        resolve_input_folder(tmp_path)

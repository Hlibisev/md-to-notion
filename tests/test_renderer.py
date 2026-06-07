from pathlib import Path

from md_to_notion.markdown.parser import parse_markdown
from md_to_notion.notion.media import MediaCatalog
from md_to_notion.notion.renderer import MarkdownToNotionRenderer


def test_render_table_and_image(tmp_path: Path):
    media = tmp_path / "media"
    media.mkdir()
    image = media / "img.png"
    image.write_bytes(b"fake")
    md_path = tmp_path / "blabla.md"
    md_path.write_text(
        "# Report\n\n![scan](media/img.png)\n\n| A | B |\n|---|---|\n| 1 | 2 |\n",
        encoding="utf-8",
    )
    tokens = parse_markdown(md_path.read_text(encoding="utf-8"))
    catalog = MediaCatalog(root=tmp_path, markdown_path=md_path, media_dir=media)
    renderer = MarkdownToNotionRenderer(
        media_catalog=catalog,
        upload_ids={str(image.resolve()): "file-upload-id"},
    )
    blocks = renderer.render(tokens)
    assert blocks[0]["type"] == "heading_1"
    assert blocks[1]["type"] == "image"
    assert blocks[1]["image"]["file_upload"]["id"] == "file-upload-id"
    assert blocks[2]["type"] == "table"
    assert blocks[2]["table"]["table_width"] == 2
    assert blocks[2]["table"]["has_column_header"] is True
    assert blocks[2]["table"]["children"][1]["table_row"]["cells"][0][0]["plain_text"] == "1"


def test_render_task_list(tmp_path: Path):
    md_path = tmp_path / "blabla.md"
    md_path.write_text("- [x] done\n- [ ] later\n", encoding="utf-8")
    tokens = parse_markdown(md_path.read_text(encoding="utf-8"))
    catalog = MediaCatalog(root=tmp_path, markdown_path=md_path, media_dir=tmp_path / "media")
    renderer = MarkdownToNotionRenderer(media_catalog=catalog, upload_ids={})
    blocks = renderer.render(tokens)
    assert [block["type"] for block in blocks] == ["to_do", "to_do"]
    assert blocks[0]["to_do"]["checked"] is True
    assert blocks[1]["to_do"]["checked"] is False

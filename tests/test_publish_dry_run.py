import json
from pathlib import Path

from md_to_notion import PublishConfig, publish_folder


def test_publish_dry_run_writes_payload(tmp_path: Path):
    media = tmp_path / "media"
    media.mkdir()
    (media / "scan.jpg").write_bytes(b"fake")
    (tmp_path / "blabla.md").write_text("# Lab\n\n![scan](media/scan.jpg)\n", encoding="utf-8")
    out = tmp_path / "payload.json"

    result = publish_folder(
        tmp_path,
        "https://www.notion.so/Page-1429989fe8ac4effbc8f57f56486db54",
        PublishConfig(dry_run=True, dry_run_out=out),
    )

    payload = json.loads(out.read_text(encoding="utf-8"))
    assert result.dry_run is True
    assert result.toggle_name == "Lab"
    assert payload["toggle_block"]["type"] == "toggle"
    assert payload["content_blocks"][1]["type"] == "image"

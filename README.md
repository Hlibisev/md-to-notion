# md-to-notion

Publish a local folder produced by `docmd_graph` into a Notion page.

Input folder contract:

```text
input-folder/
  blabla.md
  media/
    image-001.png
    figure-2.jpg
```

Output in Notion:

```text
Target Notion page
  Toggle: <name derived from the Markdown file or first H1>
    Markdown content converted to native Notion blocks
    Local images/files uploaded and attached
    Markdown pipe tables converted to native Notion table blocks
```

## Install

```bash
uv sync --extra dev
```

Create a `.env` file:

```bash
cp .env.example .env
```

The tool looks for token variables in this order:

1. `NOTION_TOKEN`
2. `Notion_token`
3. `NOTION_API_KEY`
4. `NOTION_KEY`

## Usage

Publish by Notion page URL:

```bash
uv run md-to-notion publish ./output \
  --page "https://www.notion.so/workspace/Page-Title-1429989fe8ac4effbc8f57f56486db54" \
  --md blabla.md
```

Publish by page title. The page must be shared with the Notion integration:

```bash
uv run md-to-notion publish ./output \
  --page "Lab Results Inbox" \
  --md blabla.md
```

Dry-run without touching Notion:

```bash
uv run md-to-notion publish ./output \
  --page "Lab Results Inbox" \
  --dry-run \
  --dry-run-out ./notion_payload.json
```

Override the toggle name:

```bash
uv run md-to-notion publish ./output \
  --page "Lab Results Inbox" \
  --toggle-name "Blood test, 2026-06-07"
```

## Python API

```python
from pathlib import Path
from md_to_notion import PublishConfig, publish_folder

result = publish_folder(
    folder=Path("output"),
    page="Lab Results Inbox",
    config=PublishConfig(md_name="blabla.md"),
)

print(result.page_id)
print(result.toggle_block_id)
```

## What is preserved

The renderer supports:

- headings 1-4
- paragraphs and rich text annotations: bold, italic, strikethrough, inline code, links
- bulleted, numbered, and task lists
- block quotes
- code fences
- horizontal rules
- Markdown pipe tables as Notion native tables
- local images and local downloadable files from `media/`
- external images/links where the Markdown uses public HTTPS URLs

Unsupported Markdown features degrade into readable text. This is deliberate: it is safer to keep the content visible than to silently drop it.

## Important Notion constraints handled by the package

- Appends are chunked because Notion accepts at most 100 block children per append request.
- Nested content is kept to a conservative depth because the append endpoint allows only limited nesting in one request.
- Local media is uploaded through the File Upload API and referenced with `type: file_upload`.
- Tables are created with fixed `table_width`; every row is padded/truncated to that width before sending to Notion.

## Permissions checklist

For title-based lookup and publishing, the integration needs:

- read content capability, to search pages by title
- insert content capability, to append the toggle and its children
- access to the target Notion page via **Add connections** in the Notion UI

## Limitations

This package is a publisher, not a two-way sync engine. Re-running it appends a new toggle by default. Use `--dedupe-toggle` to archive an existing same-name toggle before creating a fresh one.

The tool does not interpret medical or legal content. It only moves Markdown and media into Notion.
# md-to-notion

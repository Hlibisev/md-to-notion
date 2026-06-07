"""Environment loading helpers."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

from md_to_notion.errors import MdToNotionError


def load_notion_token(env_file: Path | None, env_names: tuple[str, ...]) -> str:
    """Load a Notion token from a .env file or environment variables."""

    if env_file is not None:
        load_dotenv(env_file.expanduser().resolve(), override=False)
    else:
        load_dotenv(override=False)

    for name in env_names:
        value = os.getenv(name)
        if value:
            return value.strip()

    accepted = ", ".join(env_names)
    raise MdToNotionError(f"No Notion token found. Set one of: {accepted}")

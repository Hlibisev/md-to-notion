"""Command-line interface for md-to-notion."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from md_to_notion.config import PublishConfig
from md_to_notion.errors import MdToNotionError
from md_to_notion.folder import resolve_input_folder
from md_to_notion.publish import publish_folder

app = typer.Typer(help="Publish Markdown + media folders into Notion pages.", no_args_is_help=True)
console = Console()


@app.command()
def inspect(
    folder: Path = typer.Argument(..., help="Input folder produced by docmd_graph."),
    md: str | None = typer.Option(None, "--md", help="Markdown file name inside the input folder."),
) -> None:
    """Inspect the input folder contract without calling Notion."""

    try:
        resolved = resolve_input_folder(folder, md)
    except MdToNotionError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    table = Table(title="Input folder")
    table.add_column("Field")
    table.add_column("Value")
    table.add_row("Root", str(resolved.root))
    table.add_row("Markdown", str(resolved.markdown_path))
    table.add_row("Media", str(resolved.media_dir))
    table.add_row("Media exists", "yes" if resolved.media_dir.exists() else "no")
    console.print(table)


@app.command()
def publish(
    folder: Path = typer.Argument(..., help="Input folder produced by docmd_graph."),
    page: str = typer.Option(..., "--page", "-p", help="Target Notion page title, URL, or raw page ID."),
    md: str | None = typer.Option(None, "--md", help="Markdown file name inside the input folder."),
    toggle_name: str | None = typer.Option(None, "--toggle-name", help="Override the Notion toggle name."),
    env_file: Path | None = typer.Option(None, "--env-file", help="Path to a .env file."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Write the generated Notion payload to JSON without calling Notion."),
    dry_run_out: Path | None = typer.Option(None, "--dry-run-out", help="Dry-run JSON output path."),
    dedupe_toggle: bool = typer.Option(False, "--dedupe-toggle", help="Archive existing same-name top-level toggles before publishing."),
    strict_media: bool = typer.Option(True, "--strict-media/--no-strict-media", help="Fail if a referenced local media file is missing."),
) -> None:
    """Publish a folder into a Notion page as a toggle block."""

    config = PublishConfig(
        md_name=md,
        toggle_name=toggle_name,
        env_file=env_file,
        dry_run=dry_run,
        dry_run_out=dry_run_out,
        dedupe_toggle=dedupe_toggle,
        strict_media=strict_media,
    )
    try:
        result = publish_folder(folder, page, config)
    except MdToNotionError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    console.print("[green]Done.[/green]")
    table = Table(title="Publish result")
    table.add_column("Field")
    table.add_column("Value")
    table.add_row("Markdown", str(result.markdown_path))
    table.add_row("Page ID", result.page_id or "not resolved")
    table.add_row("Page title", result.page_title or "")
    table.add_row("Toggle", result.toggle_name)
    table.add_row("Toggle block ID", result.toggle_block_id or "")
    table.add_row("Blocks", str(result.block_count))
    table.add_row("Uploaded media", str(result.uploaded_media_count))
    table.add_row("Dry run", "yes" if result.dry_run else "no")
    if result.dry_run_out:
        table.add_row("Dry-run JSON", str(result.dry_run_out))
    console.print(table)
    for warning in result.warnings:
        console.print(f"[yellow]Warning:[/yellow] {warning}")


if __name__ == "__main__":
    app()

from __future__ import annotations

from pathlib import Path

import typer

from recognition.export import excel_file, to_xlsx
from recognition.history import remember
from recognition.service import iter_search, papers_from_result

app = typer.Typer(add_completion=False, no_args_is_help=True)


@app.command()
def search(
    brief: str = typer.Argument(..., help="A few lines describing the research."),
    output: Path | None = typer.Option(None, "--output", "-o", help="Workbook path. Defaults to excel-files/."),
    year_from: int | None = typer.Option(None, "--year-from", help="Keep papers from this year onward."),
    max_steps: int = typer.Option(5, "--max-steps", min=2, max=8),
) -> None:
    """Search OpenAlex and arXiv, then write an Excel file of the papers."""
    found = None
    for event in iter_search(brief, year_from=year_from, max_steps=max_steps):
        kind = event.get("type")
        if kind == "status":
            typer.echo(str(event.get("message")))
        elif kind == "step":
            typer.echo(
                f"[{event.get('step')}] {event.get('action')}: {event.get('detail')} "
                f"(+{event.get('added')})"
            )
        elif kind == "error":
            typer.echo(str(event.get("message")), err=True)
            raise typer.Exit(code=1)
        elif kind == "result":
            found = papers_from_result(event)
    if not found:
        typer.echo("No papers to write.", err=True)
        raise typer.Exit(code=1)
    target = output or excel_file(brief)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(to_xlsx(found))
    if output is None:
        remember(target, brief, year_from, max_steps)
    typer.echo(f"Wrote {len(found)} papers to {target}")


def main() -> None:
    app()

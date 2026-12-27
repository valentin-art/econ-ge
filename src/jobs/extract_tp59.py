"""CLI entry point: extract Table 1 of Census Technical Paper 59.

pdftotext -bbox -f 15 -l 45 tp59.pdf tp59_table1.bbox.html
uv run python -m src.jobs.extract_tp59
"""

import click

from src.config.settings import settings
from src.pipelines.tp59_pipeline import extract_tp59
from src.utils.logging import configure_logging


@click.command()
def main() -> None:
    """Write tp59_table1.csv into data/reference/occupations/."""
    configure_logging()
    try:
        result = extract_tp59(
            bbox_path=settings.paths.raw / "occupations/census/tp59_table1.bbox.html",
            out_dir=settings.paths.reference / "occupations",
        )
    except (FileNotFoundError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Wrote {result.path}")
    click.echo(f"Categories passed: {result.passed}, failed: {len(result.failed)}")
    for failure in result.failed:
        click.echo(
            f"  {failure.occ1970:03d}  page {failure.pdf_page}  {failure.reason}"
        )


if __name__ == "__main__":
    main()

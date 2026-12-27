"""CLI entry point: occupation diagnostics of CPS silver.

uv run python -m src.jobs.report_occupations --config cps
"""

import click

from src.config.settings import settings
from src.pipelines.occupation_crosswalk_pipeline import CODE_TABLE
from src.pipelines.occupation_report_pipeline import build_occupation_report
from src.utils.logging import configure_logging


@click.command()
@click.option(
    "--config",
    "name",
    default="cps",
    show_default=True,
    help="A folder of config/cleaning/ (D-96).",
)
def main(name: str) -> None:
    """Write outputs/occupations/<config>/*.csv from silver/<config>/."""
    configure_logging()
    try:
        written = build_occupation_report(
            silver_dir=settings.paths.silver / name,
            code_table_path=settings.cleaning_config_root / "crosswalks" / CODE_TABLE,
            out_dir=settings.paths.outputs / "occupations" / name,
        )
    except (FileNotFoundError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Wrote {len(written)} files")


if __name__ == "__main__":
    main()

"""CLI entry point: build the occupation code and group tables (D-121).

uv run python -m src.jobs.build_occupation_crosswalk
"""

import click

from src.config.settings import settings
from src.pipelines.occupation_crosswalk_pipeline import build_occupation_crosswalk
from src.utils.logging import configure_logging


@click.command()
def main() -> None:
    """Write the tables into config/cleaning/crosswalks/."""
    configure_logging()
    try:
        written = build_occupation_crosswalk(
            raw_dir=settings.paths.raw / "occupations",
            bronze_dir=settings.paths.ipums_bronze_dir("cps"),
            reference_dir=settings.paths.reference / "occupations",
            config_path=settings.cleaning_config_root
            / "occupations"
            / "crosswalk.yaml",
            out_dir=settings.cleaning_config_root / "crosswalks",
        )
    except (FileNotFoundError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Wrote {len(written)} files")


if __name__ == "__main__":
    main()

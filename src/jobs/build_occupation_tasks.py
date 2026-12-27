"""CLI entry point: build the occupation task tables (D-128).

uv run python -m src.jobs.build_occupation_tasks
"""

import click

from src.config.settings import settings
from src.pipelines.occupation_entry_pipeline import build_occupation_entry
from src.pipelines.occupation_tasks_pipeline import build_occupation_tasks
from src.utils.logging import configure_logging


@click.command()
def main() -> None:
    """Write the tables into silver/occupations/ from raw files and silver/cps/."""
    configure_logging()
    config_path = settings.cleaning_config_root / "occupations" / "tasks.yaml"
    try:
        written = build_occupation_tasks(
            raw_dir=settings.paths.raw / "occupations",
            silver_dir=settings.paths.silver / "cps",
            config_path=config_path,
            out_dir=settings.paths.silver / "occupations",
        )
        written += build_occupation_entry(
            raw_dir=settings.paths.raw / "occupations",
            silver_dir=settings.paths.silver / "cps",
            reference_dir=settings.paths.reference / "occupations",
            crosswalk_path=settings.cleaning_config_root
            / "crosswalks"
            / "cps_occ1990dd.csv",
            config_path=config_path,
            out_dir=settings.paths.silver / "occupations",
        )
    except (FileNotFoundError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Wrote {len(written)} files")


if __name__ == "__main__":
    main()

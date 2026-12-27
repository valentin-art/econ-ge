"""CLI entry point: check the occupation task measures against other sources.

uv run python -m src.jobs.report_occupation_tasks
"""

import click

from src.config.settings import settings
from src.pipelines.occupation_task_report_pipeline import build_occupation_task_report
from src.utils.logging import configure_logging


@click.command()
def main() -> None:
    """Write correlations.csv into outputs/occupations/tasks/ and print it."""
    configure_logging()
    try:
        table = build_occupation_task_report(
            raw_dir=settings.paths.raw / "occupations",
            silver_dir=settings.paths.silver / "cps",
            tables_dir=settings.paths.silver / "occupations",
            reference_dir=settings.paths.reference / "occupations",
            crosswalk_path=settings.cleaning_config_root
            / "crosswalks"
            / "cps_occ1990dd.csv",
            config_path=settings.cleaning_config_root / "occupations" / "tasks.yaml",
            out_dir=settings.paths.outputs / "occupations" / "tasks",
        )
    except (FileNotFoundError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(table.write_csv())


if __name__ == "__main__":
    main()

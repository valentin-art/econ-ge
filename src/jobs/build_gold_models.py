"""CLI entry point: write the dbt models and tests of the tables in config/gold/.

uv run python -m src.jobs.build_gold_models
"""

import click

from src.config.settings import settings
from src.pipelines.gold_tables_pipeline import build_gold_models
from src.utils.logging import configure_logging


@click.command()
def main() -> None:
    """Write the generated/ folders of dbt models and tests from config/gold/."""
    configure_logging()
    try:
        written = build_gold_models(
            config_dir=settings.gold_config_root, dbt_dir=settings.dbt_root
        )
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Wrote {len(written)} files")


if __name__ == "__main__":
    main()

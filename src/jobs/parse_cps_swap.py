"""CLI entry point: parse the Census swap-value archive into bronze parquet.

No network: the archive is put into the raw folder by hand.
    uv run python -m src.jobs.parse_cps_swap
"""

import click

from src.config.settings import settings
from src.pipelines.cps_swap_pipeline import parse_cps_swap
from src.utils.logging import configure_logging


@click.command()
def main() -> None:
    """Parse the swap values of survey years 1994-2010 from raw zip to bronze."""
    configure_logging()

    bronze_dir = settings.paths.cps_bronze_dir("swap")
    paths = parse_cps_swap(settings.paths.cps_raw_dir("supplementals"), bronze_dir)

    click.echo(f"Parsed {len(paths)} swap-value years to {bronze_dir}")


if __name__ == "__main__":
    main()

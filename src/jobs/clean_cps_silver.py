"""CLI entry point: clean IPUMS CPS ASEC bronze into silver, one file per survey year.

uv run python -m src.jobs.clean_cps_silver [--year 2019 --year 2020]
"""

import click

from src.config.settings import settings
from src.pipelines.cps_silver_pipeline import run_cps_silver_pipeline
from src.utils.logging import configure_logging


@click.command()
@click.option("--year", "years", type=int, multiple=True, help="Only these years.")
@click.option(
    "--with-donors", is_flag=True, help="Also rebuild 1976-78, the pre-1976 donors."
)
def main(years: tuple[int, ...], with_donors: bool) -> None:
    """Run bronze -> silver for CPS and write silver/cps/{year}.parquet."""
    configure_logging()
    out_dir = settings.paths.silver / "cps"
    result = run_cps_silver_pipeline(
        bronze_dir=settings.paths.ipums_bronze_dir("cps"),
        config_dir=settings.cleaning_config_root / "cps",
        crosswalks_dir=settings.cleaning_config_root / "crosswalks",
        out_dir=out_dir,
        years=list(years) or None,
        with_donors=with_donors,
    )
    click.echo(f"Wrote {len(result.paths)} silver years to {out_dir}")


if __name__ == "__main__":
    main()

"""CLI entry point: clean IPUMS CPS ASEC bronze into silver, one file per survey year.

uv run python -m src.jobs.clean_cps_silver [--config cps] [--year 2019 --year 2020]
"""

import click

from src.config.settings import settings
from src.pipelines.cps_silver_pipeline import run_cps_silver_pipeline
from src.utils.logging import configure_logging


@click.command()
@click.option(
    "--config",
    "name",
    default="cps",
    show_default=True,
    help="A folder of config/cleaning/ (D-96).",
)
@click.option("--year", "years", type=int, multiple=True, help="Only these years.")
@click.option(
    "--with-donors", is_flag=True, help="Also rebuild 1976-78, the pre-1976 donors."
)
def main(name: str, years: tuple[int, ...], with_donors: bool) -> None:
    """Run bronze -> silver for CPS and write silver/<config>/{year}.parquet."""
    configure_logging()
    root = settings.cleaning_config_root
    available = sorted(
        path.parent.name
        for path in root.glob("*/pipeline.yaml")
        if path.parent.name != "bea" and not path.parent.name.startswith("psid")
    )
    if name == "bea":
        raise click.ClickException("config 'bea' is refused: silver/bea is BEA's")
    if name.startswith("psid"):
        raise click.ClickException(
            f"config {name!r} is refused: it is a PSID research, run "
            f"src.jobs.build_psid_panel --config {name}"
        )
    if name not in available:
        raise click.ClickException(f"unknown config {name!r}; available: {available}")
    out_dir = settings.paths.silver / name
    result = run_cps_silver_pipeline(
        bronze_dir=settings.paths.ipums_bronze_dir("cps"),
        config_dir=root / name,
        crosswalks_dir=root / "crosswalks",
        out_dir=out_dir,
        years=list(years) or None,
        with_donors=with_donors,
        swap_dir=settings.paths.cps_bronze_dir("swap"),
    )
    click.echo(f"Wrote {len(result.paths)} silver years to {out_dir}")


if __name__ == "__main__":
    main()

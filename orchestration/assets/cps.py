"""Dagster asset for the CPS silver pipeline: a thin wrapper over src/pipelines/cps_silver_pipeline.

Mirrors src/jobs/clean_cps_silver.py. There is no IPUMS bronze asset, so the
asset has no deps: it reads the bronze files already on disk.
"""

from dagster import AssetExecutionContext, MetadataValue, Output, asset

from src.config.settings import settings
from src.pipelines.cps_silver_pipeline import run_cps_silver_pipeline


@asset(group_name="silver_cps", compute_kind="polars")
def cps_silver(context: AssetExecutionContext) -> Output[None]:
    """Runs the bronze->silver CPS cleaning and writes one parquet per survey year."""
    out_dir = settings.paths.silver / "cps"
    result = run_cps_silver_pipeline(
        bronze_dir=settings.paths.ipums_bronze_dir("cps"),
        config_dir=settings.cleaning_config_root / "cps",
        crosswalks_dir=settings.cleaning_config_root / "crosswalks",
        out_dir=out_dir,
    )
    return Output(
        None,
        metadata={
            "n_years": len(result.paths),
            "n_rows": sum(result.rows.values()),
            "context_hash": result.context_hash,
            "pipeline_hash": result.pipeline_hash,
            "path": MetadataValue.path(str(out_dir)),
        },
    )

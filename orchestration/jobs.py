from dagster import AssetSelection, define_asset_job

bea_full_refresh = define_asset_job(
    name="bea_full_refresh",
    selection=AssetSelection.groups("raw", "bronze_bea", "silver_bea"),
    description="Extract, parse, and transform the full BEA panel to silver parquet.",
)

cps_silver_refresh = define_asset_job(
    name="cps_silver_refresh",
    selection=AssetSelection.groups("silver_cps"),
    description="Clean IPUMS CPS bronze into silver parquet, one file per survey year.",
)

models_run = define_asset_job(
    name="models_run",
    selection=AssetSelection.groups("models"),
    description="Run every model on a fresh export of its marts; build the marts first.",
)

from dagster import Definitions, load_assets_from_modules

from orchestration.assets import bea, cps
from orchestration.jobs import bea_full_refresh, cps_silver_refresh

all_assets = load_assets_from_modules([bea, cps])

defs = Definitions(
    assets=all_assets,
    jobs=[bea_full_refresh, cps_silver_refresh],
)
